"""Reusable login session handling (~/.iggrab/session).

The session file holds the login cookies instaloader needs for private
profiles, stories and highlights. It is created with 0600 permissions
and must never be committed or shared (see .gitignore).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SESSION_DIR = Path.home() / ".iggrab"
SESSION_FILE = SESSION_DIR / "session"


def session_file() -> Path:
    return SESSION_FILE


def load_session(loader) -> str | None:
    """Load the stored session into ``loader``. Returns the username or None."""
    if not SESSION_FILE.exists():
        return None
    import instaloader
    # read the username from the adjacent .user file
    user_file = SESSION_FILE.with_suffix(".user")
    if user_file.exists():
        username = user_file.read_text(encoding="utf-8").strip()
    try:
        loader.load_session_from_file(username, str(SESSION_FILE))
    except instaloader.InstaloaderException as err:
        print(f"warning: could not load stored session: {err}", file=sys.stderr)
        return None
    return username


def save_session(loader, username: str) -> None:
    """Save ``loader``'s session as ``username`` with 0600 permissions."""
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    loader.save_session_to_file(str(SESSION_FILE))
    os.chmod(SESSION_FILE, 0o600)
    SESSION_FILE.with_suffix(".user").write_text(username, encoding="utf-8")


def interactive_login(loader, username: str) -> None:
    """Log in as ``username``, asking for password (and 2FA) on the terminal."""
    import instaloader
    try:
        loader.interactive_login(username)
    except instaloader.TwoFactorAuthRequiredException:
        raise
    save_session(loader, username)


def delete_session() -> bool:
    """Delete the session file (and its .user companion). Returns True if deleted."""
    removed = False
    for path in (SESSION_FILE, SESSION_FILE.with_suffix(".user")):
        if path.exists():
            path.unlink()
            removed = True
    return removed
