"""Проверка доменного входа через LDAP-привязку к Active Directory.

Контроллер домена берётся из LDAP_URL. Если адрес не задан, он собирается
из домена логина: user@company.local -> ldap://company.local.
Тестовые учётные записи сюда не попадают.
"""

import os
from dataclasses import dataclass

TEST_LOGINS = frozenset(
    {
        "owner@company.local",
        "analyst@company.local",
        "planner@company.local",
        "warehouse@company.local",
    }
)


class DomainError(Exception):
    pass


@dataclass(frozen=True)
class DomainIdentity:
    login: str
    display_name: str


def normalize_login(value: str) -> str:
    text = value.strip()
    if "\\" in text:
        domain, user = text.split("\\", 1)
        text = f"{user}@{domain}"
    return text.lower()


def is_test_login(login: str) -> bool:
    return normalize_login(login) in TEST_LOGINS


def authenticate(login: str, password: str) -> DomainIdentity:
    canonical = normalize_login(login)
    if "@" not in canonical or not password:
        raise DomainError("Для доменного входа укажите логин user@domain и пароль Active Directory.")
    domain = canonical.split("@", 1)[1]
    url = os.environ.get("LDAP_URL", "").strip() or f"ldap://{domain}"
    base = os.environ.get("LDAP_BASE", "").strip() or _naming_context(domain)
    try:
        from ldap3 import SUBTREE, Connection, Server
        from ldap3.core.exceptions import LDAPException
        from ldap3.utils.conv import escape_filter_chars
    except ImportError as exc:
        raise DomainError("В приложении нет библиотеки ldap3, доменная проверка недоступна.") from exc
    try:
        server = Server(url, connect_timeout=5, get_info=None)
        connection = Connection(server, user=canonical, password=password, auto_bind=True, receive_timeout=8)
    except Exception as exc:
        message = str(exc)
        if "invalidCredentials" in message or "data 52e" in message:
            raise DomainError("Active Directory не принял логин или пароль.") from exc
        raise DomainError(f"Нет связи с контроллером домена ({url}). Проверьте LDAP_URL.") from exc
    display = canonical
    try:
        connection.search(
            search_base=base,
            search_filter=f"(userPrincipalName={escape_filter_chars(canonical)})",
            search_scope=SUBTREE,
            attributes=["userPrincipalName", "displayName", "userAccountControl"],
        )
        if connection.entries:
            entry = connection.entries[0]
            account = _attribute(entry, "userAccountControl")
            if account is not None and int(account) & 2:
                raise DomainError("Учётная запись в Active Directory отключена.")
            found = _attribute(entry, "userPrincipalName")
            if found:
                canonical = str(found).lower()
            name = _attribute(entry, "displayName")
            if name:
                display = str(name)
    except DomainError:
        raise
    except LDAPException:
        pass
    finally:
        connection.unbind()
    return DomainIdentity(login=canonical, display_name=display)


def _naming_context(domain: str) -> str:
    return ",".join(f"DC={part}" for part in domain.split(".") if part)


def _attribute(entry, name: str):
    value = getattr(entry, name, None)
    if value is None:
        return None
    raw = getattr(value, "value", value)
    if raw in ("", []):
        return None
    return raw
