from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from domain.outsourcing import OutsourceProcess
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProductCode = Annotated[str, Field(min_length=1, max_length=200)]
FinishingName = Annotated[str, Field(min_length=1, max_length=100)]
FinishingCode = Annotated[str, Field(min_length=1, max_length=100)]
Version = Annotated[str, Field(pattern=r'^[0-9]{2,}$', max_length=100)]
ElementCode = Annotated[str, Field(min_length=1, max_length=100)]
AssemblyCode = Annotated[str, Field(min_length=1, max_length=256)]
ProductName = Annotated[str, Field(min_length=1, max_length=200)]
VersionState = Literal['draft', 'published']
UsageQuantity = Annotated[int, Field(strict=True, gt=0, le=9007199254740991)]


class EngineeringContract(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)


class PointPayload(EngineeringContract):
    x: float
    y: float


class NodeDisplayPayload(EngineeringContract):
    label: str | None = Field(default=None, max_length=500)
    label_position: PointPayload | None = None
    z_index: int | None = None
    rotation: float | None = None


class EdgeDisplayPayload(EngineeringContract):
    source_anchor_id: str | None = Field(default=None, max_length=200)
    target_anchor_id: str | None = Field(default=None, max_length=200)
    start_point: PointPayload | None = None
    end_point: PointPayload | None = None
    points: list[PointPayload] | None = Field(default=None, max_length=1000)
    label: str | None = Field(default=None, max_length=200)
    label_position: PointPayload | None = None
    z_index: int | None = None


class RouteNodePayload(EngineeringContract):
    code: ElementCode
    node_kind: Literal['part', 'operation', 'pending_qc']
    part_code: ProductCode | None = None
    operation_node_code: str | None = Field(default=None, min_length=1, max_length=50)
    assembly_code: AssemblyCode | None = None
    outsource_process: OutsourceProcess | None = None
    x: float
    y: float
    display: NodeDisplayPayload = Field(default_factory=NodeDisplayPayload)


class RouteEdgePayload(EngineeringContract):
    code: ElementCode
    source_node_code: ElementCode
    target_node_code: ElementCode
    display: EdgeDisplayPayload = Field(default_factory=EdgeDisplayPayload)


class RouteGraphPayload(EngineeringContract):
    nodes: list[RouteNodePayload] = Field(default_factory=list, max_length=500)
    edges: list[RouteEdgePayload] = Field(default_factory=list, max_length=2000)


class AssemblyLabelPayload(EngineeringContract):
    assembly_code: AssemblyCode
    assembly_name: str = Field(min_length=1, max_length=500)


class BomItemPayload(EngineeringContract):
    part_code: ProductCode
    part_name: str = Field(min_length=1, max_length=200)
    usage_quantity: UsageQuantity
    remark: str | None = Field(default=None, max_length=1000)


class ProductMappingPayload(EngineeringContract):
    customer_code: str = Field(min_length=1, max_length=200)
    customer_product_code: str = Field(min_length=1, max_length=200)


class CustomerCodeMatchResponse(ProductMappingPayload):
    product_code: ProductCode
    product_name: ProductName
    finishing_code: FinishingCode
    finishing_name: FinishingName


class EngineeringCustomerCodeSearchEnvelope(EngineeringContract):
    data: list[CustomerCodeMatchResponse]


class RevisionPayload(EngineeringContract):
    expected_revision: int = Field(strict=True, gt=0, le=2147483647)


class CreateProductPayload(EngineeringContract):
    product_code: ProductCode
    product_name: ProductName
    finishing_code: FinishingCode
    finishing_name: FinishingName
    version: Version = '01'
    bom_items: list[BomItemPayload] = Field(min_length=1, max_length=1000)
    customer_codes: list[ProductMappingPayload] = Field(default_factory=list, max_length=1000)


class UpdateProductPayload(RevisionPayload):
    product_name: ProductName
    finishing_name: FinishingName


class CreateFinishingPayload(RevisionPayload):
    finishing_code: FinishingCode
    finishing_name: FinishingName
    version: Version = '01'
    source_finishing_code: FinishingCode
    source_version: Version


