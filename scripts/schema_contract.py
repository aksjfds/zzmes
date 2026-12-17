"""Compare PostgreSQL DDL contracts without connecting to a database."""

import re
from collections import Counter
from dataclasses import dataclass, field

Tokens = tuple[str, ...]
TOKEN = re.compile(
    r"""--[^\n]*|/\*[\s\S]*?\*/|"""
    r"""\$(?P<tag>[a-zA-Z_]\w*|)\$[\s\S]*?\$(?P=tag)\$|"""
    r"""'(?:''|[^'])*'|"(?:""|[^"])*"|"""
    r"""[a-zA-Z_][\w$]*|\d+(?:\.\d+)?|::|<>|<=|>=|!=|[^\s]"""
)
COLUMN_CLAUSES = {
    "check", "constraint", "default", "generated", "not", "primary", "references", "unique",
}
TABLE_CONSTRAINTS = {"check", "constraint", "foreign", "primary", "unique"}
TYPE_ALIASES = {("timestamptz",): ("timestamp", "with", "time", "zone")}


@dataclass
class TableContract:
    columns: dict[str, tuple[Tokens, bool, Tokens]] = field(default_factory=dict)
    constraints: Counter[Tokens] = field(default_factory=Counter)


def tokens(sql: str) -> Tokens:
    result = []
    for match in TOKEN.finditer(sql):
        word = match.group(0)
        if word.startswith(("--", "/*")):
            continue
        if word in {"'", '"', "$"} or (word == "/" and sql[match.start():].startswith("/*")):
            raise ValueError("Unterminated SQL literal or comment")
        result.append(
            word[1:-1].replace('""', '"') if word.startswith('"')
            else word if word.startswith(("'", "$")) else word.lower()
        )
    return tuple(result)


def split_at_depth_zero(words: Tokens, separators: set[str]) -> list[Tokens]:
    result: list[Tokens] = []
    start = depth = 0
    for index, word in enumerate(words):
        if depth == 0 and word in separators:
            result.append(words[start:index])
            start = index + 1
        depth += (word == "(") - (word == ")")
        if depth < 0:
            raise ValueError(f"Unmatched closing parenthesis in {words}")
    if depth:
        raise ValueError(f"Unclosed parenthesis in {words}")
    return [*result, words[start:]]


def group(words: Tokens) -> tuple[Tokens, Tokens]:
    if not words or words[0] != "(":
        raise ValueError(f"Expected a parenthesized expression in {words}")
    depth = 0
    for index, word in enumerate(words):
        depth += (word == "(") - (word == ")")
        if depth == 0:
            return words[1:index], words[index + 1:]
    raise ValueError(f"Unclosed parenthesized expression in {words}")


def unwrap(words: Tokens) -> Tokens:
    while words and words[0] == "(":
        inside, after = group(words)
        if after:
            break
        words = inside
    return words


def column_clauses(words: Tokens) -> tuple[Tokens, list[Tokens]]:
    starts: list[int] = []
    depth = 0
    for index, word in enumerate(words):
        named_constraint_kind = starts and words[starts[-1]] == "constraint" and index == starts[-1] + 2
        identity_default = word == "default" and words[index - 1:index] == ("by",)
        if depth == 0 and word in COLUMN_CLAUSES and not named_constraint_kind and not identity_default:
            starts.append(index)
        depth += (word == "(") - (word == ")")
    if not starts:
        return words, []
    return words[:starts[0]], [words[start:end] for start, end in zip(starts, [*starts[1:], len(words)])]


def named_body(words: Tokens) -> tuple[Tokens, Tokens]:
    if words[:1] == ("constraint",):
        return words[:2], words[2:]
    return (), words


def record_constraint(table: TableContract, words: Tokens, column: str | None = None) -> None:
    name, body = named_body(words)
    kind = body[0]
    if column is not None:
        key = ("(", column, ")")
        if kind == "references":
            body = ("foreign", "key", *key, *body)
        elif kind == "primary":
            body = (*body[:2], *key, *body[2:])
        elif kind == "unique":
            body = (*body, *key)
    if kind == "check":
        body = ("check", "(", *unwrap(body[1:]), ")")
    table.constraints[(*name, *body)] += 1


