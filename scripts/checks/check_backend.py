"""Read-only application, architecture, and SQL/ORM consistency checks."""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import os
import re
import sys
from argparse import ArgumentParser
from collections import defaultdict
from importlib.util import resolve_name
from pathlib import Path

from schema_contract import group, named_body, parse_database, tokens

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "database"))
from database_sql import SCHEMA_FILES

BACKEND = ROOT / "backend" / "src"
MODULES = BACKEND / "modules"
FRONTEND = ROOT / "frontend" / "src"
INFRASTRUCTURE = {"contracts", "errors", "ownership"}
LEGACY_BACKEND_LAYERS = {"models", "repositories", "services"}


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def string(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def strings(node: ast.AST | None) -> set[str]:
    if not isinstance(node, (ast.Tuple, ast.List)):
        return set()
    return {value for item in node.elts if (value := string(item))}


def call_name(node: ast.Call) -> str:
    return node.func.id if isinstance(node.func, ast.Name) else ""


def keyword(node: ast.Call, name: str) -> ast.AST | None:
    return next((item.value for item in node.keywords if item.arg == name), None)


def module_name(parts: tuple[str, ...]) -> str:
    if parts[0] == "departments" and len(parts) > 1:
        return f"department_{parts[1]}"
    return parts[0]


def descriptors() -> dict[str, dict[str, str | set[str]]]:
    result = {}
    for path in sorted(MODULES.rglob("descriptor.py")):
        call = next(
            item.value for item in tree(path).body
            if isinstance(item, (ast.Assign, ast.AnnAssign))
            and isinstance(item.value, ast.Call) and call_name(item.value) == "ModuleDescriptor"
        )
        values = {item.arg: item.value for item in call.keywords if item.arg}
        name = string(values.get("name"))
        if name != module_name(path.relative_to(MODULES).parts) or name in result:
            raise ValueError(f"{path}: descriptor name mismatch")
        result[name] = {
            "public_api": string(values.get("public_api")),
            "owns": strings(values.get("owns")),
            "dependencies": strings(values.get("collaborates_with")),
            "apis": strings(values.get("collaboration_apis")),
        }
    return result


def imported_modules(path: Path, node: ast.Import | ast.ImportFrom) -> list[str]:
    """Resolve relative and package imports without executing application modules."""
    if isinstance(node, ast.Import):
        return [item.name for item in node.names]
    base = node.module or ""
    if node.level:
        package = ".".join(path.parent.relative_to(BACKEND).parts)
        base = resolve_name("." * node.level + base, package)
    if base == "core" or base == "modules" or base.startswith("modules."):
        directory = BACKEND.joinpath(*base.split("."))
        if directory.is_dir():
            return [f"{base}.{item.name}" for item in node.names]
    return [base]


def dependency_checks(metadata: dict) -> tuple[list[str], dict[str, set[str]]]:
    errors, graph = [], defaultdict(set)
    allowed = {name: {data["public_api"], *data["apis"]} for name, data in metadata.items()}
    for name, apis in allowed.items():
        for api in apis:
            if (not api or not api.startswith("modules.")
                    or not BACKEND.joinpath(*api.split(".")).with_suffix(".py").is_file()
                    or module_name(tuple(api.split(".")[1:])) != name):
                errors.append(f"{name}: invalid API path {api}")
        for dependency in metadata[name]["dependencies"] - metadata.keys():
            errors.append(f"{name}: unknown dependency {dependency}")
    for path in sorted(MODULES.rglob("*.py")):
        source = module_name(path.relative_to(MODULES).parts)
        if source not in metadata:
            continue
        syntax = tree(path)
        foreign_models: set[str] = set()
        parents = {child: node for node in ast.walk(syntax) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(syntax):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if not isinstance(parents.get(node), ast.Module):
                errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: local import")
            for imported in imported_modules(path, node):
                if not imported.startswith("modules."):
                    continue
                target = module_name(tuple(imported.split(".")[1:]))
                if target == source or target in INFRASTRUCTURE:
                    continue
                if target not in metadata:
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: unknown module {target}"
                    )
                    continue
                graph[source].add(target)
                if target not in metadata[source]["dependencies"]:
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: "
                        f"undeclared {source} -> {target}"
                    )
                if imported.endswith(".persistence"):
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: cross-owner persistence"
                    )
                if imported not in allowed[target]:
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: undeclared API {imported}"
                    )
                if imported.endswith(".model_api") and isinstance(node, ast.ImportFrom):
                    foreign_models.update(item.asname or item.name for item in node.names)
        for node in ast.walk(syntax):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in foreign_models
            ):
                errors.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}: constructs foreign model "
                    f"{node.func.id}"
                )
    return errors, graph


