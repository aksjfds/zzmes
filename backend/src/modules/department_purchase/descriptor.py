from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name="department_purchase", public_api="modules.department_purchase.api",
    owns=(), collaborates_with=("planning",),
)
