"""Lock actual business documents at L4, after order, configuration and task state locks."""

from dataclasses import dataclass
from itertools import groupby
from typing import Literal

from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialRequest,
    SalesShipment,
)

type DocumentKind = Literal[
    "assignment", "repair", "processing_record", "inspection", "quality_assignment", "inspection_result",
    "material_request", "material_move", "sales_shipment",
]

_DOCUMENT_MODELS = {
    "assignment": Assignment, "repair": Repair, "processing_record": ProcessingRecord,
    "inspection": Inspection, "quality_assignment": QualityAssignment, "inspection_result": InspectionResult,
    "material_request": MaterialRequest, "material_move": MaterialMove, "sales_shipment": SalesShipment,
}


@dataclass(frozen=True, slots=True, order=True)
class DocumentKey:
    kind: DocumentKind
    number: str


def lock_material_documents(session, keys):
    records = {}
    for kind, group in groupby(sorted(set(keys)), key=lambda key: key.kind):
        model = _DOCUMENT_MODELS.get(kind)
        if model is None:
            raise DomainError("operation_document_kind_invalid", "不支持的业务单据类型")
        numbers = [key.number for key in group]
        # Preserve the previous Python lock order regardless of database locale.
        query = select(model).where(model.no.in_(numbers)).order_by(model.no.collate("C"))
        rows = session.scalars(query.with_for_update().execution_options(populate_existing=True)).all()
        if len(rows) != len(numbers):
            raise DomainError("operation_document_not_found", "业务单据不存在", status_code=404)
        records.update((DocumentKey(kind, row.no), row) for row in rows)
    return records
