from pydantic import BaseModel, ConfigDict, Field


class CustomerName(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)


class CustomerCreate(CustomerName):
    code: str | None = Field(default=None, min_length=1, max_length=200)


class RebuiltCustomer(CustomerName):
    code: str = Field(min_length=1, max_length=200)


class RebuiltCustomerEnvelope(BaseModel):
    model_config = ConfigDict(extra='forbid')

    data: RebuiltCustomer


class RebuiltCustomerListEnvelope(BaseModel):
    model_config = ConfigDict(extra='forbid')

    data: list[RebuiltCustomer]
