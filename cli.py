"""iggrab command line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import session as session_mod
from . import urls as urls_mod
from .engine import ALL_SECTIONS, Engine, _human

console = Console()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="iggrab",
        description="Paste an Instagram profile link, get the whole profile.",
        epilog="Sections: profile_pic metadata posts reels stories highlights tagged")
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp):
        sp.add_argument("--out", default="downloads",
                        help="output root (default: ./downloads)")
        sp.add_argument("--skip", default="",
                        help="comma-separated sections to skip")
        sp.add_argument("--posts-only", action="store_true",
                        help="only profile_pic + metadata + posts")

    # default: iggrab <link>  (also spelled "download")
    for name in ("download",):
        d = sub.add_parser(name, help="download a profile")
        d.add_argument("ref", help="profile URL, @handle or username")
        add_common(d)

    d = sub.add_parser("login", help="log in once (stores the session)")
    d.add_argument("username", help="your Instagram username")

    d = sub.add_parser("web", help="local browser UI (paste-and-click)")
    d.add_argument("--web-host", default="127.0.0.1", dest="host")
    d.add_argument("--web-port", type=int, default=8820)
    d.add_argument("--web-no-browser", action="store_true",
                   help="don't auto-open the browser")
    add_common(d)

    d = sub.add_parser("whoami", help="show the stored session's username")
    d = sub.add_parser("logout", help="delete the stored session")
    return p


def _sections_from_args(args) -> tuple[str, ...]:
    if getattr(args, "posts_only", False):
        return ("profile_pic", "metadata", "posts")
    skip = {s.strip() for s in (getattr(args, "skip", "") or "").split(",")
            if s.strip()}
    bad = skip - set(ALL_SECTIONS)
    if bad:
        console.print(f"[red]unknown sections in --skip: {', '.join(sorted(bad))}[/red]")
        raise SystemExit(2)
    return tuple(s for s in ALL_SECTIONS if s not in skip)


def _promote_download(argv: list[str]) -> list[str]:
    """`iggrab <link>` means `iggrab download <link>`.

    If the first positional argument is not a known subcommand, prepend
    "download" so the README's paste-and-go usage works.
    """
    subcommands = {"download", "login", "web", "whoami", "logout"}
    for tok in argv:
        if tok in ("-h", "--help"):
            break
        if not tok.startswith("-"):
            return argv if tok in subcommands else ["download", *argv]
    return argv


def run(argv: list[str] | None = None) -> int:
    argv = _promote_download(list(sys.argv[1:]) if argv is None else argv)
    args = build_parser().parse_args(argv)

    if args.command == "login":
        engine = Engine()
        try:
            engine.login(args.username)
        except Exception as err:  # bad password, 2FA aborted, network
            console.print(Panel(str(err), title="login failed", border_style="red"))
            return 1
        console.print(f"[green]Session saved to {session_mod.session_file()} "
                      f"(logged in as '{args.username}').[/green]")
        return 0

    if args.command == "whoami":
        engine = Engine()
        user = engine.use_stored_session()
        console.print(f"stored session: [bold]{user}[/bold]"
                      if user else "no stored session — run `iggrab login <username>`")
        return 0

    if args.command == "logout":
        removed = session_mod.delete_session()
        console.print("[green]session deleted[/green]" if removed
                      else "nothing to delete — no stored session")
        return 0

    if args.command == "web":
        from .webui import serve
        engine = Engine(out_root=Path(args.out))
        return serve(engine, host=args.host, port=args.web_port,
                     open_browser=not args.web_no_browser)

    # download
    try:
        username = urls_mod.parse_profile_ref(args.ref)
    except urls_mod.NotAProfileLink as err:
        console.print(Panel(str(err), title="not a profile link", border_style="red"))
        return 2

    engine = Engine(out_root=Path(args.out))
    user = engine.use_stored_session()
    if user:
        console.print(f"[dim]using stored session for '{user}'[/dim]")

    report = engine.download_profile(username, sections=_sections_from_args(args))

    if report.error:
        console.print(Panel(report.error, title="could not download",
                            border_style="red"))
        return 1

    table = Table(title=f"✔ {username} — downloaded")
    table.add_column("section")
    table.add_column("files", justify="right")
    table.add_column("size", justify="right")
    for s in report.sections:
        table.add_row(s.name, str(s.files), s.human_size)
    table.add_section()
    table.add_row("total", str(report.total_files), _human(report.total_size))
    console.print(table)
    console.print(f"saved to: [bold]{report.out_dir}[/bold]")
    return 0


if __name__ == "__main__":
    sys.exit(run())
