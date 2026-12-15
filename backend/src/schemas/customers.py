from pydantic import BaseModel, ConfigDict, Field


class RebuiltCustomer(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)


class RebuiltCustomerEnvelope(BaseModel):
    model_config = ConfigDict(extra='forbid')

    data: RebuiltCustomer


class RebuiltCustomerListEnvelope(BaseModel):
    model_config = ConfigDict(extra='forbid')

    data: list[RebuiltCustomer]
