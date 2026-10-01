"""
Draw the Campus Compass home-screen icons (Phase 3 task 9, Group B).

The icons are generated rather than drawn by hand so they need no
third-party art and can be redrawn exactly: the output is the same bytes on
every run. The PNGs are committed under static/icons/; run this again only
to change the design.

Design: a full-bleed UNCC green square (no transparency, no rounded corners,
since iOS and Android round the corners themselves and iOS fills
transparency with black), a white compass ring, and a needle with a gold
north half and a white south half. The glyph fits a circle of 35% of the
width for the regular icons and 30% for the maskable one, which Android may
crop to a circle of 40%.

Usage:
    python manage.py make_pwa_icons
    python manage.py make_pwa_icons --output /tmp/icons
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

GREEN = (0x00, 0x50, 0x35)  # #005035
GOLD = (0xA4, 0x96, 0x65)  # #a49665
WHITE = (0xFF, 0xFF, 0xFF)

# Drawn this many times larger, then downsampled, for smooth edges.
SUPERSAMPLE = 4

# (file name, size in pixels, glyph radius as a fraction of the width)
ICONS = (
    ("icon-192.png", 192, 0.35),
    ("icon-512.png", 512, 0.35),
    ("icon-maskable-512.png", 512, 0.30),
    ("apple-touch-icon.png", 180, 0.35),
    ("favicon-32.png", 32, 0.35),
)


def draw_icon(size, glyph_fraction):
    """Return the icon as an RGB ``Image`` of ``size`` x ``size`` pixels.

    ``glyph_fraction`` is the radius of the circle the compass fits in, as a
    fraction of the width. Same arguments, same pixels: nothing here is
    random or time-dependent.
    """
    big = size * SUPERSAMPLE
    image = Image.new("RGB", (big, big), GREEN)
    draw = ImageDraw.Draw(image)
    centre = big / 2
    radius = big * glyph_fraction

    ring_radius = radius * 0.92
    ring_width = max(1, round(radius * 0.12))
    draw.ellipse(
        (
            centre - ring_radius,
            centre - ring_radius,
            centre + ring_radius,
            centre + ring_radius,
        ),
        outline=WHITE,
        width=ring_width,
    )

    tip = radius * 0.78
    half_width = radius * 0.22
    draw.polygon(
        [(centre, centre - tip), (centre - half_width, centre), (centre + half_width, centre)],
        fill=GOLD,
    )
    draw.polygon(
        [(centre, centre + tip), (centre - half_width, centre), (centre + half_width, centre)],
        fill=WHITE,
    )

    hub = radius * 0.08
    draw.ellipse((centre - hub, centre - hub, centre + hub, centre + hub), fill=GREEN)

    return image.resize((size, size), Image.LANCZOS)


class Command(BaseCommand):
    help = "Draw the PWA and favicon PNGs into static/icons/ (or --output)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default=str(Path(settings.BASE_DIR) / "static" / "icons"),
            help="Directory to write the PNGs to (default: static/icons/)",
        )

    def handle(self, *args, **options):
        output = Path(options["output"])
        output.mkdir(parents=True, exist_ok=True)
        for name, size, glyph_fraction in ICONS:
            draw_icon(size, glyph_fraction).save(output / name, format="PNG", optimize=False)
            self.stdout.write(f"Wrote {output / name} ({size}x{size})")
