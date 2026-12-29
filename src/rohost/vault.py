"""Credential vault — OS keychain, never plain files.

Passwords/API keys go to the operating system's credential store
(Windows Credential Manager, macOS Keychain, Linux Secret Service)
via the `keyring` package. Rohost never writes secrets to its home,
memory, logs or git. Browser logins live as session cookies inside
the local browser profile. If no OS keychain is available, Rohost
refuses to store the secret rather than saving it in plain text.
"""
from __future__ import annotations

import platform

SERVICE = "rohost"


def _keyring():
    try:
        import keyring
        return keyring
    except ImportError:
        return None


def store_name() -> str:
    """User-facing name of this OS's credential store."""
    system = platform.system()
    if system == "Windows":
        return "Windows Credential Manager"
    if system == "Darwin":
        return "macOS Keychain"
    if system == "Linux":
        return "Linux Secret Service"
    return "OS keychain"


def vault_available() -> bool:
    """True only if a real OS keychain backend will accept secrets.

    The `keyring` package being importable is not enough: with no
    backend it falls back to a fail/null keyring that raises or
    silently drops values, and Rohost must refuse rather than
    pretend a password was saved safely."""
    kr = _keyring()
    if kr is None:
        return False
    try:
        backend = kr.get_keyring()
    except Exception:  # noqa: BLE001
        return False
    module = type(backend).__module__ or ""
    return not (module.endswith(".fail") or module.endswith(".null")
                or "fail" in type(backend).__name__.lower())


def vault_set(name: str, secret: str) -> bool:
    if not vault_available():
        return False
    try:
        _keyring().set_password(SERVICE, name, secret)
        return True
    except Exception:  # noqa: BLE001 — caller reports refusal
        return False


def vault_get(name: str) -> str | None:
    kr = _keyring()
    if kr is None:
        return None
    try:
        return kr.get_password(SERVICE, name)
    except Exception:  # noqa: BLE001
        return None


def vault_delete(name: str) -> bool:
    kr = _keyring()
    if kr is None:
        return False
    try:
        kr.delete_password(SERVICE, name)
        return True
    except Exception:
        return False
