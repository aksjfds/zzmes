"""Regression checks for department permissions and document ownership, without DB writes."""

from itertools import combinations
from types import SimpleNamespace
from unittest import TestCase, main

from domain import permissions as p
from domain.operation_actor import OperationActor
from modules.identity.accounts import ACCOUNT_DEPARTMENTS
from modules.identity.permissions import assignable_permissions, defaults
from modules.planning.rebuilt_handoff_queries import document_actions


class AccountPermissions(TestCase):
    def test_department_catalogue(self):
        for department in ACCOUNT_DEPARTMENTS:
            with self.subTest(department=department):
                available = assignable_permissions(department, 'supervisor')
                self.assertEqual(available, assignable_permissions(department, 'clerk'))
                self.assertNotIn(p.ADMIN_ACCOUNTS, available)
                for position in ('supervisor', 'clerk'):
                    self.assertLessEqual(set(defaults(department, position)), available)
                self.assertNotIn(p.LEDGER_REVERSE_OTHERS, defaults(department, 'clerk'))
                self.assertNotIn(p.HANDOFF_CANCEL_OTHERS, defaults(department, 'clerk'))

    def test_document_owner_and_receiver(self):
        codes = [p.HANDOFF_CANCEL, p.HANDOFF_CANCEL_OTHERS, p.HANDOFF_CANCEL_INCOMING,
                 p.LEDGER_REVERSE, p.LEDGER_REVERSE_OTHERS, p.MOVE_RECEIVE]
        for position in ('supervisor', 'clerk'):
            for count in range(len(codes) + 1):
                for grants in combinations(codes, count):
                    actor = OperationActor(1, 'production', 'machining', frozenset(grants), position)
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
