from modules.errors import DomainError
from modules.planning import accounting_api as api
from sqlalchemy.exc import DBAPIError

from core.database import SessionLocal


def execute_operation(request_id, actor, action_kind, payload, response_model, perform, **subject):
    request = api.OperationRequest(
        request_id=request_id, actor=actor, action_kind=action_kind,
        payload={**subject, "body": payload.model_dump(mode="json")},
    )
    for attempt in range(3):
        try:
            with SessionLocal.begin() as session:
                session.connection(execution_options={"isolation_level": "READ COMMITTED"})

                def apply(journal):
                    result = perform(session, journal)
                    return response_model.model_validate(result).model_dump(mode="json")

                return api.run_operation(session, request, apply)
        except DBAPIError as error:
            code = getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)
            if code not in {"40P01", "40001"}:
                raise
            if attempt == 2:
                raise DomainError("operation_concurrent_conflict", "并发操作冲突，请使用原请求编号重试", status_code=409) from error
