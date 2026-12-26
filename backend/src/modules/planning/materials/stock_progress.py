"""Reuse immutable progress by digest candidates and exact, sorted relational content."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from json import dumps

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert

from modules.errors import DomainError
from modules.planning.materials.persistence import (
    Stock,
    StockProgress,
    StockProgressOperation,
    StockProgressProcess,
)
from modules.planning.common.quantity_sql import lock_keys


@dataclass(frozen=True, slots=True)
class StockIdentity:
    product_code: str
    finishing_code: str
    version: str
    item_code: str


@dataclass(frozen=True, slots=True)
class ProgressSpec:
    stock_id: int
    route_id: int
    process_task_id: int | None = None
    entry_point_code: str | None = None
    entry_node_code: str | None = None
    preparation_first_node_code: str | None = None
    completed_operations: tuple[str, ...] = ()
    completed_processes: tuple[str, ...] = ()
    freeze_task_id: int | None = None

    def canonical(self):
        operations = tuple(sorted(set(self.completed_operations)))
        processes = tuple(sorted(set(self.completed_processes)))
        if len(operations) != len(self.completed_operations) or len(processes) != len(self.completed_processes):
            raise DomainError("stock_progress_duplicate", "进度中的工序或工艺不能重复")
        if processes and self.process_task_id is None:
            raise DomainError("stock_progress_task_required", "已完成工艺必须属于实际工序任务")
        fields = asdict(self)
        # Existing progress digests must continue to match after the additive migration.
        if self.freeze_task_id is None:
            fields.pop("freeze_task_id")
        fields.update(completed_operations=operations, completed_processes=processes)
        return dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def ensure_stock_identities(session, identities):
    """Create zero identities in stable order before progress and quantity locks."""
    identities = sorted(set(identities), key=lambda value: tuple(asdict(value).values()))
    if not identities:
        return {}
    session.execute(insert(Stock).values([asdict(identity) for identity in identities]).on_conflict_do_nothing(
        constraint="uq_stock_product_code_finishing_code_version_item_code",
    ))
    rows = session.scalars(select(Stock).where(tuple_(
        Stock.product_code, Stock.finishing_code, Stock.version, Stock.item_code,
    ).in_([tuple(asdict(identity).values()) for identity in identities])))
    return {StockIdentity(row.product_code, row.finishing_code, row.version, row.item_code): row.id for row in rows}


def _progress_specs(session, candidates):
    ids = [row.id for row in candidates]
    operations, processes = defaultdict(list), defaultdict(list)
    if ids:
        for row in session.scalars(select(StockProgressOperation).where(StockProgressOperation.progress_id.in_(ids))):
            operations[row.progress_id].append(row.node_code)
        for row in session.scalars(select(StockProgressProcess).where(StockProgressProcess.progress_id.in_(ids))):
            processes[row.progress_id].append(row.process_code)
    return {
        row.id: ProgressSpec(**{name: getattr(row, name) for name in ProgressSpec.__dataclass_fields__
                       if not name.startswith("completed_")},
                     completed_operations=tuple(operations[row.id]),
                     completed_processes=tuple(processes[row.id]))
        for row in candidates
    }


def read_stock_progress(session, progress_ids):
    ids = set(progress_ids)
    candidates = list(session.scalars(select(StockProgress).where(StockProgress.id.in_(ids))))
    result = _progress_specs(session, candidates)
    if result.keys() != ids:
        raise DomainError("stock_progress_missing", "实际物料进度不存在", status_code=409)
    return result


def reuse_stock_progress(session, specs):
    """Resolve every known progress before acquiring any quantity locks."""
    specs = tuple(specs)
    canonical = {spec: spec.canonical() for spec in specs}
    digests = {spec: sha256(content.encode()).digest() for spec, content in canonical.items()}
    lock_keys(session, "progress", [f"{spec.stock_id}:{digest.hex()}" for spec, digest in digests.items()])
    if not specs:
        return {}
    candidates = list(session.scalars(select(StockProgress).where(tuple_(
        StockProgress.stock_id, StockProgress.content_digest,
    ).in_({(spec.stock_id, digest) for spec, digest in digests.items()})).order_by(StockProgress.id)))
    known = {spec.canonical(): progress_id for progress_id, spec in _progress_specs(session, candidates).items()}
    created = {}
    for spec in sorted(set(specs), key=canonical.__getitem__):
        content = canonical[spec]
        if content not in known and content not in created:
            fields = {name: value for name, value in asdict(spec).items() if not name.startswith("completed_")}
            created[content] = (spec, StockProgress(**fields, content_digest=digests[spec]))
    session.add_all([progress for _, progress in created.values()])
    session.flush()
    children = []
    for content, (spec, progress) in created.items():
        children += [StockProgressOperation(progress_id=progress.id, route_id=spec.route_id, node_code=node)
                     for node in sorted(spec.completed_operations)]
        children += [StockProgressProcess(progress_id=progress.id, task_id=spec.process_task_id,
                                         process_code=process)
                     for process in spec.completed_processes]
        known[content] = progress.id
    session.add_all(children)
    session.flush()
    return {spec: known[content] for spec, content in canonical.items()}
