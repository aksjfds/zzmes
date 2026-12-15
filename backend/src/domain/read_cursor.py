"""Typed, bounded positions for keyset reads; authorization always remains in SQL."""

import base64
import binascii
import json
from datetime import date, datetime

from domain.errors import DomainViolation


def encode_cursor(values):
    def value(item):
        if isinstance(item, datetime) and item.tzinfo is not None:
            return ["timestamp", item.isoformat()]
        if isinstance(item, date) and not isinstance(item, datetime):
            return ["date", item.isoformat()]
        if type(item) in (str, int):
            return ["text" if isinstance(item, str) else "integer", item]
        raise ValueError("Cursor keys must be non-null, typed values")
    raw = json.dumps([1, [value(item) for item in values]], ensure_ascii=False, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token, size):
    try:
        if not isinstance(token, str) or not 1 <= len(token) <= 4096:
            raise ValueError
        raw = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        version, keys = json.loads(raw)
        if type(version) is not int or version != 1 or not isinstance(keys, list) or len(keys) != size:
            raise ValueError
        values = []
        for kind, item in keys:
            if (kind == "text" and isinstance(item, str) and len(item) <= 1000
                    or kind == "integer" and type(item) is int and -(2**63) <= item < 2**63):
                values.append(item)
            elif kind == "timestamp" and isinstance(item, str):
                timestamp = datetime.fromisoformat(item)
                if timestamp.tzinfo is None:
                    raise ValueError
                values.append(timestamp)
            elif kind == "date" and isinstance(item, str):
                values.append(date.fromisoformat(item))
            else:
                raise ValueError
        return tuple(values)
    except (ValueError, TypeError, KeyError, UnicodeError, binascii.Error, RecursionError) as error:
        raise DomainViolation("read_cursor_invalid", "分页游标无效，请从首页重新读取", status_code=422) from error
