"""Phase 19a: the colour tokens in static/css/site.css are the values in
docs/redesign/cc.css (the source of truth), light and dark, and the theme rules
and contrast fixes the redesign asks for."""

import re
from pathlib import Path

import pytest
from django.conf import settings

ROOT = Path(settings.BASE_DIR)
SITE = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
MAP = (ROOT / "static" / "css" / "map.css").read_text("utf-8")
SHEET = (ROOT / "docs" / "redesign" / "cc.css").read_text("utf-8")

LIGHT_HEADER = ':root,\n:root[data-theme="light"]'
DARK_ATTRIBUTE_HEADER = ':root[data-theme="dark"]'
DARK_MEDIA_HEADER = ":root:not([data-theme])"


def block(css, header, start=0):
    """The text inside the braces of the first ``header {`` after ``start``."""
    open_at = css.index("{", css.index(header, start))
    depth, i = 1, open_at + 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[open_at + 1 : i - 1]


def tokens(text):
    return {n: normalise(v) for n, v in re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", text)}


def normalise(value):
    """Compare colours, not formatting: case, spaces and a leading zero."""
    value = re.sub(r"\s+", "", value.lower())
    return re.sub(r"(?<![\d.])0\.", ".", value)


SHEET_LIGHT = tokens(block(SHEET, ':root, [data-theme="light"]'))
SHEET_DARK = tokens(block(SHEET, '[data-theme="dark"]'))
SITE_LIGHT = tokens(block(SITE, LIGHT_HEADER))
SITE_DARK_ATTR = tokens(block(SITE, DARK_ATTRIBUTE_HEADER))
SITE_DARK_MEDIA = tokens(block(SITE, DARK_MEDIA_HEADER, SITE.index("prefers-color-scheme: dark")))


def test_the_sheet_defines_the_tokens_we_expect_it_to():
    assert len(SHEET_LIGHT) >= 30
    assert set(SHEET_LIGHT) == set(SHEET_DARK)


@pytest.mark.parametrize("name", sorted(SHEET_LIGHT))
def test_every_light_token_matches_the_redesign_sheet(name):
    assert SITE_LIGHT[name] == SHEET_LIGHT[name], name


@pytest.mark.parametrize("name", sorted(SHEET_DARK))
def test_every_dark_token_matches_the_redesign_sheet(name):
    assert SITE_DARK_ATTR[name] == SHEET_DARK[name], name


def test_the_two_dark_blocks_are_identical_apart_from_colour_scheme():
    assert SITE_DARK_MEDIA == SITE_DARK_ATTR


def test_the_sites_own_tokens_survive_the_redesign():
    for name in ("--uncc-green", "--uncc-gold", "--text", "--cc-nav-height"):
        assert name in SITE_LIGHT
    for name in ("--tip-issue", "--tip-heads-up", "--tip-accessibility"):
        assert name in SITE_LIGHT  # fixed colours: not redefined in dark
        assert name not in SITE_DARK_ATTR


def test_the_plans_two_contrast_fixes_are_in():
    assert SITE_LIGHT["--ink-3"] == "#6b6c65"  # was #85867e, 3.7:1 on white
    assert SITE_LIGHT["--rest"] == "#2a7048"  # was #2f7d4f


def test_the_theme_selectors_follow_the_rules():
    # light by default and for data-theme="light"; dark for data-theme="dark";
    # dark from the device only when <html> has no data-theme at all.
    assert LIGHT_HEADER in SITE and DARK_ATTRIBUTE_HEADER in SITE
    assert re.search(
        r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-theme\]\)\s*\{", SITE
    )
    for css in (SITE, MAP):
        assert 'not([data-theme="light"])' not in css
    assert "color-scheme: light" in block(SITE, LIGHT_HEADER)
    assert "color-scheme: dark" in block(SITE, DARK_ATTRIBUTE_HEADER)


def luminance(hex_colour):
    h = hex_colour.lstrip("#")
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# (text token, background token): every pairing the redesign draws small text in.
AA_PAIRS = [
    ("--ink", "--bg"),
    ("--ink", "--surface"),
    ("--ink-2", "--bg"),
    ("--ink-2", "--surface"),
    ("--ink-2", "--surface-2"),
    ("--ink-3", "--bg"),
    ("--ink-3", "--surface"),
    ("--ink-3", "--surface-2"),
    ("--ink-3", "--cell-out"),
    ("--accent", "--surface"),
    ("--accent", "--accent-bg"),
    ("--accent-ink", "--accent"),
    ("--rest", "--rest-bg"),
    ("--food-ink", "--food-bg"),
    ("--quiet", "--quiet-bg"),
    ("--warn", "--warn-bg"),
    ("--on-warn", "--warn"),
]


