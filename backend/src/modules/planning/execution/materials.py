"""Explicit per-source movements shared by production and quality commands."""

from domain.material_posting import MaterialLine, SourceTake


def move_sources(sources, targets):
    # Several inputs can fund the same credit without losing any consumption edge.
    totals = {}
    for source, target in zip(sources, targets, strict=True):
        totals[target] = totals.get(target, 0) + source.quantity
    numbers = {target: index for index, target in enumerate(totals, len(sources) + 1)}
    lines = [MaterialLine(source.ref, -source.quantity, (SourceTake(source.source, source.quantity, numbers[target]),))
             for source, target in zip(sources, targets, strict=True)]
    lines.extend(MaterialLine(target, quantity) for target, quantity in totals.items())
    return tuple(lines), tuple((numbers[target], target, quantity) for target, quantity in totals.items())


def convert_components(sources, target, quantity):
    output_no = len(sources) + 1
    lines = tuple(MaterialLine(source.ref, -source.quantity,
                               (SourceTake(source.source, source.quantity, output_no),)) for source in sources)
    return (*lines, MaterialLine(target, quantity))


def result_movements(sources, allocations, targets):
    lines, outputs = [], []
    for source in sources:
        counts = allocations[source.source_ledger_line_id]
        credit_no = len(lines) + 2
        takes, credits = [], []
        for kind in ("passed", "repair", "scrap", "lost"):
            quantity = counts[kind]
            if not quantity:
                continue
            output_no = None if kind == "lost" else credit_no + len(credits)
            takes.append(SourceTake(source.source, quantity, output_no))
            if output_no is not None:
                credits.append(MaterialLine(targets[source.source_ledger_line_id, kind], quantity))
                outputs.append((output_no, kind))
        lines += [MaterialLine(source.ref, -source.quantity, tuple(takes)), *credits]
    return tuple(lines), tuple(outputs)
