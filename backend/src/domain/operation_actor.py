from dataclasses import dataclass

from domain.production_scope import operation_scope, workshop_scope


@dataclass(frozen=True, slots=True)
class OperationActor:
    actor_id: int
    actor_role: str
    scope: str | None
    permissions: frozenset[str]
    position: str | None = None
    worker_code: str | None = None

    @property
    def department_code(self):
        return str(self.scope) if self.scope is not None else None

    def evidence_scope(self):
        nodes, shops = operation_scope(self.scope), workshop_scope(self.scope)
        return {
            "department_code": self.department_code,
            "operation_node_codes": sorted(nodes) if nodes is not None else None,
            "workshop_codes": sorted(shops) if shops is not None else None,
            "permissions": sorted(self.permissions), "worker_code": self.worker_code,
        }
