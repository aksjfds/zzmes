"""Check internal document issue permissions without opening a database connection.

docker exec -e APP_ENV=development -e PYTHONPATH=backend/src app python -B scripts/test_handoff_issue_permissions.py
"""

from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch
from uuid import uuid4

from domain import permissions as p
from domain.errors import DomainViolation
from routers import materials_rebuilt as material, workshop_rebuilt as workshop


class IssuePermissions(TestCase):
    def test_issue_and_options(self):
        # Exercise the actual request handlers. Replace only the application calls after authorization.
        write = {"payload": object(), "request_id": uuid4()}
        inbound = {"request_id": uuid4()}
        passed = SimpleNamespace(result_type="passed")
        scrap = SimpleNamespace(result_type="scrap")
        cases = (
            ("stamp", p.STAMP_OUTPUT, workshop.create_stamp_output, (), write),
            ("stamp", p.STAMP_REINSPECT, workshop.reinspect_stamp, ("result",), write),
            ("stamp", p.GRIND_ISSUE, workshop.send_inspection, ("assignment", "job"), write),
            ("stamp", p.MAIN_INSPECTION, workshop.send_main_inspection, (), write),
            ("stamp", p.REPAIR_RETURN, workshop.send_inspection, ("repair", "job"), write),
            ("qc", p.RETURN_CREATE, workshop.open_result_transfer, ("result",), write),
            ("warehouse", p.REQUEST_TICKET, material.outbound, (), write),
            ("machining", p.HANDOFF_CREATE, material.internal, (), write),
            ("qc", p.QC_IN, material.inbound, (passed,), inbound),
            ("qc", p.QC_SCRAP, material.inbound, (scrap,), inbound),
            ("machining", p.SCRAP_IN, material.inbound, (scrap,), inbound),
            ("machining", p.REQUEST_CREATE, material.request_stock, (), write),
        )
        options = (
            ("stamp", p.STAMP_OUTPUT, workshop.stamp_targets, (1,), {}),
            ("stamp", p.GRIND_ISSUE, workshop.inspection_options, ("assignment", "job"), {}),
            ("stamp", p.REPAIR_RETURN, workshop.inspection_options, ("repair", "job"), {}),
            ("qc", p.QC_IN, material.inbound_options, ("result",), {"result_type": "passed"}),
            ("qc", p.QC_SCRAP, material.inbound_options, ("result",), {"result_type": "scrap"}),
            ("machining", p.SCRAP_IN, material.inbound_options, ("result",), {"result_type": "scrap"}),
        )
        grants = {grant for _, grant, *_ in cases} | {
            p.HANDOFF_CANCEL, p.HANDOFF_VIEW, p.QC_RECEIVE, p.RETURN_RECEIVE,
            p.STAMP_INPUT, p.QC_HISTORY, p.GRIND_RESULT, p.REPAIR_RESULT, *p.ORDINARY_RECEIVE.values(),
        }
        with patch.object(material, "materials") as stock, patch.object(workshop, "workshop") as production:
            for department, required, handler, args, kwargs in (*cases, *options):
                for disabled in [None, *sorted(grants)]:
                    permissions = {required} if disabled is None else grants - {disabled}
                    # Assignment submissions share a route. The selected QC decides the final grant.
                    shared = args == ("assignment", "job")
                    if shared and disabled == required:
                        permissions.discard(p.MAIN_INSPECTION)
                    user = dict(id=1, role="production", position="supervisor",
                                department_code=department, permissions=permissions)
                    with self.subTest(route=handler.__name__, required=required, disabled=disabled):
                        stock.reset_mock()
                        production.reset_mock()
                        if disabled == required:
                            with self.assertRaises(DomainViolation) as error:
                                handler(*args, user=user, **kwargs)
                            self.assertEqual(error.exception.status_code, 403)
                            self.assertFalse(stock.method_calls or production.method_calls)
                        else:
                            handler(*args, user=user, **kwargs)
                            call, = stock.method_calls + production.method_calls
                            actor = call.args[1] if handler is workshop.stamp_targets else call.kwargs["actor"]
                            self.assertEqual(actor.permissions, permissions)
                if args == ("assignment", "job"):
                    handler(*args, user={**user, "permissions": {p.MAIN_INSPECTION}}, **kwargs)


if __name__ == "__main__":
    main()