@pytest.mark.parametrize("theme,palette", [("light", SITE_LIGHT), ("dark", SITE_DARK_ATTR)])
@pytest.mark.parametrize("text,background", AA_PAIRS)
def test_text_meets_aa_contrast_on_its_background(theme, palette, text, background):
    assert contrast(palette[text], palette[background]) >= 4.5, (theme, text, background)


def test_map_css_no_longer_redefines_the_shared_tokens():
    shared = set(SITE_LIGHT) - {"--charge", "--event", "--side-width"}
    redefined = {name for name in re.findall(r"(--[a-z0-9-]+):", MAP) if name in shared}
    assert redefined == set()


def test_map_only_tokens_have_light_and_dark_values():
    assert "--charge" in block(MAP, ".map-page ")
    assert "--event" in block(MAP, ':root[data-theme="dark"] .map-page')


# --- hard-coded colours -----------------------------------------------------------


def rule(css, selector):
    """The declarations of the first rule whose selector is exactly ``selector``."""
    return block(css, "\n" + selector + " {")


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def hex_colours_outside_tokens(css):
    found = []
    for line in strip_comments(css).splitlines():
        if not line.strip().startswith("--"):
            found += re.findall(r"#[0-9a-fA-F]{3,8}\b", line)
    return found


def test_the_only_hard_coded_colour_left_is_white_on_the_fixed_tip_fills():
    # Tip badges and pins sit on the --tip-* fills, which are the same in both
    # themes, so their white text is right in both. Everything else is a token.
    assert hex_colours_outside_tokens(SITE) == ["#fff"]
    assert hex_colours_outside_tokens(MAP) == ["#fff"]
    assert "color: #fff;" in rule(SITE, ".cc-tip-badge")
    assert "color: #fff;" in rule(MAP, ".cc-tip-pin")


@pytest.mark.parametrize(
    "css,selector,expected",
    [
        (SITE, ".cc-bell-badge", "color: var(--on-warn);"),
        (MAP, ".cc-badge", "color: var(--on-warn);"),
        (MAP, ".cc-pin", "color: var(--accent-ink);"),
        (MAP, ".cc-pin--parking", "color: var(--accent-ink);"),
        (MAP, ".cc-pin--event", "color: var(--accent-ink);"),
    ],
)
def test_text_on_fills_that_lighten_in_dark_mode_uses_the_token(css, selector, expected):
    assert expected in rule(css, selector)


# --- Leaflet chrome ---------------------------------------------------------------


@pytest.mark.parametrize(
    "selector,declarations",
    [
        (".map-page .leaflet-bar a", ["background-color: var(--surface);", "color: var(--ink);"]),
        (
            ".map-page .leaflet-bar a.leaflet-disabled",
            ["background-color: var(--surface-2);", "color: var(--ink-3);"],
        ),
        (
            ".map-page .leaflet-control-attribution",
            ["background: var(--surface);", "color: var(--ink-2);"],
        ),
        (".map-page .leaflet-control-attribution a", ["color: var(--accent);"]),
        (
            ".map-page .leaflet-container a.leaflet-popup-close-button",
            ["color: var(--ink-3);"],
        ),
        (
            ".map-page .leaflet-popup-content-wrapper,\n.map-page .leaflet-popup-tip",
            ["background: var(--surface);", "color: var(--ink);"],
        ),
    ],
)
def test_leaflet_controls_attribution_and_popups_are_drawn_from_tokens(selector, declarations):
    body = rule(MAP, selector)
    for declaration in declarations:
        assert declaration in body, (selector, declaration)


def test_the_tile_provider_is_unchanged_and_tiles_are_darkened_for_dark_mode():
    # Leaflet and the OSM tile URL are loaded by the map template, not touched here.
    template = (ROOT / "resources" / "templates" / "resources" / "map.html").read_text("utf-8")
    assert "unpkg.com/leaflet@1.9.4" in template
    assert "invert(1)" in MAP and ".leaflet-tile-pane" in MAP


def test_the_selector_stays_hidden_without_javascript():
    # .cc-seg sets display, which beats the browser's [hidden] rule unless this
    # rule restores it. Found in a real browser with JavaScript off.
    assert "display: none;" in rule(SITE, ".cc-seg[hidden]")
