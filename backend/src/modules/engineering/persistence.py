"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import datetime
from decimal import Decimal

from core.schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    Computed,
    Double,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_btrim_1"),
        CheckConstraint("revision > 0", name="ck_product_revision_2"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class ProductFinishing(Base):
    __tablename__ = "product_finishing"
    __table_args__ = (
        ForeignKeyConstraint(["product_code"], ["product.code"], name="fk_product_finishing_product_code"),
        CheckConstraint("char_length(finishing_name) <= 100 AND finishing_name ~ '[^[:space:]]'", name="ck_product_finishing_name"),
    )

    product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    finishing_name: Mapped[str] = mapped_column(Text, nullable=False)


class ProductVersion(Base):
    __tablename__ = "product_version"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_code","finishing_code"],
            ["product_finishing.product_code","product_finishing.finishing_code"],
            name="fk_product_version_product_code_finishing_code",
        ),
        CheckConstraint("version ~ '^[0-9]{2,}$'", name="ck_product_version_version_2"),
        CheckConstraint("state IN ('draft', 'published')", name="ck_product_version_state_3"),
    )

    product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    version: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))


class ProductMapping(Base):
    __tablename__ = "product_mapping"
    __table_args__ = (
        ForeignKeyConstraint(["customer_code"], ["customer.code"], name="fk_product_mapping_customer_code"),
        ForeignKeyConstraint(
            ["product_code","finishing_code"],
            ["product_finishing.product_code","product_finishing.finishing_code"],
            name="fk_product_mapping_product_code_finishing_code",
        ),
        CheckConstraint("btrim(customer_product_code) <> ''", name="ck_product_mapping_btrim_3"),
        Index("idx_product_mapping_product_code_finishing_code", "product_code", "finishing_code"),
    )

    customer_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    customer_product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)


class ProductPart(Base):
    __tablename__ = "product_part"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_part_btrim_1"),
        ForeignKeyConstraint(["product_code"], ["product.code"], name="fk_product_part_product_code"),
    )

    product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    part_name: Mapped[str] = mapped_column(Text, nullable=False)