def entry_checks(metadata: dict) -> list[str]:
    errors: list[str] = []
    public_apis = {value["public_api"] for value in metadata.values()}
    collaboration_apis = {api for value in metadata.values() for api in value["apis"]}
    for path in sorted([*(BACKEND / "routers").rglob("*.py"), *(BACKEND / "application").rglob("*.py")]):
        router = path.relative_to(BACKEND).parts[0] == "routers"
        allowed = public_apis if router else public_apis | collaboration_apis | {"modules.errors"}
        for node in ast.walk(tree(path)):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for imported in imported_modules(path, node):
                if router and (imported == "core.database" or imported.endswith(".persistence")):
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: router accesses persistence"
                    )
                if imported.startswith("modules.") and imported not in allowed:
                    errors.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: bypasses declared API "
                        f"{imported}"
                    )
    return errors


def structure_checks() -> list[str]:
    errors = []
    for name in sorted(LEGACY_BACKEND_LAYERS):
        if (BACKEND / name).exists():
            errors.append(f"legacy backend layer exists: backend/src/{name}")
    return errors


def cycle_checks(graph: dict[str, set[str]]) -> list[str]:
    errors, visited, active, reported = [], set(), [], set()
    def visit(name: str) -> None:
        if name in active:
            cycle = active[active.index(name):] + [name]
            key = frozenset(cycle)
            if key not in reported:
                reported.add(key)
                errors.append("module cycle: " + " -> ".join(cycle))
            return
        if name in visited:
            return
        active.append(name)
        for target in sorted(graph.get(name, ())):
            visit(target)
        active.pop()
        visited.add(name)
    for name in sorted(graph):
        visit(name)
    return errors


def owners() -> dict[str, str]:
    assignment = next(
        node for node in tree(MODULES / "ownership.py").body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "TABLE_OWNERS"
            for target in node.targets
        )
    )
    return ast.literal_eval(assignment.value)


def orm_schema():
    from core.schema_registry import registered_schema
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import (
        AddConstraint,
        CreateIndex,
        CreateSequence,
        CreateTable,
    )

    metadata, model_owners = registered_schema()
    dialect = postgresql.dialect()
    tables = sorted(metadata.tables.values(), key=lambda table: table.name)
    definitions = [
        str(CreateTable(table, include_foreign_key_constraints=()).compile(dialect=dialect))
        for table in tables
    ]
    for table in tables:
        definitions.extend(
            str(AddConstraint(foreign_key, isolate_from_table=False).compile(dialect=dialect))
            for foreign_key in table.foreign_key_constraints
        )
        definitions.extend(str(CreateIndex(index).compile(dialect=dialect)) for index in table.indexes)
    definitions.extend(
        str(CreateSequence(sequence).compile(dialect=dialect))
        for sequence in metadata._sequences.values()
    )
    return parse_database(";\n".join(definitions)), model_owners


def has_lookup_path(contract, table_name: str, columns: list[str]) -> bool:
    table = contract.tables.get(table_name)
    if table is None or any(column not in table.columns for column in columns):
        return False
    keys = []
    for constraint in table.constraints:
        _, body = named_body(constraint)
        if body[:2] == ("primary", "key") or body[:1] == ("unique",):
            fields, _ = group(body[body.index("("):])
            keys.append(list(fields[::2]))
    for definition in contract.indexes.values():
        on_at = definition.index("on")
        if definition[on_at + 1] != table_name:
            continue
        start, end = definition.index("("), definition.index(")")
        fields = list(definition[start + 1:end])
        tail = definition[end + 1:]
        if tail and not (
            tail[:1] == ("where",) and len(tail) == 5
            and tail[1] in columns and tail[2:] == ("is", "not", "null")
        ):
            continue
        keys.append(fields)
    return any(key[:len(columns)] == columns for key in keys)


