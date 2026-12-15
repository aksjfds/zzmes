from dataclasses import dataclass

from domain.execution_rules import ExecutionStep, InspectionTarget

from modules.planning.task_state_api import TaskReference


@dataclass(frozen=True, slots=True)
class ExecutionConfiguration:
    task: TaskReference
    steps: tuple[ExecutionStep, ...]
    components: tuple
    inspection_targets: tuple[InspectionTarget, ...]
    main_qc_required: bool
    part_codes: frozenset[str]

    def assembly_inputs(self, step_no):
        first = next((step.step_no for step in self.steps if step.department_code != "qc"), None)
        return self.components if step_no == first else ()
