"""One command: /usr/bin/python3 -I verify.py

Prints each scenario check, the mutation self-check, then `VERIFY N/N`. Exits 1 on any miss.
Set SLO_ENGINE to a file path to test a different engine copy.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import evaluate  # noqa: E402
import mutants  # noqa: E402
import scenarios  # noqa: E402

TOTAL = 9


def main(argv=None):
    if argv:
        print("usage: verify.py (takes no arguments)")
        return 2
    data = scenarios.generate(scenarios.SEED)
    path = os.environ.get("SLO_ENGINE") or os.path.join(HERE, "slo_burn.py")
    results = evaluate.run_checks(evaluate.load_module(path), data)
    results.append(evaluate.determinism_check())
    results.append(evaluate.qa_check(path))
    for r in results:
        print(evaluate.format_line(r))
    passed = sum(1 for r in results if r.ok)

    report = mutants.run(data, os.path.join(HERE, ".tmp", "mutants"), path)
    print("control copy: %s" % ("passes all scenarios" if report.control_ok
                                else "FAILS " + ",".join(report.control_failing)))
    for m in report.mutants:
        print("mutant %s: %s (must fail %s; failed %s)" % (
            m.name, "KILLED" if m.killed else "SURVIVED", m.expected,
            ",".join(m.failing) or "none"))
    killed = sum(1 for m in report.mutants if m.killed)
    print("mutants killed %d/%d" % (killed, len(report.mutants)))
    if report.control_ok and killed == len(report.mutants):
        passed += 1

    print("VERIFY %d/%d" % (passed, TOTAL))
    return 0 if passed == TOTAL else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
