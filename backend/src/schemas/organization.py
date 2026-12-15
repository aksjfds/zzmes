from pydantic import BaseModel, ConfigDict


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    name: str


class OperationResponse(DepartmentResponse):
    department_code: str
    group_code: str | None
    workshop_code: str | None


class WorkshopLocation(DepartmentResponse):
    department_code: str
    group_code: str | None


class WorkshopLocations(BaseModel):
    data: list[WorkshopLocation]
