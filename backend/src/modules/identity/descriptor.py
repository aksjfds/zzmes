from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name="identity",
    public_api="modules.identity.api",
    owns=(
        "users",
        "permission",
        "department_permission",
        "user_permission",
        "user_scope",
        "permission_log",
        "user_sessions",
    ),
    collaboration_apis=("modules.identity.read_api",),
    collaborates_with=("organization", "engineering"),
)
