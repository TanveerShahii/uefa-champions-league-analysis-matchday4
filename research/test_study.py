"""Run with python -m unittest discover -s research -v."""
import unittest
import numpy as np
import pandas as pd
from run_study import context, add_lagged, load_inputs, probabilities, walk_forward, HERE


class ProbabilityTests(unittest.TestCase):
    def test_equal_strength(self):
        p = probabilities(1.5, 1.5)
        np.testing.assert_allclose(p.sum(), 1)
        np.testing.assert_allclose(p[0], p[2])

    def test_home_away_orientation(self):
        p = probabilities(3, 0.5)
        self.assertGreater(p[0], 0.75)
        np.testing.assert_allclose(p, probabilities(0.5, 3)[::-1])


class DataContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matches, cls.sides, cls.edges, cls.league = load_inputs(HERE / "data")
        cls.features = add_lagged(cls.league, cls.matches, cls.sides)

    def test_current_and_future_shots_are_not_features(self):
        sides = self.sides.copy()
        future = self.league.loc[self.league.day.ge(6), "id"]
        sides.loc[sides.match_id.isin(future) & sides.side.eq("home"), "shotsOnTarget"] += 20
        changed = add_lagged(self.league, self.matches, sides)
        np.testing.assert_allclose(self.features.loc[self.features.day.le(6), "shot_gap"],
                                   changed.loc[changed.day.le(6), "shot_gap"])
        self.assertTrue((self.features.shot_gap != changed.shot_gap).any())

    def test_future_scores_cannot_change_earlier_predictions(self):
        orig = walk_forward(self.features)
        changed = self.features.copy()
        changed.loc[changed.day.ge(6), "hg"] += 6
        other = walk_forward(changed)
        cols = ["match_id", "model", "p_home", "p_draw", "p_away"]
        pd.testing.assert_frame_equal(orig.loc[orig["round"].le(6), cols],
                                      other.loc[other["round"].le(6), cols])

    def test_paired_tests_count_each_decisive_match_once(self):
        d = context(self.league, self.sides, self.edges)
        t = d["paired_tests"]
        self.assertEqual(t["both_led"]+t["neither_led"]+t["shots_on_target_only"]+t["possession_only"], 119)
        self.assertAlmostEqual(t["lead_rate_difference"], (87-72)/119)
        self.assertAlmostEqual(t["matchday_sign_flip_two_sided_p"], 8/256)
        self.assertEqual(d["receiver_concentration"]["matches"], 143)

    def test_same_matches_and_valid_probabilities_for_every_model(self):
        ledger = walk_forward(self.features)
        self.assertTrue(ledger.groupby("match_id").size().eq(3).all())
        self.assertEqual(ledger.match_id.nunique(), 90)
        np.testing.assert_allclose(ledger[["p_home","p_draw","p_away"]].sum(axis=1), 1)


if __name__ == "__main__":
    unittest.main()
