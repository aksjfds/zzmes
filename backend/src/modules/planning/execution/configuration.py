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

    outsource_process: str | None = None
    inspection_after: tuple[str | None, ...] = ()

    def can_record(self, process_code):
        return not self.members or self._check_for(process_code) == "self"

    def _check_for(self, process_code):
        require_member(self.members, process_code)
        return self.inspection_after[self.members.index(process_code)]

    def assignment_targets(self, process_code):
        if not self.members:
            return tuple(t for t in self.inspection_targets if t.inspection_type == "process")
        check = self._check_for(process_code)
        if check is None:
            return tuple(t for t in self.inspection_targets if t.inspection_type == "main")
        return tuple(t for t in self.inspection_targets if t.inspection_type == "process" and t.qc_node_code == check)

    def require_outsource_process(self, process_code):
        if self.task.department_code == "outsource" and (
            not self.outsource_process or self.outsource_process != process_code
        ):
            raise DomainError("outsource_process_mismatch", "外发工艺与工程路线不符，请刷新后重试", path="process_code")

    def require_dispatch_process(self, session, process_code):
        task = self.task
        if task.process_set_id is None and requires_process_set(session, task.operation_node_code, task.department_code):
            raise DomainError("process_set_required", "请先在工序任务中配置工艺路线，再派工", status_code=409)
        self.require_outsource_process(process_code)
        require_member(self.members, process_code)

    def assembly_inputs(self, item_code):
        return self.components if item_code != self.task.item_code else ()
