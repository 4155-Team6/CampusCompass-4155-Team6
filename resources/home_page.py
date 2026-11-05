"""The homepage ("/"): a static landing page for visitors and signed-in students alike.

No database access, so it adds no queries beyond the base template. The only dynamic piece is the
tutorial video: ``settings.TUTORIAL_VIDEO_ID`` is embedded (from youtube-nocookie.com) only when it
is a valid 11-character id; anything else, including an empty value, shows a placeholder, so a raw
setting is never put into the page.
"""

import re

from django.conf import settings
from django.shortcuts import render

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def valid_video_id(value) -> str:
    """``value`` when it is a YouTube video id (exactly 11 letters, digits, "-" or "_"), else ""."""
    return value if isinstance(value, str) and VIDEO_ID.fullmatch(value) else ""


def home(request):
    video_id = valid_video_id(getattr(settings, "TUTORIAL_VIDEO_ID", ""))
    return render(request, "landing.html", {"video_id": video_id})
