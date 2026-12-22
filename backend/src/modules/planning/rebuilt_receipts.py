"""Receive reserved stock once, preserving the full source debit and any loss."""

from collections import Counter

from domain.material_posting import MaterialLine, PostingBatch, SourceTake
from modules.errors import DomainError


def receipt_batch(payload, line_numbers, sources, targets, releases):
    # The document presents one line per source balance and destination, using its first line number.
    first = {}
    keys = [(source.ref, target) for source, target in zip(sources, targets, strict=True)]
    for key, number in zip(keys, line_numbers, strict=True):
        first[key] = min(first.get(key, number), number)
    line_numbers = [first[key] for key in keys]
    expected = Counter()
    for number, source in zip(line_numbers, sources, strict=True):
        expected[number] += source.quantity
    actual = {line.line_no: line.quantity for line in payload.lines}
    if len(actual) != len(payload.lines) or actual.keys() != expected.keys():
        raise DomainError("receipt_lines_invalid", "接收明细必须与原单逐行一致")
    if any(not 0 <= count <= expected[number] for number, count in actual.items()) or not sum(actual.values()):
        raise DomainError("receipt_quantity_invalid", "实收合计须大于零，每行不得超过应收数量")
    note = (payload.note or "").strip()
    if actual != expected and not note:
        raise DomainError("receipt_note_required", "少收时必须填写接收备注，差额将记为遗失")

    # Multiple reserved sources on a line are consumed in reservation order.
    remaining = actual.copy()
    movements, losses = [], []
    for number, source, target, reservation_id in zip(line_numbers, sources, targets, releases, strict=True):
        received = min(remaining[number], source.quantity)
        remaining[number] -= received
        lost = source.quantity - received
        takes = []
        if received:
            takes.append(SourceTake(source.source, received, len(movements) + 2))
        if lost:
            takes.append(SourceTake(source.source, lost, None))
            losses.append((reservation_id, lost))
        movements.append(MaterialLine(source.ref, -source.quantity, tuple(takes)))
        if received:
            movements.append(MaterialLine(target, received))
    batch = PostingBatch(materials=tuple(movements), release_reservation_ids=tuple(releases),
                         receipt_losses=tuple(losses))
    return batch, sum(actual.values()), note or None