def rule_checks(contract) -> list[str]:
    catalog = json.loads((ROOT / "database" / "constraint_catalog.json").read_text(encoding="utf-8"))
    if catalog.get("version") != 1:
        return ["Unsupported database constraint catalog version"]
    errors = []
    function_specs, trigger_specs = catalog["functions"], catalog["triggers"]
    if set(function_specs) != set(contract.functions):
        errors.append("Database function catalog mismatch")
    if set(trigger_specs) != set(contract.triggers):
        errors.append("Database trigger catalog mismatch")
    for name, spec in function_specs.items():
        actual = contract.functions.get(name)
        if actual is None:
            continue
        expected_signature = tokens(spec["signature"])
        digest = hashlib.sha256(actual.body.encode("utf-8")).hexdigest()
        if (actual.signature != expected_signature or actual.returns != tokens(spec["returns"])
                or actual.language != "plpgsql" or digest != spec["body_sha256"]):
            errors.append(f"Database function contract mismatch: {name}")
        source_file = ROOT / "database" / spec["file"]
        if not source_file.is_file() or source_file not in SCHEMA_FILES:
            errors.append(f"Function source is outside the import order: {name}")
        elif not re.search(
            r"^\s*CREATE\s+FUNCTION\s+" + re.escape(name) + r"\s*\(",
            source_file.read_text(encoding="utf-8"), re.MULTILINE | re.IGNORECASE,
        ):
            errors.append(f"Function is missing from its declared source: {name}")
        for path in spec["lookup_paths"]:
            if not has_lookup_path(contract, path["table"], path["columns"]):
                errors.append(f"Missing function lookup index: {name} {path}")
    for name, spec in trigger_specs.items():
        actual = contract.triggers.get(name)
        if actual is None:
            continue
        arguments = tokens(", ".join("'" + arg.replace("'", "''") + "'" for arg in spec["arguments"]))
        if (actual.table != spec["table"] or actual.function != spec["function"]
                or actual.timing != spec["timing"].lower() or actual.events != tokens(spec["events"])
                or actual.arguments != arguments or actual.deferred != spec["deferred"]):
            errors.append(f"Database trigger contract mismatch: {name}")
        if actual.function == "require_open_operation":
            table = contract.tables[actual.table]
            if len(spec["arguments"]) == 1:
                if spec["arguments"][0] not in table.columns:
                    errors.append(f"Invalid operation field in trigger: {name}")
            else:
                parent, reference = spec["arguments"]
                if (reference not in table.columns or parent not in contract.tables
                        or "created_ledger_no" not in contract.tables[parent].columns
                        or not has_lookup_path(contract, parent, ["no"])):
                    errors.append(f"Invalid operation parent in trigger: {name}")
    return errors


def readiness_checks() -> list[str]:
    catalog = json.loads((ROOT / "database" / "constraint_catalog.json").read_text(encoding="utf-8"))
    definitions = {node.targets[0].id: ast.literal_eval(node.value)
                   for node in tree(BACKEND / "core" / "schema_readiness.py").body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                   and node.targets[0].id in {"REQUIRED_GUARDS", "REQUIRED_FUNCTIONS"}}
    guards = {(spec["table"], name, spec["function"], spec["deferred"])
              for name, spec in catalog["triggers"].items()}
    errors = []
    if set(definitions.get("REQUIRED_GUARDS", ())) != guards:
        errors.append("Readiness trigger contract does not match the database catalog")
    if set(definitions.get("REQUIRED_FUNCTIONS", ())) != set(catalog["functions"]):
        errors.append("Readiness function contract does not match the database catalog")
    return errors


