from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_stamp',
    public_api='modules.departments.stamp.api',
    owns=(),
    collaborates_with=('planning',),
)