def record_column(table: TableContract, words: Tokens) -> None:
    column = words[0]
    data_type, clauses = column_clauses(words[1:])
    nullable = True
    generated_or_default: Tokens = ()
    for clause in clauses:
        _, body = named_body(clause)
        if body == ("not", "null"):
            nullable = False
        elif body[0] in {"default", "generated"}:
            generated_or_default = body
        else:
            record_constraint(table, clause, column)
            nullable = nullable and body[0] != "primary"
    if not data_type or column in table.columns:
        raise ValueError(f"Missing column type or duplicate column {column}")
    table.columns[column] = (TYPE_ALIASES.get(data_type, data_type), nullable, generated_or_default)


def mark_primary_key_required(table: TableContract) -> None:
    for constraint in table.constraints:
        _, body = named_body(constraint)
        if body[:2] == ("primary", "key"):
            fields, _ = group(body[2:])
            for name in fields[::2]:
                data_type, _, extra = table.columns[name]
                table.columns[name] = (data_type, False, extra)


def index_contract(statement: Tokens) -> tuple[str, Tokens]:
    offset = 1 if statement[1] == "unique" else 0
    index_name = statement[2 + offset]
    start = statement.index("(", 5 + offset)
    expressions, suffix = group(statement[start:])
    parts = tuple(unwrap(item) for item in split_at_depth_zero(expressions, {","}))
    head = statement[:start]
    return index_name, (*head, "(", *(" ".join(part) for part in parts), ")", *suffix)


@dataclass(frozen=True)
class FunctionContract:
    signature: Tokens
    returns: Tokens
    language: str
    body: str


@dataclass(frozen=True)
class TriggerContract:
    table: str
    function: str
    arguments: Tokens
    timing: str
    events: Tokens
    deferred: bool


@dataclass
class DatabaseContract:
    views: dict[str, Tokens] = field(default_factory=dict)
    tables: dict[str, TableContract] = field(default_factory=dict)
    indexes: dict[str, Tokens] = field(default_factory=dict)
    sequences: dict[str, Tokens] = field(default_factory=dict)
    functions: dict[str, FunctionContract] = field(default_factory=dict)
    triggers: dict[str, TriggerContract] = field(default_factory=dict)


def validate_function_blocks(body: str) -> None:
    words = tokens(body)
    blocks = []
    skip = False
    for index, word in enumerate(words):
        if skip:
            skip = False
            continue
        if word in {"begin", "if", "case", "loop"}:
            blocks.append(word)
        elif word == "end":
            if not blocks:
                raise ValueError("Unmatched function END")
            opened = blocks.pop()
            suffix = words[index + 1:index + 2]
            if suffix and suffix[0] in {"if", "case", "loop"}:
                if suffix[0] != opened:
                    raise ValueError("Mismatched function block")
                skip = True
            elif opened not in {"begin", "case"}:
                raise ValueError("Missing function block terminator")
    if blocks:
        raise ValueError("Unclosed function block")


def function_contract(statement: Tokens) -> tuple[str, FunctionContract]:
    name = statement[2]
    signature, tail = group(statement[3:])
    if tail[:1] != ("returns",) or "language" not in tail or "as" not in tail:
        raise ValueError(f"Incomplete function declaration {name}")
    language_at, body_at = tail.index("language"), tail.index("as")
    if body_at + 2 != len(tail) or language_at + 2 != body_at:
        raise ValueError(f"Unsupported function options for {name}")
    literal = tail[body_at + 1]
    delimiter = re.match(r"\$(?:[a-zA-Z_]\w*|)\$", literal)
    if delimiter is None or not literal.endswith(delimiter.group()):
        raise ValueError(f"Missing dollar-quoted body for {name}")
    tag = delimiter.group()
    body = literal[len(tag):-len(tag)].strip()
    if not body:
        raise ValueError(f"Empty function body for {name}")
    returns = tail[1:language_at]
    language = tail[language_at + 1]
    if not returns or language != "plpgsql":
        raise ValueError(f"Unsupported function return/language for {name}")
    validate_function_blocks(body)
    return name, FunctionContract(signature, returns, language, body)


