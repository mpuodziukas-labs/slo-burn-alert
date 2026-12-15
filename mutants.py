"""Mutation self-check. Copies of the engine are written under .tmp/ (overwritten each run)."""
import os
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import evaluate  # noqa: E402
import scenarios  # noqa: E402

# name, exact text to replace, replacement, scenario that must fail
MUTANTS = [
    ("long_window_only", " and short_b[i] >= rule.burn", "", "recovery"),
    ("short_window_only", "long_b[i] >= rule.burn and ", "", "short_blip"),
    ("fast_burn_144", 'Rule("fast", 60, 5, 14.4, "page")', 'Rule("fast", 60, 5, 144.0, "page")',
     "fast_outage"),
    ("fast_burn_1_44", 'Rule("fast", 60, 5, 14.4, "page")', 'Rule("fast", 60, 5, 1.44, "page")',
     "short_blip"),
    ("slow_burn_10", 'Rule("slow", 4320, 360, 1.0, "ticket")',
     'Rule("slow", 4320, 360, 10.0, "ticket")', "slow_leak"),
    ("no_warmup_check", "i >= rule.long - 1 and ", "", "hostile_inputs"),
    ("swap_burn_constants",
     'Rule("fast", 60, 5, 14.4, "page"),\n    Rule("medium", 360, 30, 6.0, "page"),',
     'Rule("fast", 60, 5, 6.0, "page"),\n    Rule("medium", 360, 30, 14.4, "page"),', "short_blip"),
    ("slow_action_page", 'Rule("slow", 4320, 360, 1.0, "ticket")',
     'Rule("slow", 4320, 360, 1.0, "page")', "slow_leak"),
    ("swap_window_pair", 'Rule("fast", 60, 5, 14.4, "page")', 'Rule("fast", 5, 60, 14.4, "page")',
     "hostile_inputs"),
    ("int_check_off", "if type(v) is not int:", "if False:", "hostile_inputs"),
    ("budget_check_off", "if not 0 < BUDGET < 1:", "if False:", "hostile_inputs"),
    ("strict_greater_than", "long_b[i] >= rule.burn and short_b[i] >= rule.burn",
     "long_b[i] > rule.burn and short_b[i] > rule.burn", "qa_boundary"),
    ("window_off_by_one", "lo = max(0, i + 1 - window)", "lo = max(0, i - window)", "qa_boundary"),
    ("fast_action_ticket", 'Rule("fast", 60, 5, 14.4, "page")', 'Rule("fast", 60, 5, 14.4, "ticket")',
     "qa_boundary"),
    ("medium_action_ticket", 'Rule("medium", 360, 30, 6.0, "page")',
     'Rule("medium", 360, 30, 6.0, "ticket")', "qa_boundary"),
]

MutantResult = namedtuple("MutantResult", "name killed failing expected")
Report = namedtuple("Report", "control_ok control_failing mutants")


def apply_edit(src, old, new):
    """Replace exactly one occurrence; refuse a no-op or ambiguous edit."""
    if src.count(old) != 1:
        raise ValueError("edit target found %d times: %r" % (src.count(old), old))
    out = src.replace(old, new)
    if out == src:
        raise ValueError("edit does not change the source: %r" % old)
    return out


def _failing(path, name, data):
    qa = [] if evaluate.qa_check(path).ok else ["qa_boundary"]
    try:
        mod = evaluate.load_module(path, name)
        return [r.name for r in evaluate.run_checks(mod, data) if not r.ok] + qa
    except Exception as exc:  # a mutant the engine rejects loudly counts as a failure of every check
        return list(evaluate.CHECK_NAMES) + qa + ["error:%s" % type(exc).__name__]


def _write(directory, src):
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "slo_burn.py")
    with open(path, "w") as f:
        f.write(src)
    return path


def run(data, tmpdir, src_path):
    with open(src_path) as f:
        src = f.read()
    control_failing = _failing(_write(os.path.join(tmpdir, "control"), src), "m_control", data)
    results = []
    for name, old, new, expected in MUTANTS:
        try:
            path = _write(os.path.join(tmpdir, name), apply_edit(src, old, new))
        except ValueError:
            results.append(MutantResult(name, False, [], expected))
            continue
        failing = _failing(path, "m_" + name, data)
        results.append(MutantResult(name, expected in failing, failing, expected))
    return Report(not control_failing, control_failing, results)


def main():
    # prevents: a mutation check that exits 0 while a mutant survives
    data = scenarios.generate(scenarios.SEED)
    path = os.path.join(HERE, "slo_burn.py")
    report = run(data, os.path.join(HERE, ".tmp", "mutants"), path)
    killed = sum(1 for m in report.mutants if m.killed)
    for m in report.mutants:
        print("mutant %s: %s" % (m.name, "KILLED" if m.killed else "SURVIVED"))
    print("control copy: %s" % ("passes all scenarios" if report.control_ok else "FAILS"))
    print("mutants %d/%d caught" % (killed, len(report.mutants)))
    return 0 if report.control_ok and killed == len(report.mutants) and report.mutants else 1


if __name__ == "__main__":
    sys.exit(main())
