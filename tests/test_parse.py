import unittest

from tracker.parse import monthly_listeners, to_int, track_playcount

TRACK_PAGE = """Song
SELFMADE
Jamesy
•
SELFMADE
•
2025
•
3:21
•
27,102
Lyrics
Sign in to see lyrics and listen to the full track
Recommended
Based on this song
Jalan
E
Waiba Buddha
21,936
3:02
"""

HIDDEN_PAGE = """Song
Tiny Track
Someone
•
Tiny Track
•
2026
•
2:10
Lyrics
Recommended
Big Song
Artist
2,817,000
3:00
"""

ARTIST_PAGE = "Jamesy\n155.7k monthly listeners\n155,702 monthly listeners\nFollow\nPopular"


class TestParse(unittest.TestCase):
    def test_track_count(self):
        self.assertEqual(track_playcount(TRACK_PAGE), 27102)

    def test_hidden_count_not_confused_with_recommended(self):
        self.assertIsNone(track_playcount(HIDDEN_PAGE))

    def test_monthly(self):
        self.assertEqual(monthly_listeners(ARTIST_PAGE), 155702)

    def test_to_int(self):
        self.assertEqual(to_int("1.647.828"), 1647828)
        self.assertEqual(to_int("1 647 828"), 1647828)
        self.assertIsNone(to_int(""))


if __name__ == "__main__":
    unittest.main()
