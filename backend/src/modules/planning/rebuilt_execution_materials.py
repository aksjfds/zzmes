"""Explicit per-source movements shared by production and quality commands."""

from domain.material_posting import MaterialLine, SourceRef, SourceTake

from modules.planning.rebuilt_execution_facts import HeldSource


def move_sources(sources, targets):
    lines, outputs = [], []
    for source, target in zip(sources, targets, strict=True):
        credit_no = len(lines) + 2
        lines += [MaterialLine(source.ref, -source.quantity, (SourceTake(source.source, source.quantity, credit_no),)),
                  MaterialLine(target, source.quantity)]
        outputs.append((credit_no, target, source.quantity))
    return tuple(lines), tuple(outputs)


def convert_components(sources, target, quantity):
    output_no = len(sources) + 1
    lines = tuple(MaterialLine(source.ref, -source.quantity,
                               (SourceTake(source.source, source.quantity, output_no),)) for source in sources)
    return (*lines, MaterialLine(target, quantity)), HeldSource(SourceRef(local_line_no=output_no), quantity, target)


def result_movements(sources, allocations, targets, *, initial_lines=()):
    lines, outputs = list(initial_lines), []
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
