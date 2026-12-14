"""Offline unit tests — no network needed.

The URL parser is the security-critical surface: it must accept every
profile reference form and reject post links and foreign URLs with
useful messages.
"""

from __future__ import annotations

import pytest

from iggrab.urls import NotAProfileLink, parse_profile_ref


class TestAccepts:
    def test_full_url(self):
        assert parse_profile_ref("https://www.instagram.com/natgeo/") == "natgeo"

    def test_url_with_query(self):
        assert parse_profile_ref(
            "https://www.instagram.com/surreal_sheeba/?g=5") == "surreal_sheeba"

    def test_http_and_mobile(self):
        assert parse_profile_ref("http://instagram.com/natgeo/") == "natgeo"
        assert parse_profile_ref("https://m.instagram.com/natgeo/") == "natgeo"

    def test_tab_links(self):
        assert parse_profile_ref("https://www.instagram.com/natgeo/reels/") == "natgeo"
        assert parse_profile_ref("instagram.com/natgeo/tagged") == "natgeo"

    def test_schemeless(self):
        assert parse_profile_ref("www.instagram.com/natgeo/") == "natgeo"
        assert parse_profile_ref("instagram.com/natgeo") == "natgeo"

    def test_handle(self):
        assert parse_profile_ref("@natgeo") == "natgeo"

    def test_bare(self):
        assert parse_profile_ref("natgeo") == "natgeo"

    def test_username_chars(self):
        assert parse_profile_ref("user_name.123") == "user_name.123"


class TestRejects:
    def test_empty(self):
        with pytest.raises(NotAProfileLink):
            parse_profile_ref("")
        with pytest.raises(NotAProfileLink):
            parse_profile_ref("   ")

    def test_post_link(self):
        with pytest.raises(NotAProfileLink, match="profile"):
            parse_profile_ref("https://www.instagram.com/p/CxYz12345/")

    def test_reel_link(self):
        with pytest.raises(NotAProfileLink, match="profile"):
            parse_profile_ref("https://www.instagram.com/reel/CxYz123/")

    def test_tv_link(self):
        with pytest.raises(NotAProfileLink, match="profile"):
            parse_profile_ref("https://www.instagram.com/tv/abc123/")

    def test_foreign_url(self):
        with pytest.raises(NotAProfileLink, match="instagram"):
            parse_profile_ref("https://example.com/natgeo/")

    def test_bad_username(self):
        with pytest.raises(NotAProfileLink):
            parse_profile_ref("not a valid username!")
        with pytest.raises(NotAProfileLink):
            parse_profile_ref("x" * 31)

    def test_no_username(self):
        with pytest.raises(NotAProfileLink):
            parse_profile_ref("https://www.instagram.com/")


class TestEngineSection:
    def test_all_sections_defined(self):
        from iggrab.engine import ALL_SECTIONS
        assert ALL_SECTIONS == ("profile_pic", "metadata", "posts", "reels",
                                "stories", "highlights", "tagged")

    def test_human_size(self):
        from iggrab.engine import _human
        assert _human(0) == "0 B"
        assert _human(512) == "512 B"
        assert _human(2048) == "2.0 KB"
        assert _human(1024 * 1024 * 3) == "3.0 MB"

    def test_report_totals(self):
        from iggrab.engine import DownloadReport, SectionResult
        r = DownloadReport(username="x")
        r.sections = [SectionResult("a", 2, 100), SectionResult("b", 3, 50)]
        assert r.total_files == 5
        assert r.total_size == 150


class TestSectionFilter:
    def test_skip_parsing(self):
        from iggrab.engine import ALL_SECTIONS
        skip = {"stories", "tagged"}
        assert tuple(s for s in ALL_SECTIONS if s not in skip) == (
            "profile_pic", "metadata", "posts", "reels", "highlights")
