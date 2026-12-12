"""One or more tests per SPEC.md requirement. The requirement number is in the test name.

Run: python3 tests/test_spec.py
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import evaluate  # noqa: E402
import mutants  # noqa: E402
import scenarios  # noqa: E402
import slo_burn  # noqa: E402
from test_spec_trace import TestSpecTrace  # noqa: E402,F401  (so this file's run includes the trace check)

DATA = None
VERIFY = None


def setUpModule():
    global DATA
    DATA = scenarios.generate(scenarios.SEED)


def run_verify(env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "verify.py")], capture_output=True,
                       text=True, timeout=120, env=env, cwd=ROOT)
    return p.returncode, p.stdout


def verify_once():
    global VERIFY
    if VERIFY is None:
        VERIFY = run_verify()
    return VERIFY


def check(name):
    results = {r.name: r for r in evaluate.run_checks(slo_burn, DATA)}
    return results[name]


class TestEngine(unittest.TestCase):
    def test_R1_burn_rate_math(self):
        # covers: R1
        self.assertAlmostEqual(slo_burn.window_burn(1, 1000), 1.0)
        self.assertAlmostEqual(slo_burn.window_burn(144, 10000), 14.4)

    def test_R1_zero_traffic_is_zero_burn(self):
        # covers: R1
        self.assertEqual(slo_burn.window_burn(0, 0), 0.0)

    def test_R2_rule_table(self):
        # covers: R2
        got = [(r.name, r.long, r.short, r.burn, r.action) for r in slo_burn.RULES]
        self.assertEqual(got, [("fast", 60, 5, 14.4, "page"),
                               ("medium", 360, 30, 6.0, "page"),
                               ("slow", 4320, 360, 1.0, "ticket")])


class TestGenerator(unittest.TestCase):
    def test_R3_same_seed_identical(self):
        # covers: R3
        a = scenarios.generate(scenarios.SEED)
        b = scenarios.generate(scenarios.SEED)
        self.assertEqual({k: v.series for k, v in a.items()}, {k: v.series for k, v in b.items()})

    def test_R3_other_seed_differs(self):
        # covers: R3
        a = scenarios.generate(scenarios.SEED)
        b = scenarios.generate(scenarios.SEED + 1)
        self.assertNotEqual(a["fast_outage"].series, b["fast_outage"].series)

    def test_R3_five_scenarios(self):
        # covers: R3
        self.assertEqual(sorted(DATA), ["fast_outage", "llm_agent_tools", "recovery",
                                        "short_blip", "slow_leak"])


class TestScenarios(unittest.TestCase):
    def test_R4_fast_outage(self):
        # covers: R4
        r = check("fast_outage")
        self.assertTrue(r.ok, r.actual)

    def test_R5_slow_leak(self):
        # covers: R5
        r = check("slow_leak")
        self.assertTrue(r.ok, r.actual)

    def test_R6_short_blip(self):
        # covers: R6
        r = check("short_blip")
        self.assertTrue(r.ok, r.actual)

    def test_R7_recovery(self):
        # covers: R7
        r = check("recovery")
        self.assertTrue(r.ok, r.actual)

    def test_R8_llm_agent_tools(self):
        # covers: R8
        r = check("llm_agent_tools")
        self.assertTrue(r.ok, r.actual)

    def test_R8_failures_are_bad_events(self):
        # covers: R8
        s = DATA["llm_agent_tools"]
        bad = sum(b for _, b in s.series[s.onset:s.incident_end])
        total = sum(t for t, _ in s.series[s.onset:s.incident_end])
        self.assertGreater(bad, 0)
        self.assertGreater(bad / total, 0.006)


class TestVerify(unittest.TestCase):
    def test_R9_verify_green(self):
        # covers: R9
        rc, out = verify_once()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.rstrip("\n").splitlines()[-1], "VERIFY 9/9")

    def test_R9_verify_exits_1_on_miss(self):
        # covers: R9
        d = os.path.join(ROOT, ".tmp", "miss")
        os.makedirs(d, exist_ok=True)
        src = open(os.path.join(ROOT, "slo_burn.py")).read()
        bad = mutants.apply_edit(src, 'Rule("fast", 60, 5, 14.4, "page")',
                                 'Rule("fast", 60, 5, 144.0, "page")')
        path = os.path.join(d, "slo_burn.py")
        with open(path, "w") as f:
            f.write(bad)
        rc, out = run_verify({"SLO_ENGINE": path})
        self.assertEqual(rc, 1, out)
        self.assertNotEqual(out.rstrip("\n").splitlines()[-1], "VERIFY 9/9")


class TestMutants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = mutants.run(DATA, os.path.join(ROOT, ".tmp", "mutants"),
                                 os.path.join(ROOT, "slo_burn.py"))

    def test_R10_control_passes(self):
        # covers: R10
        self.assertTrue(self.report.control_ok)

    def test_R10_fifteen_mutants_all_killed_by_named_scenario(self):
        # covers: R10
        self.assertEqual(len(self.report.mutants), 15)
        for m in self.report.mutants:
            self.assertTrue(m.killed, (m.name, m.failing))
            self.assertIn(m.expected, m.failing, m.name)

    def test_R10_noop_edit_is_rejected(self):
        # covers: R10
        with self.assertRaises(ValueError):
            mutants.apply_edit("abc", "zzz", "yyy")

    def test_R10_every_edit_changes_source(self):
        # covers: R10
        src = open(os.path.join(ROOT, "slo_burn.py")).read()
        for name, old, new, _ in mutants.MUTANTS:
            self.assertNotEqual(mutants.apply_edit(src, old, new), src, name)


class TestHostile(unittest.TestCase):
    def test_R11_empty_series(self):
        # covers: R11
        out = slo_burn.evaluate([])
        self.assertEqual({k: v for k, v in out.items()}, {"fast": [], "medium": [], "slow": []})

    def test_R11_series_shorter_than_windows(self):
        # covers: R11
        series = [(100, 100)] * 30
        out = slo_burn.evaluate(series)
        self.assertFalse(any(any(v) for v in out.values()))

    def test_R11_zero_traffic_minutes(self):
        # covers: R11
        series = [(0, 0)] * 5000
        out = slo_burn.evaluate(series)
        self.assertFalse(any(any(v) for v in out.values()))

    def test_R11_bad_greater_than_total(self):
        # covers: R11
        with self.assertRaises(ValueError):
            slo_burn.evaluate([(10, 11)])
        with self.assertRaises(ValueError):
            slo_burn.window_burn(5, 4)

    def test_R11_full_outage_in_full_window_fires(self):
        # covers: R11
        series = [(100, 100)] * 60
        self.assertTrue(slo_burn.evaluate(series)["fast"][-1])

    def test_R11_non_finite_and_non_int_counts_raise(self):
        # covers: R11
        nan, inf = float("nan"), float("inf")
        for series in ([(100, nan)], [(nan, 0)], [(inf, inf)], [(True, False)], [(1.5, 1)],
                       [(0, 100, 100)], [(-1, 0)], [(10, -1)]):
            with self.assertRaises(ValueError, msg=repr(series)):
                slo_burn.evaluate(series)

    def test_R11_nan_minute_cannot_hide_an_outage(self):
        # covers: R11
        series = [(100, 0)] * 4320 + [(float("nan"), float("nan"))] + [(100, 100)] * 60
        with self.assertRaises(ValueError):
            slo_burn.evaluate(series)

    def test_R11_total_traffic_loss_is_quiet_by_rule(self):
        # covers: R11
        series = [(100, 0)] * 4320 + [(0, 0)] * 120
        self.assertFalse(any(any(v) for v in slo_burn.evaluate(series).values()))

    def test_R11_gap_minute_is_a_zero_minute(self):
        # covers: R11
        series = [(100, 100)] * 60
        series[30] = (0, 0)
        self.assertTrue(slo_burn.evaluate(series)["fast"][-1])

    def test_R11_slo_without_a_budget_raises(self):
        # covers: R11
        saved = (slo_burn.SLO, slo_burn.BUDGET)
        try:
            for slo in (1.0, 0.0, 1.5):
                slo_burn.SLO, slo_burn.BUDGET = slo, 1 - slo
                with self.assertRaises(ValueError, msg=str(slo)):
                    slo_burn.evaluate([])
                with self.assertRaises(ValueError, msg=str(slo)):
                    slo_burn.window_burn(0, 0)
        finally:
            slo_burn.SLO, slo_burn.BUDGET = saved

    def test_R11_bad_rules_raise(self):
        # covers: R11
        series = [(100, 100)] * 100
        nan = float("nan")
        for rule in (slo_burn.Rule("x", 0, 0, 1.0, "page"), slo_burn.Rule("x", 5, 60, 1.0, "page"),
                     slo_burn.Rule("x", 60, 5, nan, "page"), slo_burn.Rule("x", 60, 5, 0.0, "page")):
            with self.assertRaises(ValueError, msg=repr(rule)):
                slo_burn.evaluate(series, (rule,))

    def test_R11_hostile_check_is_red_on_the_pre_fix_rules(self):
        # covers: R11
        # a stub that accepts everything must fail the hostile check (non-vacuous)
        src = open(os.path.join(ROOT, "slo_burn.py")).read()
        loose = mutants.apply_edit(mutants.apply_edit(src, "if type(v) is not int:", "if False:"),
                                   "if not 0 < BUDGET < 1:", "if False:")
        d = os.path.join(ROOT, ".tmp", "loose")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "slo_burn.py")
        with open(path, "w") as f:
            f.write(loose)
        mod = evaluate.load_module(path, "loose_engine")
        failing = [label for label, ok in evaluate.hostile_checks(mod) if not ok]
        self.assertIn("rejects_nan_bad", failing)
        self.assertIn("rejects_slo_1.0", failing)


class TestSeedRobustness(unittest.TestCase):
    def test_R13_twenty_other_seeds_pass_every_check(self):
        # covers: R13
        failed = []
        for k in range(1, 21):
            data = scenarios.generate(scenarios.SEED + k)
            for r in evaluate.run_checks(slo_burn, data):
                if not r.ok:
                    failed.append((scenarios.SEED + k, r.name))
        self.assertEqual(failed, [])


class TestReadme(unittest.TestCase):
    def readme(self):
        return open(os.path.join(ROOT, "README.md")).read()

    def test_R12_measures_line(self):
        # covers: R12
        lines = self.readme().splitlines()
        self.assertEqual(lines[0], "# slo-burn-alert")
        self.assertEqual(lines[1], "")
        self.assertTrue(lines[2].startswith("Measures: "))

    def test_R12_results_block_equals_verify_output(self):
        # covers: R12
        _, out = verify_once()
        text = self.readme()
        head = "## Results\n\n```\n"
        i = text.index(head) + len(head)
        j = text.index("\n```", i)
        self.assertEqual(text[i:j], out.rstrip("\n"))

    def test_R12_table_equals_evaluate_table(self):
        # covers: R12
        p = subprocess.run([sys.executable, os.path.join(ROOT, "evaluate.py"), "--table"],
                           capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0)
        lines = self.readme().splitlines()
        i = lines.index("## Scenarios") + 2
        got = []
        while i < len(lines) and lines[i].startswith("|"):
            got.append(lines[i])
            i += 1
        self.assertEqual(got, p.stdout.rstrip("\n").splitlines())

    def test_R12_synthetic_said_once(self):
        # covers: R12
        self.assertEqual(self.readme().lower().count("synthetic"), 1)

    def test_R12_no_marketing_words(self):
        # covers: R12
        text = self.readme().lower()
        for w in ["powerful", "robust", "seamless", "blazing", "cutting-edge", "world-class",
                  "best-in-class", "enterprise-grade", "production-grade", "state-of-the-art",
                  "revolutionary", "leverage", "game-chang"]:
            self.assertNotIn(w, text)


class TestLeakScan(unittest.TestCase):
    def test_no_internal_names_in_repo(self):
        banned = ["obs" + "idian", "ic" + "m/", "dewater" + "mark", "fab" + "le", "op" + "us",
                  "son" + "net", "hai" + "ku", "cla" + "ude", "anthr" + "opic", "/Us" + "ers/",
                  "michael" + "puod", "co-auth" + "ored", "~" + "/."]
        seen = 0
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", ".tmp", "__pycache__")]
            for f in files:
                with open(os.path.join(base, f), errors="replace") as fh:
                    text = fh.read().lower()
                seen += 1
                for b in banned:
                    self.assertNotIn(b.lower(), text, (f, b))
        self.assertGreater(seen, 8)


if __name__ == "__main__":
    unittest.main(verbosity=1)
