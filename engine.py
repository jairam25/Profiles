"""The download engine: one profile, every section, honest errors.

Sections: profile picture, metadata, posts, reels, stories, highlights,
tagged. Already-downloaded items are skipped (instaloader's fast_update),
so interrupted runs resume cleanly.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import instaloader
from instaloader import (
    Instaloader,
    LoginRequiredException,
    PrivateProfileNotFollowedException,
    Profile,
    ProfileNotExistsException,
)

from . import session as session_mod

ALL_SECTIONS = ("profile_pic", "metadata", "posts", "reels", "stories",
                "highlights", "tagged")


@dataclass
class SectionResult:
    name: str
    files: int = 0
    size: int = 0  # bytes

    @property
    def human_size(self) -> str:
        return _human(self.size)


@dataclass
class DownloadReport:
    username: str
    userid: int | None = None
    full_name: str = ""
    biography: str = ""
    followers: int | None = None
    follows: int | None = None
    mediacount: int | None = None
    is_private: bool | None = None
    out_dir: str = ""
    sections: list[SectionResult] = field(default_factory=list)
    profile_not_found: bool = False
    login_required: bool = False
    private_not_followed: bool = False
    rate_limited: bool = False
    error: str = ""

    @property
    def total_files(self) -> int:
        return sum(s.files for s in self.sections)

    @property
    def total_size(self) -> int:
        return sum(s.size for s in self.sections)


def _human(n: int) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} PB"


def _count_dir(path: Path) -> tuple[int, int]:
    """Return (file_count, total_bytes) of everything under path."""
    if not path.exists():
        return 0, 0
    files = 0
    size = 0
    for p in path.rglob("*"):
        if p.is_file():
            files += 1
            size += p.stat().st_size
    return files, size


class Engine:
    """Wraps an Instaloader instance; records per-section results."""

    def __init__(self, out_root: Path | str = "downloads",
                 progress: Callable[[str], None] | None = None):
        self.out_root = Path(out_root)
        # quiet=True: instaloader's own logging goes through our callback;
        # we re-emit it to keep the CLI and web UI experiences identical.
        self.loader = Instaloader(quiet=True, dirname_pattern=str(self.out_root))
        self.progress = progress or (lambda msg: None)
        # route instaloader's per-item messages into our callback
        self.loader.context.log = self.progress  # type: ignore[assignment]

    # ------------------------------------------------------------ helpers
    def _target_dir(self, username: str) -> Path:
        d = self.out_root / username
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _section(self, name: str, username: str, fn: Callable[[], None]) -> SectionResult:
        """Run one section's download inside ``username``'s folder, count files."""
        before = _count_dir(self._target_dir(username))
        try:
            fn()
        except instaloader.InstaloaderException as err:
            self.progress(f"[skip] {name}: {err}")
        new_files, new_size = _count_dir(self._target_dir(username))
        # attribute only genuinely new files to this section
        added_files = new_files - before[0]
        added_size = new_size - before[1]
        return SectionResult(name, max(added_files, 0), max(added_size, 0))

    # -------------------------------------------------------------- login
    def login(self, username: str) -> None:
        """Interactive terminal login (password hidden, 2FA if asked)."""
        self.progress(f"Logging in as {username} — password is hidden while typing.")
        self.loader.interactive_login(username)
        session_mod.save_session(self.loader, username)

    def use_stored_session(self) -> str | None:
        return session_mod.load_session(self.loader)

    # --------------------------------------------------------- downloads
    def download_profile(self, username: str,
                          sections: tuple[str, ...] = ALL_SECTIONS,
                          fast_update: bool = True) -> DownloadReport:
        """Download the given sections of ``username`` into ``out_root/username``."""
        report = DownloadReport(username=username)
        try:
            profile = Profile.from_username(self.loader.context, username)
        except ProfileNotExistsException:
            report.profile_not_found = True
            report.error = (f"Profile {username!r} does not exist — "
                            "check the username/link.")
            return report
        except LoginRequiredException:
            report.login_required = True
            report.error = ("Instagram now requires a login for most profile "
                            "scraping — run `iggrab login <username>` first.")
            return report
        except PrivateProfileNotFollowedException:
            report.private_not_followed = True
            report.error = (f"{username} is private and your session doesn't "
                            "follow them — log in with a following account.")
            return report

        report.userid = profile.userid
        report.full_name = profile.full_name or ""
        report.biography = profile.biography or ""
        report.followers = profile.followers
        report.follows = profile.followees
        report.mediacount = profile.mediacount
        report.is_private = profile.is_private
        report.out_dir = str(self._target_dir(username))

        if "profile_pic" in sections:
            self.progress("profile picture…")
            self._section("profile_pic", username,
                          lambda: self.loader.download_profilepic(profile))

        if "metadata" in sections:
            self.progress("profile metadata…")
            self._section("metadata", username,
                          lambda: self._save_metadata(username, profile))

        if "posts" in sections:
            self.progress("posts…")
            self._section("posts", username,
                          lambda: self.loader.posts_download_loop(
                              profile.get_posts(),
                              target=profile.username,
                              fast_update=fast_update))

        if "reels" in sections:
            self.progress("reels…")
            self._section("reels", username,
                          lambda: self.loader.download_reels(
                              profile, fast_update=fast_update,
                              filename_target="reels"))

        if "tagged" in sections:
            self.progress("tagged posts…")
            self._section("tagged", username,
                          lambda: self.loader.download_tagged(
                              profile, target="tagged", fast_update=fast_update))

        if "stories" in sections:
            self.progress("stories…")
            self._section("stories", username,
                          lambda: self.loader.download_stories(
                              userids=[profile], fast_update=fast_update,
                              filename_target="stories"))

        if "highlights" in sections:
            self.progress("highlights…")
            self._section("highlights", username,
                          lambda: self.loader.download_highlights(
                              profile, fast_update=fast_update,
                              filename_target="highlights"))

        return report

    # ------------------------------------------------------------ misc
    def _save_metadata(self, username: str, profile: Profile) -> None:
        """Write ``<username>.json`` with the profile's key fields."""
        meta = {
            "username": profile.username,
            "user_id": profile.userid,
            "full_name": profile.full_name,
            "biography": profile.biography,
            "followers": profile.followers,
            "followees": profile.followees,
            "mediacount": profile.mediacount,
            "is_private": profile.is_private,
            "is_verified": profile.is_verified,
            "external_url": profile.external_url,
            "retrieved_at_unix": int(time.time()),
        }
        target = self._target_dir(username) / f"{username}.json"
        target.write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                           encoding="utf-8")
