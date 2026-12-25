from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_qc',
    public_api='modules.departments.qc.api',
    owns=(),
    collaborates_with=('planning',),
)
