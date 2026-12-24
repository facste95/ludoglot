"""The keys of the online services on Steam Deck, in one file that only its user can read."""

import json
from pathlib import Path

from .providers import COMPATIBLE
from .storage import save_private

SERVICES = ("openai", "claude", "gemini", "google", COMPATIBLE)
MAX_LENGTH = 4096
Account = dict[str, str]


def _valid(service: object, account: object) -> bool:
    return (
        service in SERVICES
        and isinstance(account, dict)
        and account.keys() == {"token", "base"}
        and all(isinstance(v, str) and len(v) <= MAX_LENGTH for v in account.values())
        and (service == COMPATIBLE or not account["base"])
    )


def load_accounts(path: Path) -> dict[str, Account]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        return {}  # A damaged file holds no usable key.
    if not isinstance(data, dict):
        return {}
    return {service: account for service, account in data.items() if _valid(service, account)}


def save_account(path: Path, service: str, account: Account) -> None:
    """Change one service and keep the others. An empty account removes its key."""
    if not _valid(service, account):
        raise ValueError("Invalid account")
    accounts = load_accounts(path)
    accounts.pop(service, None)
    if any(account.values()):
        accounts[service] = account
    if accounts:
        save_private(path, json.dumps(accounts))
    else:
        path.unlink(missing_ok=True)