def trigger_contract(statement: Tokens) -> tuple[str, TriggerContract]:
    offset = 1 if statement[:2] == ("create", "constraint") else 0
    if statement[1 + offset] != "trigger":
        raise ValueError(f"Unexpected trigger declaration {statement}")
    name = statement[2 + offset]
    timing_at = 3 + offset
    if statement[timing_at] not in {"before", "after"}:
        raise ValueError(f"Unsupported trigger timing for {name}")
    on_at = statement.index("on", timing_at + 1)
    execute_at = statement.index("execute", on_at + 1)
    if statement[execute_at + 1] != "function":
        raise ValueError(f"Unsupported trigger function for {name}")
    arguments, tail = group(statement[execute_at + 3:])
    if tail or ("for", "each", "row") != statement[execute_at - 3:execute_at]:
        raise ValueError(f"Expected row trigger for {name}")
    options = statement[on_at + 2:execute_at - 3]
    expected = ("deferrable", "initially", "deferred") if offset else ()
    if options != expected:
        raise ValueError(f"Unsupported trigger options for {name}")
    return name, TriggerContract(
        table=statement[on_at + 1], function=statement[execute_at + 2],
        arguments=arguments, timing=statement[timing_at],
        events=statement[timing_at + 1:on_at], deferred=bool(offset),
    )


def add_unique(target: dict, name: str, contract: object, kind: str) -> None:
    if name in target:
        raise ValueError(f"Duplicate {kind} {name}")
    target[name] = contract


def parse_database(sql: str) -> DatabaseContract:
    result = DatabaseContract()
    for statement in filter(None, split_at_depth_zero(tokens(sql), {";"})):
        if statement[:2] == ("create", "table"):
            name = statement[2]
            body, after = group(statement[3:])
            if after:
                raise ValueError(f"Unexpected table options for {name}")
            table = TableContract()
            add_unique(result.tables, name, table, "table")
            for item in split_at_depth_zero(body, {","}):
                if not item:
                    raise ValueError(f"Empty column/constraint in {name}")
                if item[0] in TABLE_CONSTRAINTS:
                    record_constraint(table, item)
                else:
                    record_column(table, item)
        elif statement[:2] == ("alter", "table"):
            for change in split_at_depth_zero(statement[3:], {","}):
                if change[:2] != ("add", "constraint"):
                    raise ValueError(f"Unsupported table change {change}")
                record_constraint(result.tables[statement[2]], change[1:])
        elif statement[:2] == ("create", "index") or statement[:3] == ("create", "unique", "index"):
            name, contract = index_contract(statement)
            add_unique(result.indexes, name, contract, "index")
        elif statement == ("create", "schema", "if", "not", "exists", "mes_active"):
            continue
        elif statement[:4] == ("create", "view", "mes_active", ".") and statement[5:7] == ("as", "select"):
            add_unique(result.views, "mes_active." + statement[4], statement[6:], "view")
        elif statement[:2] == ("create", "view") and statement[3:5] == ("as", "select"):
            add_unique(result.views, statement[2], statement[4:], "view")
        elif statement[:2] == ("create", "sequence"):
            if statement[3:] != ("as", "bigint"):
                raise ValueError(f"Unsupported sequence declaration {statement}")
            add_unique(result.sequences, statement[2], statement, "sequence")
        elif statement[:2] == ("create", "function"):
            name, contract = function_contract(statement)
            add_unique(result.functions, name, contract, "function")
        elif statement[:2] == ("create", "trigger") or statement[:3] == ("create", "constraint", "trigger"):
            name, contract = trigger_contract(statement)
            add_unique(result.triggers, name, contract, "trigger")
        else:
            raise ValueError(f"Unsupported schema statement {statement}")
    for table in result.tables.values():
        mark_primary_key_required(table)
    for name, trigger in result.triggers.items():
        function = result.functions.get(trigger.function)
        if trigger.table not in result.tables or function is None or function.returns != ("trigger",):
            raise ValueError(f"Unresolved trigger relation {name}")
        if function.signature:
            raise ValueError(f"Trigger functions cannot declare SQL arguments: {name}")
        if "of" in trigger.events:
            fields = trigger.events[trigger.events.index("of") + 1:]
            if "or" in fields:
                fields = fields[:fields.index("or")]
            if any(column not in result.tables[trigger.table].columns for column in fields[::2]):
                raise ValueError(f"Trigger references a missing column: {name}")
    return result


def parse_schema(sql: str) -> tuple[dict[str, TableContract], dict[str, Tokens]]:
    contract = parse_database(sql)
    return contract.tables, contract.indexes
