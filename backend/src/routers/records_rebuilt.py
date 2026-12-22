from typing import Annotated

from application import records_rebuilt as records
from authorization import CurrentUser, production_scope
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Query
from schemas.rebuilt_records import (
    BusinessDocumentEnvelope,
    DepartmentOperationEnvelope,
    DocumentKind,
    DocumentPurpose,
    OperationFeedFilters,
)

rebuilt_router = APIRouter(tags=["workbench-records"])


def _actor(user):
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


@rebuilt_router.get("/operations", response_model=DepartmentOperationEnvelope)
def operation_list(filters: Annotated[OperationFeedFilters, Query()], *, user: CurrentUser):
    return records.list_operations(filters, actor=_actor(user))


@rebuilt_router.get("/documents/detail", response_model=BusinessDocumentEnvelope)
def document(kind: DocumentKind, number: Annotated[str, Query(min_length=1, max_length=200)], *,
             user: CurrentUser, purpose: DocumentPurpose = "read"):
    return records.read_document(kind, number, actor=_actor(user), purpose=purpose)
