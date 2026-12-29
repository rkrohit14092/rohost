"""Credential vault — OS keychain, never plain files.

Passwords/API keys go to the operating system's credential store
(Windows Credential Manager, macOS Keychain, Linux Secret Service)
via the `keyring` package. Rohost never writes secrets to its home,
memory, logs or git. Browser logins live as session cookies inside
the local browser profile. If no OS keychain is available, Rohost
refuses to store the secret rather than saving it in plain text.
"""
from __future__ import annotations

SERVICE = "rohost"


def _keyring():
    try:
        import keyring
        return keyring
    except ImportError:
        return None


def vault_set(name: str, secret: str) -> bool:
    kr = _keyring()
    if kr is None:
        return False
    kr.set_password(SERVICE, name, secret)
    return True


def vault_get(name: str) -> str | None:
    kr = _keyring()
    return kr.get_password(SERVICE, name) if kr else None


def vault_delete(name: str) -> bool:
    kr = _keyring()
    if kr is None:
        return False
    try:
        kr.delete_password(SERVICE, name)
        return True
    except Exception:
        return False
