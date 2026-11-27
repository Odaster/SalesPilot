"""Один SELECT в окно SQL. Запись в DWH из него закрыта."""

import re

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|merge|grant|revoke|call|execute|truncate|copy|comment|use|prepare|commit|rollback)\b",
    re.IGNORECASE,
)
_COMMENT = re.compile(r"--|/\*")


def guard_select(sql: str, limit: int = 500) -> str:
    text = sql.strip()
    if not text:
        raise ValueError("Пустой запрос.")
    if len(text) > 8000:
        raise ValueError("Запрос длиннее 8000 символов.")
    if _COMMENT.search(text):
        raise ValueError("Комментарии в этом окне не принимаются.")
    if text.endswith(";"):
        text = text[:-1].strip()
    if ";" in text:
        raise ValueError("Нужен один запрос, без второй команды.")
    if not re.match(r"(?is)^(select|with)\b", text):
        raise ValueError("Разрешён только SELECT.")
    if _FORBIDDEN.search(text):
        raise ValueError("Запрос не должен менять данные.")
    if not re.search(r"(?is)\blimit\s+\d+\s*$", text):
        text = f"{text} limit {int(limit)}"
    return text
