"""Имя текущей учётной записи Windows из NTLM, без проверки пароля.

Браузер на Windows сам присылает имя уже вошедшего пользователя, если сайт
ему разрешён. Пароль в этом сообщении не читается: вход всё равно подтверждает
LDAP. Подделать можно только подсказку в поле, не сессию.
"""

from __future__ import annotations

import base64
import os
import struct

_SIG = b"NTLMSSP\x00"


def challenge_token() -> str:
    target = struct.pack("<HHI", 0, 0, 56)
    flags = struct.pack("<I", 0x00088215)
    raw = _SIG + struct.pack("<I", 2) + target + flags + os.urandom(8) + (b"\x00" * 8) + struct.pack("<HHI", 0, 0, 56)
    return base64.b64encode(raw).decode("ascii")


def read_ntlm(token: str) -> tuple[int, str | None]:
    try:
        raw = base64.b64decode(token.strip(), validate=False)
    except Exception:
        return 0, None
    if len(raw) < 12 or not raw.startswith(_SIG):
        return 0, None
    kind = struct.unpack_from("<I", raw, 8)[0]
    if kind == 1:
        return 1, None
    if kind == 3:
        return 3, _login(raw)
    return 0, None


def _login(raw: bytes) -> str | None:
    if len(raw) < 64:
        return None
    user = _text(_slice(raw, 36))
    domain = _text(_slice(raw, 28))
    if not user:
        return None
    dns = _dns_domain(_slice(raw, 20))
    if dns and "@" not in user:
        return f"{user}@{dns}".lower()
    if domain:
        return f"{domain}\\{user}"
    return user


def _slice(raw: bytes, offset: int) -> bytes:
    length, _allocated, start = struct.unpack_from("<HHI", raw, offset)
    end = start + length
    if start < 0 or end > len(raw):
        return b""
    return raw[start:end]


def _text(blob: bytes) -> str:
    if not blob:
        return ""
    if len(blob) >= 2 and blob[1] == 0:
        return blob.decode("utf-16-le", errors="ignore").strip("\x00 ").strip()
    return blob.decode("latin-1", errors="ignore").strip("\x00 ").strip()


def _dns_domain(nt_response: bytes) -> str:
    """Домен DNS лежит открытым текстом в хвосте ответа NTLMv2."""
    if len(nt_response) < 44 or nt_response[16] != 1:
        return ""
    av = nt_response[44:]
    for _ in range(16):
        if len(av) < 4:
            return ""
        av_id, av_len = struct.unpack_from("<HH", av, 0)
        value = av[4 : 4 + av_len]
        if av_id == 0 or len(value) < av_len:
            return ""
        if av_id == 4:
            return _text(value).rstrip(".").lower()
        av = av[4 + av_len :]
    return ""