def schema_checks(descriptors_by_module: dict) -> list[str]:
    errors, table_owners = [], owners()
    sql_contract = parse_database("\n".join(path.read_text(encoding="utf-8") for path in SCHEMA_FILES))
    active_tables = {
        "assignment", "repair", "processing_record", "inspection", "quality_assignment", "inspection_result",
        "material_request", "material_move", "material_move_line", "sales_shipment", "assignment_item",
        "repair_item", "repair_source", "inspection_source", "inspection_result_output", "material_request_item",
        "sales_shipment_item", "sales_shipment_line",
    }
    if set(sql_contract.views) != {"user_operation_node", "user_workshop"} | {"mes_active." + t for t in active_tables}:
        errors.append("SQL 账户授权或有效业务视图与预期不一致")
    errors.extend(rule_checks(sql_contract) + readiness_checks())
    try:
        orm_contract, model_owners = orm_schema()
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return [*errors, f"Target ORM compilation: {type(exc).__name__}: {exc}"]

    sql, orm = sql_contract.tables, orm_contract.tables
    declared_owners = defaultdict(list)
    for module, descriptor in descriptors_by_module.items():
        for name in descriptor["owns"]:
            declared_owners[name].append(module)
    for name in sorted(set(sql) | set(orm) | set(table_owners) | set(declared_owners)):
        owner = table_owners.get(name)
        if name not in sql or name not in orm:
            errors.append(f"SQL/ORM table mismatch: {name}")
        if owner is None or owner != model_owners.get(name) or declared_owners[name] != [owner]:
            errors.append(f"ownership/descriptor/ORM mismatch: {name}")
        if name not in sql or name not in orm:
            continue
        sql_table, orm_table = sql[name], orm[name]
        for column in sorted(sql_table.columns.keys() | orm_table.columns.keys()):
            if sql_table.columns.get(column) != orm_table.columns.get(column):
                errors.append(f"column contract mismatch: {name}.{column}")
        for label, difference in (
            ("missing from ORM", sql_table.constraints - orm_table.constraints),
            ("missing from SQL", orm_table.constraints - sql_table.constraints),
        ):
            for constraint in sorted(difference):
                errors.append(f"constraint {label}: {name} {' '.join(constraint)}")
    for name in sorted(sql_contract.indexes.keys() | orm_contract.indexes.keys()):
        if sql_contract.indexes.get(name) != orm_contract.indexes.get(name):
            errors.append(f"index contract mismatch: {name}")
    if sql_contract.sequences != orm_contract.sequences:
        errors.append("SQL/ORM sequence contract mismatch")
    return errors


def frontend_checks() -> list[str]:
    errors = []
    pattern = re.compile(r"(?:from\s+|import\s*\()(['\"])([^'\"]+)\1")
    paths = [*FRONTEND.rglob("*.ts"), *FRONTEND.rglob("*.vue")]
    for path in sorted(paths):
        relative = path.relative_to(FRONTEND)
        content = path.read_text(encoding="utf-8")
        for imported in (match.group(2) for match in pattern.finditer(content)):
            if imported.startswith("@/"):
                target = FRONTEND / imported[2:]
            elif imported.startswith("."):
                target = path.parent / imported
            else:
                target = None
            if target is None:
                continue
            resolved = target.resolve()
            if not resolved.is_relative_to(FRONTEND):
                continue
            parts = resolved.relative_to(FRONTEND).parts
            if relative.parts[0] == "shared" and parts[:1] == ("features",):
                errors.append(f"{path.relative_to(ROOT)}: shared -> feature")
            if relative.parts[0] == "features" and parts[:1] == ("features",):
                source, destination = relative.parts[1], parts[1]
                if (
                    source != destination
                    and len(parts) > 2
                ):
                    errors.append(f"{path.relative_to(ROOT)}: bypasses {destination}/index.ts")
    return errors