class CreateVersionPayload(RevisionPayload):
    version: Version
    source_version: Version | None = None


class ReplaceBomPayload(RevisionPayload):
    bom_items: list[BomItemPayload] = Field(min_length=1, max_length=1000)


class ReplaceCustomerCodesPayload(RevisionPayload):
    customer_codes: list[ProductMappingPayload] = Field(max_length=1000)


class SaveRoutePayload(RevisionPayload, RouteGraphPayload):
    nodes: list[RouteNodePayload] = Field(max_length=500)
    edges: list[RouteEdgePayload] = Field(max_length=2000)
    assembly_labels: list[AssemblyLabelPayload] = Field(default_factory=list, max_length=500)


class AssemblyLabelUpdate(EngineeringContract):
    assembly_code: AssemblyCode
    new_assembly_code: AssemblyCode | None = None
    assembly_name: str | None = Field(default=None, min_length=1, max_length=500)
    remark: str | None = Field(default=None, max_length=1000)

    @model_validator(mode='after')
    def require_label_change(self):
        if self.new_assembly_code is None and self.assembly_name is None and 'remark' not in self.model_fields_set:
            raise ValueError('请填写装配体厂编、名称或备注')
        return self


class UpdateAssemblyLabelsPayload(RevisionPayload):
    items: list[AssemblyLabelUpdate] = Field(min_length=1, max_length=500)


class PublishVersionPayload(RevisionPayload):
    pass


class VersionSummaryResponse(EngineeringContract):
    product_code: ProductCode
    finishing_code: FinishingCode
    finishing_name: FinishingName
    version: Version
    state: VersionState


class VersionsEnvelope(EngineeringContract):
    data: list[VersionSummaryResponse]


class ProductSummaryResponse(VersionSummaryResponse):
    product_name: ProductName
    revision: int
    created_at: datetime
    updated_at: datetime
    customer_codes: list[ProductMappingPayload]


class AssemblyChildResponse(EngineeringContract):
    kind: Literal['part', 'assembly']
    item_code: AssemblyCode
    usage_quantity: UsageQuantity


class AssemblyBomResponse(AssemblyLabelPayload):
    remark: str | None = None
    components: list[AssemblyChildResponse]


class ProductDetailResponse(ProductSummaryResponse):
    draft_error: str | None = None
    bom_items: list[BomItemPayload]
    assembly_bom_items: list[AssemblyBomResponse]
    route: RouteGraphPayload


class ProductListEnvelope(EngineeringContract):
    data: list[ProductSummaryResponse]
    total: int


class ProductDetailEnvelope(EngineeringContract):
    data: ProductDetailResponse


class RouteScopeChoice(EngineeringContract):
    kind: Literal["department", "group"]
    code: str
    label: str


class RouteProcessChoice(EngineeringContract):
    code: str
    name: str
    workshop_code: str | None
    workshop_name: str
    group_code: str | None


class RouteProcessChoices(EngineeringContract):
    data: list[RouteProcessChoice]
    next_code: str | None


class ProcessSetMemberInput(EngineeringContract):
    process_code: ElementCode
    inspection_after: Literal["self", "OP-QC-IQC", "OP-QC-IPQC", "OP-QC-FQC", "OP-QC-OQC", "OP-QC-LINE"] | None
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)

    @field_validator("unit_price")
    @classmethod
    def check_price_scale(cls, value: Decimal) -> Decimal:
        # Decimal 的内置位数校验忽略末尾的零，输入精度与前端保持一致。
        if value.as_tuple().exponent < -2:
            raise ValueError("加工单价最多保留两位小数")
        return value


class CreateProcessSetInput(EngineeringContract):
    department_code: ElementCode
    scope_kind: Literal["department", "group"]
    scope_code: ElementCode
    set_version: ElementCode
    members: list[ProcessSetMemberInput] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_inspections(self):
        if any(step.inspection_after is None for step in self.members[:-1]):
            raise ValueError("相邻工艺之间必须选择自检或品质部检验")
        return self


class UpdateProcessSetInput(CreateProcessSetInput):
    expected_version: ElementCode
    expected_members: list[ProcessSetMemberInput] = Field(min_length=1, max_length=500)
