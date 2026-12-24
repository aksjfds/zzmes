from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class CatalogModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WorkshopRecordInput(CatalogModel):
    workshop_code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=100)
    enabled: bool = True


CatalogNumber = Annotated[str, Field(min_length=1, max_length=100)]
PayType = Literal["piece", "time"]


class RebuiltCatalogQuery(CatalogModel):
    page: int = Field(default=1, gt=0, le=100)
    page_size: int = Field(default=20, gt=0, le=100)
    keyword: str = Field(default="", max_length=100)
    enabled_only: bool = False
    workshop_code: str | None = Field(default=None, min_length=1, max_length=50)
    operation_node_code: CatalogNumber | None = None


class RebuiltWorkerQuery(RebuiltCatalogQuery):
    code: CatalogNumber | None = None


class RebuiltProcessQuery(RebuiltCatalogQuery):
    code: CatalogNumber | None = None


class RebuiltWorkerInput(WorkshopRecordInput):
    pay_type: PayType


class RebuiltWorkerCreate(RebuiltWorkerInput):
    code: CatalogNumber


class RebuiltProcessCreate(WorkshopRecordInput):
    code: CatalogNumber


class RebuiltWorkerRecord(RebuiltWorkerCreate):
    workshop_name: str | None
    department_code: str


class RebuiltProcessRecord(RebuiltProcessCreate):
    group_code: str | None = None
    workshop_name: str | None
    department_code: str


class RebuiltWorkerRecords(CatalogModel):
    data: list[RebuiltWorkerRecord]
    total: int


class RebuiltProcessRecords(CatalogModel):
    data: list[RebuiltProcessRecord]
    total: int
