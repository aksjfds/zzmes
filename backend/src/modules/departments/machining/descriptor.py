from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_machining',
    public_api='modules.departments.machining.api',
    owns=(),
    collaborates_with=('planning',),
)
