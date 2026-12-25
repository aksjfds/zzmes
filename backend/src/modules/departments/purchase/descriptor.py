from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name="department_purchase", public_api="modules.departments.purchase.api",
    owns=(), collaborates_with=("planning",),
)
