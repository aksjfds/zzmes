from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_assembly',
    public_api='modules.departments.assembly.api',
    owns=(),
    collaborates_with=('planning',),
)
