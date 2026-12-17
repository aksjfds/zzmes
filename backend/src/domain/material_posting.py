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


@dataclass(frozen=True, slots=True)
class ReservationCreate:
    move_line_id: int | None
    source: SourceRef
    quantity: int
    inspection_no: str | None = None


@dataclass(frozen=True, slots=True)
class PostingBatch:
    materials: tuple[MaterialLine, ...] = ()
    reservations: tuple[ReservationCreate, ...] = ()
    release_reservation_ids: tuple[int, ...] = ()
    deliveries: tuple[tuple[int, int], ...] = ()
    receipt_losses: tuple[tuple[int, int], ...] = ()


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
    if len(set(batch.release_reservation_ids)) != len(batch.release_reservation_ids):
        raise DomainError("posting_release_duplicate", "同一预占不能重复释放")
    for reservation_id in batch.release_reservation_ids:
        require_identifier(reservation_id)
    for reservation in batch.reservations:
        validate_source(reservation.source)
        require_quantity(reservation.quantity)
        if (reservation.move_line_id is None) == (reservation.inspection_no is None):
            raise DomainError("reservation_owner_invalid", "预占必须且只能关联一种单据")
        if reservation.move_line_id is not None:
            require_identifier(reservation.move_line_id)
        local = reservation.source.local_line_no
        if local is not None and (local > len(batch.materials) or batch.materials[local - 1].quantity_delta <= 0):
            raise DomainError("posting_reservation_source_invalid", "预占必须保护真实正向来源")
    reservation_keys = [(item.move_line_id, item.inspection_no, item.source) for item in batch.reservations]
    if len(set(reservation_keys)) != len(reservation_keys):
        raise DomainError("posting_reservation_duplicate", "同一交接行及来源的预占必须先合计")
    ids = [item_id for item_id, _ in batch.deliveries]
    if len(set(ids)) != len(ids):
        raise DomainError("posting_delivery_duplicate", "订单交货数量必须按明细先合计")
    for item_id, quantity in batch.deliveries:
        require_identifier(item_id)
        require_quantity(quantity)


def changed_quantity(quantity, delta, reserved=0):
    updated = quantity + delta
    if not 0 <= reserved <= updated <= MAX_QUANTITY:
        raise DomainError("stock_insufficient", "物料不足、存在其他预占或数量超出范围", status_code=409)
    return updated


@dataclass(frozen=True, slots=True)
class SourceQuantity:
    balance: object
    remaining: int
    reserved: int


@dataclass(frozen=True, slots=True)
class PostingProjection:
    physical: dict
    reserved: dict
    source_physical: dict
    source_reserved: dict
    sources: dict
    edges: tuple


def simulate_posting(batch, references, balances, sources, releases):
    """Check every ordered gross movement, including newly generated sources and own releases."""
    validate_batch(batch)
    initial_balances = dict(balances)
    initial_sources = dict(sources)
    balances, sources = dict(balances), dict(sources)
    edges = []
    for source_id, quantity in releases:
        source = SourceRef(ledger_line_id=source_id)
        state = sources[source]
        current_quantity, reserved = balances[state.balance]
        if quantity > state.reserved or quantity > reserved:
            raise DomainError("posting_reserved_inconsistent", "预占事实与数量投影不一致", status_code=409)
        balances[state.balance] = (current_quantity, reserved - quantity)
        sources[source] = SourceQuantity(state.balance, state.remaining, state.reserved - quantity)
    for number, line in enumerate(batch.materials, 1):
        balance = references[line.balance]
        quantity, reserved = balances[balance]
        balances[balance] = (changed_quantity(quantity, line.quantity_delta, reserved), reserved)
        if line.quantity_delta > 0:
            sources[SourceRef(local_line_no=number)] = SourceQuantity(balance, line.quantity_delta, 0)
        for take in line.sources:
            state = sources.get(take.source)
            if state is None or state.balance != balance:
                raise DomainError("posting_source_position_invalid", "来源与扣料必须位于同一实际余额", status_code=409)
            remaining = changed_quantity(state.remaining, -take.quantity, state.reserved)
            sources[take.source] = SourceQuantity(balance, remaining, state.reserved)
            edges.append((take.source, number, take.output_line_no, take.quantity))
    for reservation in batch.reservations:
        state = sources[reservation.source]
        reserved = state.reserved + reservation.quantity
        changed_quantity(state.remaining, 0, reserved)
        sources[reservation.source] = SourceQuantity(state.balance, state.remaining, reserved)
        quantity, balance_reserved = balances[state.balance]
        balance_reserved += reservation.quantity
        changed_quantity(quantity, 0, balance_reserved)
        balances[state.balance] = (quantity, balance_reserved)
    source_physical, source_reserved = {}, {}
    for source, state in sources.items():
        baseline = initial_sources.get(source)
        if baseline is None:
            baseline = SourceQuantity(state.balance, batch.materials[source.local_line_no - 1].quantity_delta, 0)
        source_physical[source] = state.remaining - baseline.remaining
        source_reserved[source] = state.reserved - baseline.reserved
    return PostingProjection(
        physical={key: value[0] - initial_balances[key][0] for key, value in balances.items()},
        reserved={key: value[1] - initial_balances[key][1] for key, value in balances.items()},
        source_physical=source_physical, source_reserved=source_reserved, sources=sources, edges=tuple(edges),
    )