class ProductPartBom(Base):
    __tablename__ = "product_part_bom"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_code","finishing_code"],
            ["product_finishing.product_code","product_finishing.finishing_code"],
            name="fk_product_part_bom_product_code_finishing_code",
        ),
        ForeignKeyConstraint(
            ["product_code","part_code"],
            ["product_part.product_code","product_part.code"],
            name="fk_product_part_bom_product_code_part_code",
        ),
        UniqueConstraint(
            "product_code",
            "finishing_code",
            "part_code",
            "usage_quantity",
            name="uq_product_part_bom_finishing_part_usage",
        ),
        CheckConstraint(
            "usage_quantity BETWEEN 1 AND 9007199254740991",
            name="ck_product_part_bom_usage_quantity_4",
        ),
        Index("idx_product_part_bom_product_code_part_code", "product_code", "part_code"),
    )

    product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    part_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    usage_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProductAssembly(Base):
    __tablename__ = "product_assembly"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_assembly_btrim_1"),
        ForeignKeyConstraint(
            ["product_code","finishing_code"],
            ["product_finishing.product_code","product_finishing.finishing_code"],
            name="fk_product_assembly_product_code_finishing_code",
        ),
        UniqueConstraint(
            "product_code",
            "finishing_code",
            "code",
            name="uq_product_assembly_product_code_finishing_code_code",
        ),
        UniqueConstraint("id", "product_code", "finishing_code", name="uq_product_assembly_id_product_code_finishing_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    assembly_name: Mapped[str] = mapped_column(Text, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProductAssemblyBom(Base):
    __tablename__ = "product_assembly_bom"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assembly_id","product_code","finishing_code"],
            ["product_assembly.id","product_assembly.product_code","product_assembly.finishing_code"],
            name="fk_product_assembly_bom_assembly_id_product_code_finishing_code",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","part_code","usage_quantity"],
            [
                "product_part_bom.product_code",
                "product_part_bom.finishing_code",
                "product_part_bom.part_code",
                "product_part_bom.usage_quantity",
            ],
            name="fk_product_assembly_bom_finishing_part_usage",
        ),
        ForeignKeyConstraint(
            ["child_assembly_id","product_code","finishing_code"],
            ["product_assembly.id","product_assembly.product_code","product_assembly.finishing_code"],
            name="fk_product_assembly_bom_child_assembly_id_product_finishing",
        ),
        UniqueConstraint(
            "assembly_id",
            "part_code",
            "child_assembly_id",
            name="uq_product_assembly_bom_assembly_id_part_code_child_assembly_id",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "usage_quantity BETWEEN 1 AND 9007199254740991",
            name="ck_product_assembly_bom_usage_quantity_5",
        ),
        CheckConstraint(
            "(child_kind = 'part' AND part_code IS NOT NULL AND child_assembly_id IS NULL) OR "
            "(child_kind = 'assembly' AND part_code IS NULL AND child_assembly_id IS NOT NULL AND "
            "child_assembly_id <> assembly_id AND usage_quantity = 1)",
            name="ck_product_assembly_bom_child_kind_6",
        ),
        Index(
            "idx_product_assembly_bom_child_assembly_id_active",
            "child_assembly_id",
            postgresql_where=text("child_assembly_id IS NOT NULL"),
        ),
        Index(
            "idx_product_assembly_bom_finishing_part_usage",
            "product_code",
            "finishing_code",
            "part_code",
            "usage_quantity",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    assembly_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    child_kind: Mapped[str] = mapped_column(Text, nullable=False)
    part_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    child_assembly_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    usage_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ProductMaterial(Base):
    __tablename__ = "product_material"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_code","finishing_code"],
            ["product_finishing.product_code","product_finishing.finishing_code"],
            name="fk_product_material_product_code_finishing_code",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","part_code"],
            ["product_part_bom.product_code","product_part_bom.finishing_code","product_part_bom.part_code"],
            name="fk_product_material_product_code_finishing_code_part_code",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","assembly_code"],
            ["product_assembly.product_code","product_assembly.finishing_code","product_assembly.code"],
            name="fk_product_material_product_code_finishing_code_assembly_code",
        ),
        UniqueConstraint(
            "product_code",
            "finishing_code",
            "item_code",
            "item_kind",
            name="uq_product_material_product_finishing_item_code_item_kind",
        ),
        CheckConstraint(
            "item_kind IN ('part', 'assembly', 'finished')",
            name="ck_product_material_item_kind_5",
        ),
        CheckConstraint(
            "item_kind <> 'finished' OR item_code = product_code",
            name="ck_product_material_item_kind_6",
        ),
        Index(
            "idx_product_material_product_finishing_assembly_code_active",
            "product_code",
            "finishing_code",
            "assembly_code",
            postgresql_where=text("assembly_code IS NOT NULL"),
        ),
    )

    product_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    item_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    item_kind: Mapped[str] = mapped_column(Text, nullable=False)
    part_code: Mapped[str | None] = mapped_column(
        Text,
        Computed("CASE WHEN item_kind = 'part' THEN item_code END", persisted=True),
        nullable=True,
    )
    assembly_code: Mapped[str | None] = mapped_column(
        Text,
        Computed("CASE WHEN item_kind = 'assembly' THEN item_code END", persisted=True),
        nullable=True,
    )


