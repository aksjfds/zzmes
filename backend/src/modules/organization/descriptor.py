from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name="organization",
    public_api="modules.organization.api",
    owns=(
        "department",
        "group",
        "workshop",
        "worker",
        "process",
    ),
    collaboration_apis=(
        "modules.organization.read_api",
        "modules.organization.planning_catalog",
    ),
)
