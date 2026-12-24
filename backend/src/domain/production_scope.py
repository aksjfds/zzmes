def requires_production_scope(department, position):
    return bool(department) and (position == 'clerk' or (position == 'supervisor' and department == 'polishing'))


class ProductionScope(str):
    """Department scope carrying an account's operation-node and workshop grants."""

    def __new__(cls, department, operation_node_codes, workshop_codes):
        scope = super().__new__(cls, department)
        scope.operation_node_codes = frozenset(operation_node_codes)
        scope.workshop_codes = frozenset(workshop_codes)
        return scope


def operation_scope(scope):
    return scope.operation_node_codes if isinstance(scope, ProductionScope) else None


def workshop_scope(scope):
    return scope.workshop_codes if isinstance(scope, ProductionScope) else None
