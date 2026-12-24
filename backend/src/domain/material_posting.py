"""Pure validation of explicit allocations; no implicit source selection policy."""

from dataclasses import dataclass

from modules.errors import DomainError

MAX_QUANTITY = 9_007_199_254_740_991


@dataclass(frozen=True, slots=True)
class SourceRef:
    ledger_line_id: int | None = None
    local_line_no: int | None = None


@dataclass(frozen=True, slots=True)
class SourceTake:
    source: SourceRef
    quantity: int
    output_line_no: int | None = None


@dataclass(frozen=True, slots=True)
class MaterialLine:
    balance: object
    quantity_delta: int
    sources: tuple[SourceTake, ...] = ()
    receipt_item_id: int | None = None
    receipt_lost_quantity: int = 0


@dataclass(frozen=True, slots=True)
class PostingBatch:
    materials: tuple[MaterialLine, ...] = ()
    deliveries: tuple[tuple[int, int], ...] = ()


def require_quantity(value, *, signed=False, zero=False):
    minimum = -MAX_QUANTITY if signed else (0 if zero else 1)
    if type(value) is not int or not minimum <= value <= MAX_QUANTITY or (not zero and value == 0):
        raise DomainError("posting_quantity_invalid", "记账数量必须为允许范围内的整数")


def validate_source(source):
    if not isinstance(source, SourceRef) or (source.ledger_line_id is None) == (source.local_line_no is None):
        raise DomainError("posting_source_invalid", "来源必须指定已入账行或本次操作的正向行")
    require_identifier(source.ledger_line_id if source.ledger_line_id is not None else source.local_line_no)


def require_identifier(value):
    if type(value) is not int or not 1 <= value <= 9_223_372_036_854_775_807:
        raise DomainError("posting_reference_invalid", "记账引用必须为有效的正BIGINT行ID")


def validate_batch(batch: PostingBatch):
    if not isinstance(batch, PostingBatch):
        raise TypeError("Expected PostingBatch")
    for line_no, line in enumerate(batch.materials, 1):
        require_quantity(line.quantity_delta, signed=True)
        if line.receipt_item_id is not None or line.receipt_lost_quantity:
            require_identifier(line.receipt_item_id)
            require_quantity(line.receipt_lost_quantity)
            if line.receipt_lost_quantity != sum(t.quantity for t in line.sources if t.output_line_no is None):
                raise DomainError("receipt_loss_invalid", "遗失数量与在单物料扣减不一致")
        for take in line.sources:
            require_quantity(take.quantity)
        if line.quantity_delta > 0 and line.sources:
            raise DomainError("posting_source_invalid", "正向实物行不能携带扣料份额")
        if line.quantity_delta < 0 and sum(take.quantity for take in line.sources) != -line.quantity_delta:
            raise DomainError("posting_allocation_required", "必须明确分配每笔扣料的全部实际来源")
        for take in line.sources:
            validate_source(take.source)
            require_quantity(take.quantity)
            if take.source.local_line_no is not None:
                source_no = take.source.local_line_no
                if source_no >= line_no or batch.materials[source_no - 1].quantity_delta <= 0:
                    raise DomainError("posting_source_order_invalid", "本次来源必须是扣料之前的正向实物行")
            if take.output_line_no is not None:
                require_quantity(take.output_line_no)
                if not line_no < take.output_line_no <= len(batch.materials):
                    raise DomainError("posting_output_order_invalid", "产出必须是本次扣料之后的正向实物行")
                if batch.materials[take.output_line_no - 1].quantity_delta <= 0:
                    raise DomainError("posting_output_invalid", "产出必须指向正向实物行")
        edges = [(take.source, take.output_line_no) for take in line.sources]
        if len(set(edges)) != len(edges):
            raise DomainError("posting_allocation_duplicate", "相同来源及产出的份额必须先合计")
    ids = [item_id for item_id, _ in batch.deliveries]
    if len(set(ids)) != len(ids):
        raise DomainError("posting_delivery_duplicate", "订单交货数量必须按明细先合计")
    for item_id, quantity in batch.deliveries:
        require_identifier(item_id)
        require_quantity(quantity)


def changed_quantity(quantity, delta):
    updated = quantity + delta
    if not 0 <= updated <= MAX_QUANTITY:
        raise DomainError("stock_insufficient", "物料数量不足或超出范围", status_code=409)
    return updated


@dataclass(frozen=True, slots=True)
class SourceQuantity:
    balance: object
    remaining: int


@dataclass(frozen=True, slots=True)
class PostingProjection:
    physical: dict
    source_physical: dict
    edges: tuple


def simulate_posting(batch, references, balances, sources):
    """Check gross movements in order, including credits spent in the same operation."""
    validate_batch(batch)
    quantities, credits = dict(balances), dict(sources)
    source_deltas = {}
    edges = []
    for number, line in enumerate(batch.materials, 1):
        balance = references[line.balance]
        quantities[balance] = changed_quantity(quantities[balance], line.quantity_delta)
        if line.quantity_delta > 0:
            credits[SourceRef(local_line_no=number)] = SourceQuantity(balance, line.quantity_delta)
        for take in line.sources:
            state = credits.get(take.source)
            if state is None or state.balance != balance:
                raise DomainError("posting_source_position_invalid", "来源与扣料必须位于同一实际余额", status_code=409)
            remaining = changed_quantity(state.remaining, -take.quantity)
            credits[take.source] = SourceQuantity(balance, remaining)
            source_deltas[take.source] = source_deltas.get(take.source, 0) - take.quantity
            edges.append((take.source, number, take.output_line_no, take.quantity))
    return PostingProjection(
        physical={key: value - balances[key] for key, value in quantities.items()},
        source_physical=source_deltas,
        edges=tuple(edges),
    )
