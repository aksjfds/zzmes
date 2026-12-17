from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name="engineering",
    public_api="modules.engineering.api",
    owns=(
        "product",
        "product_version",
        "product_edition",
        "product_mapping",
        "product_part",
        "product_part_bom",
        "product_assembly",
        "product_assembly_bom",
        "product_material",
        "product_operation_node",
        "product_route",
        "product_route_node",
        "product_route_edge",
        "process_set",
        "process_set_member",
    ),
    collaborates_with=(
        "sales",
        "organization",
    ),
    collaboration_apis=(
        "modules.engineering.rebuilt_planning_api",
        "modules.engineering.node_api",
    ),
)
