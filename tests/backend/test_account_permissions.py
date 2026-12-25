"""Regression checks for department permissions and document ownership, without DB writes."""

from itertools import combinations
from types import SimpleNamespace
from unittest import TestCase, main

from pydantic import ValidationError

from domain import permissions as p
from domain.operation_actor import OperationActor
from modules.identity.accounts import ACCOUNT_DEPARTMENTS
from modules.identity.permissions import assignable_permissions, defaults
from modules.planning.handoffs.queries import document_actions
from schemas.user import DepartmentAccountCreate, ScopeSelection


class AccountPermissions(TestCase):
    def test_department_catalogue(self):
        for department in ACCOUNT_DEPARTMENTS:
            with self.subTest(department=department):
                available = assignable_permissions(department)
                initial = set(defaults(department))
                self.assertLessEqual(initial, available)
                self.assertNotIn(p.ADMIN_ACCOUNTS, available)
                self.assertNotIn(p.LEDGER_REVERSE_OTHERS, initial)
                self.assertNotIn(p.HANDOFF_CANCEL_OTHERS, initial)
                if department == 'warehouse':
                    self.assertFalse(initial & {p.WAREHOUSE_TRANSFER, p.WAREHOUSE_MANUAL, p.SALES_RECORDS})
                if department == 'stamp':
                    self.assertFalse(initial & {p.REPAIR_ASSIGN, p.ROUTE_VIEW, p.ROUTE_CREATE, p.ROUTE_CONFIGURE})

    def test_account_scope_contract(self):
        payload = dict(username='test', name='测试', department='polishing', password='test-password',
                       scopes=[dict(scope_type='operation', scope_code=code)
                               for code in ('OP-GRINDING', 'OP-VIBRATION')])
        self.assertEqual(len(DepartmentAccountCreate(**payload).scopes), 2)
        with self.assertRaises(ValidationError):
            DepartmentAccountCreate(**payload, position='supervisor')
        for kind, code in [('department', 'polishing'), ('workshop', 'W-CNC1')]:
            with self.assertRaises(ValidationError):
                ScopeSelection(scope_type=kind, scope_code=code)
        bins = [dict(scope_type='warehouse', scope_code=code) for code in ('WH-01', 'WH-02')]
        self.assertEqual(len(DepartmentAccountCreate(**{**payload, 'department': 'warehouse', 'scopes': bins}).scopes), 2)

    def test_document_owner_and_receiver(self):
        codes = [p.HANDOFF_CANCEL, p.HANDOFF_CANCEL_OTHERS, p.HANDOFF_CANCEL_INCOMING,
                 p.LEDGER_REVERSE, p.LEDGER_REVERSE_OTHERS, p.MOVE_RECEIVE]
        for count in range(len(codes) + 1):
            for grants in combinations(codes, count):
                actor = OperationActor(1, 'production', 'machining', frozenset(grants))
                self.assertEqual(p.may_reverse(actor, 1), p.LEDGER_REVERSE in grants)
                self.assertEqual(p.may_reverse(actor, 2), p.LEDGER_REVERSE_OTHERS in grants)
                row = SimpleNamespace(reversed_by=None, received_at=None, move_type='operation_transfer',
                                      from_department_code='machining', to_department_code='machining', created_by=1)
                self.assertEqual(document_actions(actor, row, receiver_scope=False),
                                 (False, p.HANDOFF_CANCEL in grants))
                row.created_by = 2
                self.assertEqual(document_actions(actor, row, receiver_scope=False),
                                 (False, p.HANDOFF_CANCEL_OTHERS in grants))
                self.assertEqual(document_actions(actor, row, receiver_scope=True, sender_scope=False),
                                 (p.MOVE_RECEIVE in grants, p.HANDOFF_CANCEL_INCOMING in grants))
                row.received_at = True
                self.assertEqual(document_actions(actor, row, receiver_scope=True), (False, False))


if __name__ == '__main__':
    main()
