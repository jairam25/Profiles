"""Parse any Instagram profile reference into a username.

Accepted inputs (all resolve to a plain username):
- full URLs:  https://www.instagram.com/username/  (query & fragment ignored)
- tab links:  https://www.instagram.com/username/reels/ or /channels/ etc.
- handles:    @username
- bare names: username

Rejected with :class:`NotAProfileLink`:
- post/reel/TV links (/p/, /reel/, /tv/) — tell the user to open the
  profile page instead (an "honest error", see README).
- non-Instagram URLs, empty input, invalid usernames.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

# what a valid Instagram username looks like
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")

_INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com",
                     "instagr.am", "www.instagr.am"}

# path segments that mean "this is a profile tab, not the profile itself"
_TAB_SEGMENTS = {"", "reels", "channels", "tagged", "saved", "collections"}

# path segments that mean "this is a single post, not a profile"
_POST_SEGMENTS = {"p", "reel", "reels", "tv", "stories"}


class NotAProfileLink(ValueError):
    """The input is not an Instagram profile link/username."""


def _clean(username: str) -> str:
    username = username.strip()
    if not _USERNAME_RE.match(username):
        raise NotAProfileLink(
            f"{username!r} does not look like an Instagram username "
            "(letters, digits, dots, underscores; max 30 chars)."
        )
    return username


def parse_profile_ref(ref: str) -> str:
    """Return the username for any accepted profile reference."""
    if not ref or not ref.strip():
        raise NotAProfileLink("empty input")

    ref = ref.strip()

    # bare handle:  @username
    if ref.startswith("@"):
        return _clean(ref[1:])

    # looks like a URL (has a scheme or contains instagram.com)
    if "://" in ref or ref.lower().replace("://", "").startswith(
            ("instagram.com", "www.instagram.com", "m.instagram.com")):
        parsed = urlparse(ref if "://" in ref else "//" + ref)
        host = (parsed.netloc or "").lower()
        if host not in _INSTAGRAM_HOSTS:
            raise NotAProfileLink(f"not an instagram.com link: {ref!r}")
        segments = [seg for seg in (parsed.path or "").split("/") if seg]
        if not segments:
            raise NotAProfileLink(
                f"no username in link: {ref!r} — open the profile page and copy its link"
            )
        first, rest = segments[0], segments[1:]
        if first in _POST_SEGMENTS and first != "stories":
            raise NotAProfileLink(
                f"that is a single post link ({first}/…), not a profile — "
                "open the profile page instead and paste its link"
            )
        if rest and rest[0] not in _TAB_SEGMENTS:
            raise NotAProfileLink(
                f"unrecognized Instagram path: /{'/'.join(segments)}/"
            )
        return _clean(first)

    # bare username
    return _clean(ref)
