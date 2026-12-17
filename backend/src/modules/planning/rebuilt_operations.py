"""Account-scoped idempotency and a completed operation header inserted as the last seal."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from json import dumps, loads
from uuid import UUID

from domain.operation_actor import OperationActor
from sqlalchemy import func, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_ledger import (
    OperationLedger,
    operation_ledger_no_sequence,
)
from modules.planning.rebuilt_posting import post_batch, prepare_batch
from modules.planning.rebuilt_quantity_sql import lock_keys
from modules.planning.rebuilt_reverse_posting import reverse_posting


@dataclass(frozen=True, slots=True)
class OperationRequest:
    request_id: UUID
    action_kind: str
    actor: OperationActor
    payload: dict


def _json_text(data):
    return dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(request):
    actor = request.actor
    return sha256(_json_text({
        "action": request.action_kind, "actor_id": actor.actor_id, "actor_role": actor.actor_role,
        "position": actor.position, "authorization": actor.evidence_scope(), "payload": request.payload,
    }).encode()).hexdigest()


class OperationJournal:
    def __init__(self, session, number):
        self._session = session
        self.no = number
        self._operated_at = None
        self._record = None
        self._receipt_note = None
        self._posted = False
        self._sealed = False
        self._failed = False
        self._prepared = None

    @property
    def operated_at(self):
        """First accessed after the caller's L1-L4 locks, before creating business facts."""
        if self._operated_at is None:
            self._operated_at = self._session.scalar(select(func.clock_timestamp()))
        return self._operated_at

    def record(self, record_kind, record_no, *, receipt_note=None):
        if self._record is not None or self._sealed:
            raise ValueError("An operation records exactly one business root")
        if not record_kind or not record_no:
            raise ValueError("A business root is required")
        self._record = (record_kind, record_no)
        self._receipt_note = receipt_note

    def post(self, batch, *, delivery_locks=None):
        if self._record is None or self._posted or self._sealed:
            raise ValueError("Record the root, then post one complete batch before sealing")
        self._posted = True
        try:
            return post_batch(
                self._session, batch, ledger_no=self.no, operated_at=self.operated_at,
                record_kind=self._record[0], record_no=self._record[1], delivery_locks=delivery_locks,
                prepared=self._prepared,
            )
        except Exception:
            self._failed = True
            raise

    def reverse(self, original_no):
        if self._record is None or self._prepared is not None or self._posted or self._sealed or self._failed:
            raise ValueError("Record the root, then reverse one original operation before sealing")
        self._posted = True
        try:
            reverse_posting(self._session, original_no, ledger_no=self.no, operated_at=self.operated_at)
        except Exception:
            self._failed = True
            raise

    def prepare(self, batch):
        if self._record is None or self._prepared is not None or self._posted or self._sealed or self._failed:
            raise ValueError("Prepare one complete batch after recording its root")
        try:
            self._prepared = prepare_batch(self._session, batch, record_kind=self._record[0], record_no=self._record[1])
            return dict(self._prepared.locked.references)
        except Exception:
            self._failed = True
            raise

    def seal(self, request, digest, result):
        if self._record is None or self._sealed or self._failed or (self._prepared is not None and not self._posted):
            raise ValueError("An operation must record its business result exactly once")
        self._session.flush()
        self._session.add(OperationLedger(
            receipt_note=self._receipt_note,
            no=self.no, action_kind=request.action_kind, record_kind=self._record[0], record_no=self._record[1],
            actor_id=request.actor.actor_id, department_code=request.actor.department_code,
            operated_at=self.operated_at, request_id=request.request_id, request_digest=digest, result_payload=result,
        ))
        self._session.flush()
        self._sealed = True


def run_operation(session, request: OperationRequest, apply: Callable[[OperationJournal], dict]):
    """Caller validates current identity, CSRF and action authorization before this boundary."""
    if not isinstance(request.request_id, UUID):
        raise DomainError("operation_request_invalid", "写入操作必须提供UUID请求编号")
    fingerprint = _fingerprint(request)
    lock_keys(session, "request", [f"{request.actor.actor_id}:{request.request_id}"])
    previous = session.scalar(select(OperationLedger).where(
        OperationLedger.actor_id == request.actor.actor_id, OperationLedger.request_id == request.request_id,
    ))
    if previous is not None:
        if previous.request_digest != fingerprint:
            raise DomainError("operation_request_conflict", "该请求编号已用于其他操作、参数或授权范围", status_code=409)
        return loads(_json_text(previous.result_payload))
    # Normal commands run concurrently. A reversal checks downstream facts and
    # restores sources under the exclusive side of this transaction barrier.
    barrier = (func.pg_advisory_xact_lock if request.action_kind in {"operation_reverse", "document_cancel"}
               else func.pg_advisory_xact_lock_shared)
    session.execute(select(barrier(func.hashtextextended("zzerp:reverse-posting", 0))))
    sequence = session.scalar(select(operation_ledger_no_sequence.next_value()))
    number = f"L-{sequence}"
    session.execute(select(func.assert_operation_open(number)))
    journal = OperationJournal(session, number)
    result = apply(journal)
    if not isinstance(result, dict):
        raise TypeError("An operation must return a JSON object")
    result = loads(_json_text(result))
    journal.seal(request, fingerprint, result)
    return result
