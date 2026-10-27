"""Layout density (task 16): board pages use the board's width (up to 90rem, 40px at each side)
instead of a narrow max-width. These read the real stylesheets, because the width is CSS only."""

import re
from pathlib import Path

import pytest

CSS = Path(__file__).resolve().parent.parent / "static" / "css"

# (stylesheet, selector) of every page that has a board: each must take its width from --page-max.
BOARD_PAGES = [
    ("account-pages.css", ".cc-page.cc-acct"),
    ("club-announcements.css", ".cc-page.cc-ann"),
    ("club-register.css", ".cc-page.cc-reg"),
    ("event-attendees.css", ".cc-page.cc-att"),
    ("my-events.css", ".cc-page.cc-me"),
    ("session-form.css", ".cc-page.cc-sform"),
    ("events-scope.css", ".cc-page.cc-events-page"),
    ("clubs-home.css", ".cc-page.cc-clubs"),
    ("site.css", ".cc-page.cc-events-page"),
    ("site.css", ".cc-page.cc-resource"),
    ("site.css", ".cc-page.cc-clubs"),
]


def rule_body(sheet: str, selector: str) -> str:
    """The declarations of the first rule in ``sheet`` whose selector is exactly ``selector``."""
    text = (CSS / sheet).read_text()
    match = re.search(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}", text)
    assert match, f"{sheet} has no rule for {selector}"
    return match.group(1)


@pytest.mark.parametrize("sheet,selector", BOARD_PAGES)
def test_board_pages_take_their_width_from_the_shared_token(sheet, selector):
    assert re.search(r"max-width:\s*var\(--page-max\)\s*;", rule_body(sheet, selector))


def test_the_token_is_the_boards_1440_with_40px_sides():
    site = (CSS / "site.css").read_text()
    assert re.search(r":root\s*\{[^}]*--page-max:\s*90rem;", site)
    assert re.search(r":root\s*\{[^}]*--page-pad:\s*2\.5rem;", site)


def test_content_pages_get_the_side_padding_and_a_16px_phone_gutter():
    site = (CSS / "site.css").read_text()
    assert re.search(r"(?m)^\.cc-content main \{\s*padding-inline: 1rem;", site)
    wide = re.search(
        r"@media \(min-width: 760px\) \{\s*\.cc-content main \{\s*padding-inline: var\(--page-pad\);",
        site,
    )
    assert wide


def test_edit_intro_keeps_the_boards_640px_form_and_beats_the_wide_page_rule():
    # ".cc-page.cc-acct" (0,2,0) sets the wide width, so the narrow form needs more than one class.
    assert "max-width: 40rem" in rule_body(
        "account-pages.css", ".cc-page.cc-acct.cc-page--narrow-form"
    )


@pytest.mark.parametrize("selector", [".cc-page--narrow", ".cc-page.cc-err"])
def test_single_column_pages_stay_narrow(selector):
    sheet = "site.css" if selector == ".cc-page--narrow" else "error-pages.css"
    assert re.search(r"max-width:\s*\d+(\.\d+)?rem", rule_body(sheet, selector))
