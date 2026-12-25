from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_outsource',
    public_api='modules.departments.outsource.api',
    owns=(),
    collaborates_with=('planning',),
)
