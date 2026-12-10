"""Parsing helpers for text read from public open.spotify.com pages.

Kept separate from the browser code so they can be unit-tested offline.
"""
import re

# Track page header looks like:  "SELFMADE\nJamesy\n•\nSELFMADE\n•\n2025\n•\n3:21\n•\n27,102\nLyrics..."
# i.e. duration, bullet, play count. Recommended tracks further down list the
# count BEFORE the duration with no bullet, so the first "duration • number"
# match is always the track's own count.
HEADER_COUNT = re.compile(r"\b\d{1,2}:\d{2}\s*\n?\s*•\s*\n?\s*([\d][\d,.  ]*)")
MONTHLY = re.compile(r"([\d][\d,.  ]*)\s+monthly listeners", re.I)
TRACK_HREF = re.compile(r"/track/([A-Za-z0-9]{22})")


def to_int(text):
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else None


def track_playcount(page_text):
    """Play count from a track page's text, or None if not shown (< ~1,000 plays)."""
    m = HEADER_COUNT.search(page_text or "")
    return to_int(m.group(1)) if m else None


def monthly_listeners(page_text):
    m = MONTHLY.search(page_text or "")
    return to_int(m.group(1)) if m else None


# The artist's About dialog lists the top 5 cities as:
#   "Kathmandu, NP\n56,723 listeners\nSiliguri, IN\n14,266 listeners..."
# ("monthly listeners" lines above it don't match: the city line needs ", CC").
CITY = re.compile(r"^([^\n]+?), ([A-Z]{2})\n([\d][\d,.  ]*) listeners$", re.M)
FOLLOWERS = re.compile(r"([\d][\d,.  ]*)\nFollowers\b")


def top_cities(page_text):
    """[(city, country_code, listeners), ...] from the About dialog, at most 5."""
    out = []
    for m in CITY.finditer(page_text or ""):
        out.append((m.group(1).strip(), m.group(2), to_int(m.group(3))))
    return out[:5]


def followers(page_text):
    m = FOLLOWERS.search(page_text or "")
    return to_int(m.group(1)) if m else None
