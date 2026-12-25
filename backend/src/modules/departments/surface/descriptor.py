from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(
    name='department_surface',
    public_api='modules.departments.surface.api',
    owns=(),
    collaborates_with=('planning',),
)