class ProductOperationNode(Base):
    __tablename__ = "product_operation_node"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_operation_node_btrim_1"),
        ForeignKeyConstraint(
            ["department_code"],
            ["department.code"],
            name="fk_product_operation_node_department_code",
        ),
        ForeignKeyConstraint(
            ["group_code","department_code"],
            ["group.code","group.department_code"],
            name="fk_product_operation_node_group_code_department_code",
        ),
        ForeignKeyConstraint(
            ["workshop_code","department_code"],
            ["workshop.code","workshop.department_code"],
            name="fk_product_operation_node_workshop_code_department_code",
        ),
        UniqueConstraint("code", "department_code", name="uq_product_operation_node_code_department_code"),
        UniqueConstraint(
            "code",
            "department_code",
            "workshop_code",
            name="uq_product_operation_node_code_department_code_workshop_code",
        ),
        CheckConstraint(
            "num_nonnulls(group_code, workshop_code) <= 1",
            name="ck_product_operation_node_num_nonnulls_7",
        ),
        CheckConstraint(
            "department_code <> 'qc' OR (group_code IS NULL AND workshop_code IS NOT NULL)",
            name="ck_product_operation_node_department_code_8",
        ),
        Index("idx_product_operation_node_department_code_code", "department_code", "code"),
        Index(
            "idx_product_operation_node_group_code_department_code_active",
            "group_code",
            "department_code",
            postgresql_where=text("group_code IS NOT NULL"),
        ),
        Index(
            "idx_product_operation_node_workshop_code_department_code_active",
            "workshop_code",
            "department_code",
            postgresql_where=text("workshop_code IS NOT NULL"),
        ),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    workshop_code: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProductRoute(Base):
    __tablename__ = "product_route"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_code","finishing_code","version"],
            ["product_version.product_code","product_version.finishing_code","product_version.version"],
            name="fk_product_route_product_code_finishing_code_version",
        ),
        UniqueConstraint(
            "product_code",
            "finishing_code",
            "version",
            name="uq_product_route_product_code_finishing_code_version",
        ),
        UniqueConstraint(
            "id",
            "product_code",
            "finishing_code",
            "version",
            name="uq_product_route_id_product_code_finishing_code_version",
        ),
        UniqueConstraint("id", "product_code", "finishing_code", name="uq_product_route_id_product_code_finishing_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    draft_graph: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)


class ProductRouteNode(Base):
    __tablename__ = "product_route_node"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_route_node_btrim_1"),
        ForeignKeyConstraint(
            ["route_id","product_code","finishing_code"],
            ["product_route.id","product_route.product_code","product_route.finishing_code"],
            name="fk_product_route_node_route_id_product_code_finishing_code",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","part_code"],
            ["product_part_bom.product_code","product_part_bom.finishing_code","product_part_bom.part_code"],
            name="fk_product_route_node_product_code_finishing_code_part_code",
        ),
        ForeignKeyConstraint(
            ["assembly_id","product_code","finishing_code"],
            ["product_assembly.id","product_assembly.product_code","product_assembly.finishing_code"],
            name="fk_product_route_node_assembly_id_product_code_finishing_code",
        ),
        ForeignKeyConstraint(
            ["operation_node_code"],
            ["product_operation_node.code"],
            name="fk_product_route_node_operation_node_code",
        ),
        UniqueConstraint(
            "route_id",
            "code",
            "operation_node_code",
            name="uq_product_route_node_route_id_code_operation_node_code",
        ),
        CheckConstraint(
            "(node_kind = 'part' AND part_code IS NOT NULL AND operation_node_code IS NULL AND "
            "assembly_id IS NULL) OR (node_kind = 'operation' AND part_code IS NULL AND "
            "operation_node_code IS NOT NULL)",
            name="ck_product_route_node_node_kind_7",
        ),
        CheckConstraint("jsonb_typeof(display) = 'object'", name="ck_product_route_node_jsonb_typeof_8"),
        Index(
            "uq_product_route_node_route_id_part_code_active",
            "route_id",
            "part_code",
            unique=True,
            postgresql_where=text("part_code IS NOT NULL"),
        ),
        Index(
            "idx_product_route_node_operation_node_code_route_id_active",
            "operation_node_code",
            "route_id",
            postgresql_where=text("operation_node_code IS NOT NULL"),
        ),
        Index(
            "idx_product_route_node_assembly_id_product_finishing_active",
            "assembly_id",
            "product_code",
            "finishing_code",
            postgresql_where=text("assembly_id IS NOT NULL"),
        ),
        Index("idx_product_route_node_product_code_reference", "product_code"),
    )

    route_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    node_kind: Mapped[str] = mapped_column(Text, nullable=False)
    part_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    operation_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    assembly_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    outsource_process: Mapped[str | None] = mapped_column(Text, nullable=True)
    x: Mapped[float] = mapped_column(Double, nullable=False, server_default=text("0"))
    y: Mapped[float] = mapped_column(Double, nullable=False, server_default=text("0"))
    display: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::JSONB"))


