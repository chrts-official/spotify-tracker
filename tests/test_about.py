import unittest

from tracker.parse import followers, top_cities

ABOUT_DIALOG = """About
161,086 monthly listeners
143,460
Followers
161,086
Monthly Listeners
Kathmandu, NP
56,723 listeners
Siliguri, IN
14,266 listeners
Kolkata, IN
8,709 listeners
Gangtok, IN
7,126 listeners
Pokhara, NP
6,307 listeners
Facebook
Instagram
"""


class AboutTest(unittest.TestCase):
    def test_top_cities(self):
        self.assertEqual(top_cities(ABOUT_DIALOG), [
            ("Kathmandu", "NP", 56723), ("Siliguri", "IN", 14266), ("Kolkata", "IN", 8709),
            ("Gangtok", "IN", 7126), ("Pokhara", "NP", 6307)])

    def test_followers(self):
        self.assertEqual(followers(ABOUT_DIALOG), 143460)

    def test_no_dialog(self):
        page = "Jamesy\n161,086 monthly listeners\nPopular\n"
        self.assertEqual(top_cities(page), [])
        self.assertIsNone(followers(page))


if __name__ == "__main__":
    unittest.main()