def application_check() -> list[str]:
    try:
        app = importlib.import_module("main").app
        paths = app.openapi()["paths"]
        expected = {
            "/": {"get"},
            "/login-options": {"get"},
            "/login": {"post"},
            "/current_user": {"get"},
            "/logout": {"post"},
            "/admin/accounts": {"get", "post"},
            "/admin/accounts/{account_id}": {"put"},
            "/admin/accounts/{account_id}/state": {"put"},
            "/admin/accounts/{account_id}/permissions": {"put"},
            "/production-departments": {"get"},
            "/production-departments/process-nodes": {"get"},
            "/production-departments/workshops": {"get"},
            "/workshop-catalog/workers": {"get", "post"},
            "/workshop-catalog/workers/{code}": {"put"},
            "/workshop-catalog/processes": {"get", "post"},
            "/workshop-catalog/processes/{code}": {"put"},
            "/products": {"get", "post"},
            "/products/detail": {"get", "put"},
            "/products/finishings": {"post"},
            "/products/versions": {"get", "post"},
            "/products/versions/publish": {"post"},
            "/products/customer-codes": {"get", "put"},
            "/products/bom": {"put"},
            "/products/assembly-bom": {"put"},
            "/products/route": {"put"},
            "/customers": {"get", "post"},
            "/customer-orders": {"get", "post", "put"},
            "/customer-orders/publish": {"post"},
            "/customer-orders/cancel": {"post"},
            "/customer-orders/detail": {"get"},
            "/customer-orders/close": {"post"},
            "/production-plans": {"get", "post"},
            "/production-plans/detail": {"get", "put"},
            "/production-plans/order-plan-links": {"get"},
            "/production-plans/actions": {"post"},
            "/production-plans/freeze": {"put"},
            "/stocking-plans": {"get", "post"},
            "/stocking-plans/detail": {"get", "put"},
            "/stocking-plans/actions": {"post"},
            "/stocking-plans/preparation-options": {"get"},
            "/operation-tasks": {"get"},
            "/operation-tasks/schedule-context": {"get"},
            "/operation-tasks/product-schedule": {"put"},
            "/operation-tasks/schedule": {"put"},
            "/operation-tasks/process-sets": {"get", "put"},
            "/materials/current": {"get"},
            "/materials/quality": {"get"},
            "/materials/summary": {"get"},
            "/departments/{department_code}/work-orders": {"get"},
            "/production-progress": {"get"},
            "/production-progress/board": {"get"},
            "/production-progress/orders": {"get"},
            "/workshop/assignments": {"post"},
            "/workshop/stamp-inputs": {"post"},
            "/workshop/stamp-outputs": {"get", "post"},
            "/workshop/stamp-reinspections": {"post"},
            "/workshop/assignments/materials": {"get"},
            "/workshop/repairs": {"post"},
            "/workshop/repairs/stock-options": {"get"},
            "/workshop/executions": {"get"},
            "/workshop/executions/result": {"post"},
            "/workshop/assignments/inspection-options": {"get"},
            "/workshop/assignments/stock-options": {"get"},
            "/quality/inspections": {"get"},
            "/quality/inspections/send": {"post"},
            "/quality/inspections/send-main": {"post"},
            "/quality/inspections/send-freeze": {"post"},
            "/quality/inspections/receive": {"post"},
            "/quality/inspections/result": {"post"},
            "/quality/inspections/assignments": {"get", "post"},
            "/quality/results/detail": {"get"},
            "/quality/result-transfers": {"post"},
            "/quality/result-transfers/receive": {"post"},
            "/products/process-sets": {"get", "post"},
            "/products/process-sets/{set_id}": {"put"},
            "/products/process-sets/scopes": {"get"},
            "/products/process-sets/next-operations": {"get"},
            "/products/process-sets/processes": {"get"},
            "/warehouse-stock": {"get"},
            "/warehouse-stock/purchase-options": {"get"},
            "/warehouse-stock/versions": {"get"},
            "/warehouse-stock/entry-options": {"get"},
            "/warehouse-stock/entries": {"post"},
            "/warehouse-stock/transfers": {"post"},
            "/warehouse-stock/purchases": {"post"},
            "/warehouse-stock/bins": {"get"},
            "/material-requests": {"get", "post"},
            "/material-requests/task-options": {"get"},
            "/material-requests/stock-options": {"get"},
            "/material-documents": {"get"},
            "/material-documents/detail": {"get"},
            "/material-documents/inbound-options": {"get"},
            "/material-documents/inbound": {"post"},
            "/material-documents/outbound": {"post"},
            "/material-documents/internal": {"post"},
            "/material-documents/actions": {"post"},
            "/sales-shipments": {"get", "post"},
            "/sales-shipments/stock-options": {"get"},
            "/sales-shipments/sources": {"get"},
            "/sales-shipments/actions": {"post"},
            "/operations/detail": {"get"},
            "/operations/reversal": {"get", "post"},
            "/operations/trace": {"get"},
            "/operations/material-trace": {"get"},
            "/operations": {"get"},
            "/documents/detail": {"get"},
            "/departments/{department_code}/reports/query": {"post"},
            "/departments/{department_code}/reports.xlsx": {"post"},
            "/production-plans/reports/plan-choices": {"get"},
            "/production-plans/reports/query": {"post"},
            "/production-plans/reports/production.xlsx": {"post"},
        }
        if {path: set(actions) for path, actions in paths.items()} != expected:
            return ["Main application route contract does not match"]
        registrations = [(route.path, method) for route in app.routes for method in getattr(route, "methods", ())]
        if len(set(registrations)) != len(registrations):
            return ["Main application registers duplicate routes"]
        if not {("/health", "GET"), ("/health", "HEAD"), ("/ready", "GET")} <= set(registrations):
            return ["Main application is missing health or readiness routes"]
        def has_csrf(dependant):
            return (getattr(dependant.call, "__name__", "") == "get_csrf_session"
                    or any(has_csrf(child) for child in dependant.dependencies))
        for route in app.routes:
            if (getattr(route, "methods", set()) & {"POST", "PUT", "PATCH", "DELETE"}
                    and route.path != "/login" and not has_csrf(route.dependant)):
                return [f"Missing CSRF dependency: {route.path}"]
        for path, actions in paths.items():
            if path.startswith("/production-plans/reports/"):
                continue
            if not path.startswith((
                "/production-plans", "/stocking-plans", "/operation-tasks", "/workshop/", "/quality/",
                "/warehouse-stock", "/material-requests", "/material-documents", "/sales-shipments", "/operations/",
            )):
                continue
            for method, operation in actions.items():
                if method in {"post", "put"} and not any(
                    parameter.get("in") == "header"
                    and parameter.get("name", "").lower() == "idempotency-key"
                    and parameter.get("required")
                    for parameter in operation.get("parameters", ())
                ):
                    return [f"Missing required idempotency header: {method} {path}"]
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return [f"application import: {type(exc).__name__}: {exc}"]
    print(f"Application import: {app.title!r}, {len(app.routes)} routes")
    return []


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--schema-only", action="store_true",
        help="Check target SQL/ORM and constraint contracts without importing the application.",
    )
    args = parser.parse_args()
    sys.path[:0] = [str(BACKEND), str(ROOT)]
    errors = []
    try:
        metadata = descriptors()
        errors += schema_checks(metadata)
        if not args.schema_only:
            registered = importlib.import_module("modules.registry").MODULES
            if registered.keys() != metadata.keys():
                errors.append(f"module registry mismatch: {sorted(registered.keys() ^ metadata.keys())}")
            dependency_errors, graph = dependency_checks(metadata)
            errors += dependency_errors + cycle_checks(graph)
            errors += entry_checks(metadata) + structure_checks() + frontend_checks()
            os.environ.setdefault("APP_ENV", "development")
            errors += application_check()
    except (OSError, SyntaxError, ValueError, KeyError, ImportError) as exc:
        errors.append(f"check infrastructure: {type(exc).__name__}: {exc}")
    if errors:
        for error in sorted(set(errors)):
            print(f"ERROR: {error}")
        print(f"Architecture check failed with {len(set(errors))} issue(s)")
        return 1
    print("Target schema check passed" if args.schema_only else "Architecture check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
