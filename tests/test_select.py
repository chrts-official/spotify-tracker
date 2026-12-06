import unittest

from tracker.snapshot import load_artists, load_chart_songs, select_tracks


def disco(n):
    return [(f"t{i:02d}", f"Song {i}") for i in range(n)]   # newest first


class TestSelect(unittest.TestCase):
    def test_small_catalogue_tracks_everything(self):
        self.assertEqual(len(select_tracks("auto", [], disco(40))), 40)

    def test_full_mode_ignores_limit(self):
        self.assertEqual(len(select_tracks("full", [], disco(80))), 80)

    def test_big_catalogue_top10_plus_latest10(self):
        popular = [("t50", "Hit"), ("t03", "Recent hit")] + [(f"p{i}", "x") for i in range(10)]
        out = select_tracks("auto", popular, disco(80))
        ids = [t for t, _, _ in out]
        self.assertEqual(ids[:10], ["t50", "t03"] + [f"p{i}" for i in range(8)])
        self.assertEqual(len(out), 19)                      # t03 counted once
        self.assertEqual({r for _, _, r in out}, {"popular", "latest"})
        self.assertIn("t09", ids)

    def test_config_parses(self):
        artists = load_artists()
        self.assertEqual(artists["3Z3yPo3SbczpDs4FpY9ixA"], "auto")
        self.assertEqual(len(artists), 185)


class TestChartSongs(unittest.TestCase):
    def test_chart_songs_load(self):
        songs = load_chart_songs()
        self.assertEqual(len(songs), 65)
        bahun = songs["2FWfg0We4kZ6FNUlwQ8uwp"]
        self.assertEqual(bahun["chrts_artist"], "Binod Bhandari")
        self.assertTrue(bahun["review_note"].startswith("Review needed"))


if __name__ == "__main__":
    unittest.main()
