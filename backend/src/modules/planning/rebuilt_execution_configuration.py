from dataclasses import dataclass

from domain.execution_rules import InspectionTarget, require_member

from modules.engineering.node_api import requires_process_set
from modules.errors import DomainError
from modules.planning.task_state_api import TaskReference


@dataclass(frozen=True, slots=True)
class ExecutionConfiguration:
    task: TaskReference
    members: tuple[str, ...]
    components: tuple
    inspection_targets: tuple[InspectionTarget, ...]
    main_qc_required: bool
    part_codes: frozenset[str]

    def require_dispatch_process(self, session, process_code):
        task = self.task
        if task.process_set_id is None and requires_process_set(session, task.operation_node_code, task.department_code):
            raise DomainError("process_set_required", "请先在工序任务中配置工艺路线，再派工", status_code=409)
        require_member(self.members, process_code)

    def assembly_inputs(self, item_code):
        return self.components if item_code != self.task.item_code else ()
