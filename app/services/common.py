from functools import wraps
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

def write_operation(fn):
    @wraps(fn)
    def wrapped(session, *args, **kwargs):
        try:
            result = fn(session, *args, **kwargs)
            session.commit()
            return result
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(409, "Operation conflicts with an existing record or related data") from exc
        except Exception:
            session.rollback()
            raise
    return wrapped

def get_record(session, model, record_id, lock=False):
    query = select(model).where(model.id == record_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    record = session.scalar(query)
    if record is None:
        raise HTTPException(404, f"{model.__name__} with ID {record_id} not found")
    return record
