import unittest

from tracker.plan import build_plan
from tracker.snapshot import load_artists


class PlanTest(unittest.TestCase):
    def test_full_catalogue_plan_is_balanced_and_complete(self):
        plan = build_plan(12, all_songs=True)
        est = list(plan["estimated_s"].values())
        self.assertLess(max(est) - min(est), 60)          # within a minute
        self.assertEqual(set(plan["discover"]), set(load_artists()))
        self.assertTrue(all(0 <= s < 12 for s in plan["discover"].values()))
        self.assertTrue(all(0 <= r[0] < 12 for r in plan["reads"].values()))
        self.assertGreater(len(plan["reads"]), 8000)

    def test_big_catalogue_is_split_across_jobs(self):
        plan = build_plan(12, all_songs=True)
        rajesh = {r[0] for r in plan["reads"].values() if r[1] == "1eU31MQ87dnzygk0YkP37v"}
        self.assertGreater(len(rajesh), 1)

    def test_daily_plan_covers_tracked_songs(self):
        plan = build_plan(3)
        self.assertGreater(len(plan["reads"]), 2500)


if __name__ == "__main__":
    unittest.main()
