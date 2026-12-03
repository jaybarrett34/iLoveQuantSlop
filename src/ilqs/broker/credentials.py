"""ProjectX (TopstepX) credentials without putting the API key in a file.

The key lives in the macOS Keychain (service ``ilqs-projectx``, account = the
ProjectX user name). Only the non-secret user name and account choice are kept
on disk, in ``cache/projectx.json``. ``TSX_USER`` / ``TSX_KEY`` in the
environment still win, so CI and other machines work unchanged.

``python -m ilqs.broker.credentials connect`` is what the app's "Connect
TopstepX" button runs in a Terminal window: it asks for the user name, reads the
key with echo off, stores it in the Keychain, and checks it by logging in.
"""

from __future__ import annotations

import argparse
import getpass
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ilqs.core.settings import Settings, get_settings

SERVICE = "ilqs-projectx"


@dataclass(frozen=True)
class Credentials:
    user: str
    key: str
    account: str | None
    source: str  # "env" | "keychain"


def _profile_path(settings: Settings) -> Path:
    return settings.cache_dir / "projectx.json"


def _profile(settings: Settings) -> dict[str, str]:
    p = _profile_path(settings)
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return {}
    return {k: str(v) for k, v in data.items() if isinstance(v, str)}


def _security() -> str | None:
    return shutil.which("security")


def keychain_get(user: str, service: str = SERVICE) -> str | None:
    """The stored key for ``user``, or None (also None when there is no Keychain)."""
    tool = _security()
    if not tool:
        return None
    out = subprocess.run(
        [tool, "find-generic-password", "-s", service, "-a", user, "-w"],
        capture_output=True,
        text=True,
        check=False,
    )
    key = out.stdout.strip()
    return key or None


def keychain_set(user: str, key: str, service: str = SERVICE) -> None:
    tool = _security()
    if not tool:
        raise RuntimeError("macOS Keychain (security) is not available on this machine")
    subprocess.run(
        [tool, "add-generic-password", "-U", "-s", service, "-a", user, "-w", key],
        capture_output=True,
        check=True,
    )


def keychain_delete(user: str, service: str = SERVICE) -> None:
    tool = _security()
    if tool:
        subprocess.run(
            [tool, "delete-generic-password", "-s", service, "-a", user],
            capture_output=True,
            check=False,
        )


def load(settings: Settings | None = None) -> Credentials | None:
    """Environment first, then the saved user name plus its Keychain key."""
    s = settings or get_settings()
    if s.tsx_user and s.tsx_key:
        return Credentials(s.tsx_user, s.tsx_key, s.tsx_account, "env")
    prof = _profile(s)
    user = prof.get("user")
    if not user:
        return None
    key = keychain_get(user, s.tsx_keychain_service or SERVICE)
    if not key:
        return None
    return Credentials(user, key, s.tsx_account or prof.get("account"), "keychain")


def status(settings: Settings | None = None) -> dict[str, object]:
    """What the app shows: connected or not, from where. Never the key."""
    s = settings or get_settings()
    c = load(s)
    return {
        "configured": c is not None,
        "user": c.user if c else _profile(s).get("user"),
        "account": c.account if c else None,
        "source": c.source if c else None,
        "execution_enabled": s.allow_execution,
    }


def save_profile(settings: Settings, user: str, account: str | None) -> None:
    p = _profile_path(settings)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"user": user, **({"account": account} if account else {})}
    p.write_text(json.dumps(data, indent=2) + "\n")


def disconnect(settings: Settings | None = None) -> None:
    s = settings or get_settings()
    user = _profile(s).get("user")
    if user:
        keychain_delete(user, s.tsx_keychain_service or SERVICE)
    _profile_path(s).unlink(missing_ok=True)


def _check(user: str, key: str) -> str:
    """Log in once and list active accounts. Read-only; no orders."""
    import asyncio

    from ilqs.broker.projectx import ProjectXClient

    async def run() -> str:
        client = ProjectXClient(user, key, allow_execution=False)
        try:
            await client.login()
            rows = await client.accounts()
        finally:
            await client.aclose()
        names = [str(r.get("name") or r.get("id")) for r in rows]
        return "accounts: " + (", ".join(names) if names else "none active")

    return asyncio.run(run())


def accounts(settings: Settings | None = None) -> list[dict[str, object]]:
    """The saved login's active accounts (read-only): id, name, balance, can_trade, simulated."""
    import asyncio

    from ilqs.broker.projectx import ProjectXClient

    s = settings or get_settings()
    cr = load(s)
    if cr is None:
        return []

    async def run() -> list[dict[str, object]]:
        client = ProjectXClient(cr.user, cr.key, allow_execution=False)
        try:
            await client.login()
            rows = await client.accounts()
        finally:
            await client.aclose()
        return [
            {
                "id": str(r.get("id")),
                "name": str(r.get("name") or r.get("id")),
                "balance": float(r.get("balance") or 0.0),
                "can_trade": bool(r.get("canTrade", True)),
                "simulated": bool(r.get("simulated", False)),
            }
            for r in rows
        ]

    return asyncio.run(run())


def choose_account(settings: Settings, account: str) -> None:
    """Save which account the desk trades (takes effect after a backend restart)."""
    user = _profile(settings).get("user") or settings.tsx_user
    if not user:
        raise ValueError("connect TopstepX first")
    save_profile(settings, user, account)


def connect(settings: Settings | None = None) -> int:
    """Interactive: ask for the user and key (hidden), store them, check the login."""
    s = settings or get_settings()
    print("Connect TopstepX (ProjectX Gateway API)")
    print("The key is stored in your macOS Keychain, never in a file. Orders stay off")
    print("until you set TSX_ALLOW_EXECUTION=1 yourself.\n")
    user = input("TopstepX login (the email on your Topstep profile; or the user name): ").strip()
    if not user:
        print("No user name; nothing saved.")
        return 1
    key = getpass.getpass("API key (hidden): ").strip()
    if not key:
        print("No key; nothing saved.")
        return 1
    account = input("Account name or id to use (Enter for the first practice account): ").strip()
    try:
        keychain_set(user, key, s.tsx_keychain_service or SERVICE)
    except (RuntimeError, subprocess.CalledProcessError) as e:
        print(f"Could not store the key: {e}")
        return 1
    save_profile(s, user, account or None)
    print("\nSaved. Checking the login...")
    try:
        print(f"OK: {_check(user, key)}")
    except Exception as e:  # report and keep the saved credentials; the app shows status
        print(f"Login check failed: {type(e).__name__}: {str(e)[:200]}")
        print("The credentials are saved; fix them by running Connect again.")
        return 2
    print("\nRestart the backend from the app (or it restarts itself) to use the live feed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ilqs.broker.credentials")
    ap.add_argument("command", choices=["connect", "status", "disconnect"])
    a = ap.parse_args(argv)
    if a.command == "connect":
        return connect()
    if a.command == "disconnect":
        disconnect()
        print("Disconnected.")
        return 0
    print(json.dumps(status(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