class ProductRouteEdge(Base):
    __tablename__ = "product_route_edge"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_product_route_edge_btrim_1"),
        ForeignKeyConstraint(
            ["route_id","source_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_product_route_edge_route_id_source_node_code",
        ),
        ForeignKeyConstraint(
            ["route_id","target_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_product_route_edge_route_id_target_node_code",
        ),
        UniqueConstraint(
            "route_id",
            "source_node_code",
            "target_node_code",
            name="uq_product_route_edge_route_id_source_node_code_target_7bb22b79",
        ),
        CheckConstraint(
            "source_node_code <> target_node_code",
            name="ck_product_route_edge_source_node_code_5",
        ),
        CheckConstraint("jsonb_typeof(display) = 'object'", name="ck_product_route_edge_jsonb_typeof_6"),
        Index(
            "idx_product_route_edge_route_id_target_node_code_sourc_50975d6e",
            "route_id",
            "target_node_code",
            "source_node_code",
        ),
    )

    route_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    source_node_code: Mapped[str] = mapped_column(Text, nullable=False)
    target_node_code: Mapped[str] = mapped_column(Text, nullable=False)
    display: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::JSONB"))


class ProcessSet(Base):
    __tablename__ = "process_set"
    __table_args__ = (
        ForeignKeyConstraint(["product_code"], ["product.code"], name="fk_process_set_product_code"),
        ForeignKeyConstraint(
            ["department_code"],
            ["department.code"],
            name="fk_process_set_department_code",
        ),
        CheckConstraint(
            "scope_kind IN ('department', 'group')",
            name="ck_process_set_scope_kind_3",
        ),
        UniqueConstraint(
            "scope_kind",
            "scope_code",
            "product_code",
            "set_version",
            name="uq_process_set_scope_kind_scope_code_product_code_7107828f",
        ),
        UniqueConstraint("id", "product_code", name="uq_process_set_id_product_code"),
        Index("idx_process_set_department_code_product_code_id", "department_code", "product_code", "id"),
        Index("idx_process_set_scope_kind_scope_code", "scope_kind", "scope_code"),
        Index("idx_process_set_product_code_reference", "product_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    scope_kind: Mapped[str] = mapped_column(Text, nullable=False)
    scope_code: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    set_version: Mapped[str] = mapped_column(Text, nullable=False)


class ProcessSetMember(Base):
    __tablename__ = "process_set_member"
    __table_args__ = (
        ForeignKeyConstraint(
            ["process_set_id"],
            ["process_set.id"],
            name="fk_process_set_member_process_set_id",
        ),
        ForeignKeyConstraint(["process_code"], ["process.code"], name="fk_process_set_member_process_code"),
        UniqueConstraint("process_set_id", "step_no", name="uq_process_set_member_step"),
        CheckConstraint("step_no > 0", name="ck_process_set_member_step"),
        CheckConstraint(
            "inspection_after IN ('self', 'OP-QC-IQC', 'OP-QC-IPQC', 'OP-QC-FQC', 'OP-QC-OQC', 'OP-QC-LINE')",
            name="ck_process_set_member_inspection_after",
        ),
        CheckConstraint("unit_price >= 0", name="ck_process_set_member_unit_price_5"),
        Index("idx_process_set_member_process_code", "process_code"),
    )

    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    process_set_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    process_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    inspection_after: Mapped[str | None] = mapped_column(Text, nullable=True)
