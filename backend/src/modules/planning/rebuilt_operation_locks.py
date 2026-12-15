"""Lock actual business documents at L4, after order, configuration and task state locks."""

from dataclasses import dataclass
from typing import Literal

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
    MaterialHandoff,
    MaterialRequest,
    SalesShipment,
)

type DocumentKind = Literal[
    "assignment", "repair", "processing_record", "inspection", "quality_assignment", "inspection_result",
    "material_request", "material_handoff", "sales_shipment",
]

_DOCUMENT_MODELS = {
    "assignment": Assignment, "repair": Repair, "processing_record": ProcessingRecord,
    "inspection": Inspection, "quality_assignment": QualityAssignment, "inspection_result": InspectionResult,
    "material_request": MaterialRequest, "material_handoff": MaterialHandoff, "sales_shipment": SalesShipment,
}


@dataclass(frozen=True, slots=True, order=True)
class DocumentKey:
    kind: DocumentKind
    number: str


def lock_material_documents(session, keys):
    records = {}
    for key in sorted(set(keys)):
        if key.kind not in _DOCUMENT_MODELS:
            raise DomainError("operation_document_kind_invalid", "不支持的业务单据类型")
        record = session.get(_DOCUMENT_MODELS[key.kind], key.number, with_for_update=True, populate_existing=True)
        if record is None:
            raise DomainError("operation_document_not_found", "业务单据不存在", status_code=404)
        records[key] = record
    return records
