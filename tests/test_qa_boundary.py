"""Boundary tests added by adversarial QA. Each test names the engine defect or surviving edit it pins.

Run: python3 tests/test_qa_boundary.py
Set SLO_ENGINE to a file path to test a different engine copy (the mutation check does this).
"""
import contextlib
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import evaluate  # noqa: E402
import slo_burn  # noqa: E402
import verify  # noqa: E402

if os.environ.get("SLO_ENGINE"):
    slo_burn = evaluate.load_module(os.environ["SLO_ENGINE"], "slo_burn_under_test")

# (name, long, short, burn constant, bad per 10000 events at 7x the constant, first clean minute
# at which the short window drops below the constant after a 7x stretch)
TABLE = (("fast", 60, 5, 14.4, 1008, 5),
         ("medium", 360, 30, 6.0, 420, 26),
         ("slow", 4320, 360, 1.0, 70, 309))


class TestExactThreshold(unittest.TestCase):
    """SPEC: a rule fires when burn is at or above the constant. Exact equality must fire."""

    def test_window_burn_one_in_a_thousand_is_exactly_one(self):
        self.assertEqual(slo_burn.window_burn(1, 1000), 1.0)

    def test_window_burn_144_in_10000_is_exactly_14_4(self):
        self.assertEqual(slo_burn.window_burn(144, 10000), 14.4)

    def test_every_rule_fires_at_exactly_its_constant(self):
        for name, long, short, burn, _, _ in TABLE:
            bad = int(round(burn * 0.001 * 10000))
            flags = slo_burn.evaluate([(10000, bad)] * long)[name]
            self.assertTrue(flags[-1], name)

    def test_one_bad_event_below_the_constant_does_not_fire(self):
        for name, long, short, burn, _, _ in TABLE:
            bad = int(round(burn * 0.001 * 10000)) - 1
            flags = slo_burn.evaluate([(10000, bad)] * long)[name]
            self.assertFalse(any(flags), name)


class TestWindowGeometry(unittest.TestCase):
    def test_trailing_window_is_exactly_window_minutes_long(self):
        w = 5
        series = [(1000, 1)] + [(1000, 0)] * 10
        b = slo_burn.burn_series(series, w)
        self.assertGreater(b[w - 1], 0.0)   # minute 0 is still inside the window at index w-1
        self.assertEqual(b[w], 0.0)         # and is outside it at index w

    def test_each_rule_first_fires_at_its_long_window_edge(self):
        for name, long, short, burn, bad7, _ in TABLE:
            flags = slo_burn.evaluate([(10000, bad7)] * long)[name]
            self.assertFalse(any(flags[:long - 1]), name)
            self.assertTrue(flags[long - 1], name)

    def test_each_rule_clears_when_its_short_window_drops_below(self):
        for name, long, short, burn, bad7, clear_k in TABLE:
            series = [(10000, bad7)] * long + [(10000, 0)] * (short + 5)
            flags = slo_burn.evaluate(series)[name]
            first_clear = next(i for i in range(long - 1, len(series)) if not flags[i])
            self.assertEqual(first_clear - (long - 1), clear_k, name)

    def test_window_longer_than_data_never_fires(self):
        for name in ("fast", "medium", "slow"):
            self.assertFalse(any(slo_burn.evaluate([(100, 100)] * 59)[name]))


class TestEngineGuards(unittest.TestCase):
    def test_burn_series_rejects_window_below_one(self):
        for w in (0, -1, True, 2.0):
            with self.assertRaises(ValueError, msg=repr(w)):
                slo_burn.burn_series([(100, 1)] * 3, w)

    def test_burn_series_window_longer_than_data_uses_all_of_it(self):
        self.assertEqual(len(slo_burn.burn_series([(100, 1)] * 3, 100)), 3)

    def test_action_of_each_rule_is_the_documented_one(self):
        self.assertEqual({r.name: r.action for r in slo_burn.RULES},
                         {"fast": "page", "medium": "page", "slow": "ticket"})


class TestRuleAndWindowChecks(unittest.TestCase):
    def test_rule_burn_must_be_a_real_finite_number(self):
        for burn in (True, float("inf"), float("nan"), "6", None):
            rule = slo_burn.Rule("x", 60, 5, burn, "page")
            with self.assertRaises(ValueError, msg=repr(burn)):
                slo_burn.evaluate([(100, 100)] * 60, (rule,))

    def test_duplicate_rule_names_are_rejected(self):
        rules = (slo_burn.Rule("a", 60, 5, 14.4, "page"), slo_burn.Rule("a", 360, 30, 6.0, "page"))
        with self.assertRaises(ValueError):
            slo_burn.evaluate([(100, 100)] * 60, rules)

    def test_burn_series_rejects_window_zero_and_negative(self):
        for w in (0, -5):
            with self.assertRaises(ValueError, msg=repr(w)):
                slo_burn.burn_series([(100, 1)], w)


class TestSeriesShape(unittest.TestCase):
    def test_burn_series_rejects_non_series_input_with_value_error(self):
        for series in (None, 5, {(100, 1): 1}, {}, [5], [(100,)], [(100, 1, 1)], [None], ["ab"]):
            with self.assertRaises(ValueError, msg=repr(series)):
                slo_burn.burn_series(series, 5)

    def test_burn_series_accepts_a_generator_once(self):
        self.assertEqual(slo_burn.burn_series(((100, 1) for _ in range(3)), 5),
                         slo_burn.burn_series([(100, 1)] * 3, 5))


class TestCliArguments(unittest.TestCase):
    def test_evaluate_main_rejects_unknown_arguments(self):
        for argv in (["--bogus"], ["--table", "x"], [""], ["-h"]):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(evaluate.main(argv), 2, argv)

    def test_evaluate_main_table_and_bare_still_work(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(evaluate.main(["--table"]), 0)

    def test_verify_main_rejects_any_argument(self):
        for argv in (["--table"], ["x"], [""]):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(verify.main(argv), 2, argv)


if __name__ == "__main__":
    unittest.main(verbosity=2)
