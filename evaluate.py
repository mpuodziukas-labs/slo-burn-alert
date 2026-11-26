"""Scenario checks. Prints one line per check, then `checks N/N`.

Run: /usr/bin/python3 -I evaluate.py [--table]
"""
import importlib.util
import os
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import scenarios  # noqa: E402

Result = namedtuple("Result", "name ok expected actual budget")

FAST_BURN = 14.4     # spec constant, kept apart from the engine under test
FAST_TTD = 5
LEAK_TTD = 1440
CLEAR_DELAY = 6
AGENT_TTD = 330


def load_module(path, name="engine_under_test"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _first(flags, start):
    for i in range(start, len(flags)):
        if flags[i]:
            return i
    return None


def _budget(engine, s):
    bad = sum(b for _, b in s.series[s.onset:s.incident_end])
    return 100.0 * bad / (engine.BUDGET * scenarios.MONTH_EVENTS)


def _page_names(engine):
    return [r.name for r in engine.RULES if r.action == "page"]


def _show(v):
    return "none" if v is None else str(v)


def run_checks(engine, data):
    out = []
    for name in ("fast_outage", "slow_leak", "short_blip", "recovery", "llm_agent_tools"):
        s = data[name]
        fl = engine.evaluate(s.series)
        clean = not any(any(f[:s.onset]) for f in fl.values())
        budget = "%.1f%%" % _budget(engine, s)
        note = "" if clean else ", false alert before onset"

        if name == "fast_outage":
            t = _first(fl["fast"], s.onset)
            ttd = None if t is None else t - s.onset
            ok = clean and ttd is not None and ttd <= FAST_TTD
            exp = "fast page within %d min of onset" % FAST_TTD
            act = "fast page at +%s min%s" % (_show(ttd), note)

        elif name == "slow_leak":
            t = _first(fl["slow"], s.onset)
            ttd = None if t is None else t - s.onset
            pages = sum(sum(fl[n]) for n in _page_names(engine))
            ok = clean and ttd is not None and ttd <= LEAK_TTD and pages == 0
            exp = "ticket within %d min, 0 page minutes" % LEAK_TTD
            act = "ticket at +%s min, %d page minutes%s" % (_show(ttd), pages, note)

        elif name == "short_blip":
            fired = sum(sum(f) for f in fl.values())
            peak5 = max(engine.burn_series(s.series, 5)[s.onset:s.onset + 10])
            peak60 = max(engine.burn_series(s.series, 60)[s.onset:])
            ok = fired == 0 and peak5 >= FAST_BURN and peak60 < FAST_BURN
            exp = "0 alert minutes, 5m burn peak >= 14.4, 1h burn peak < 14.4"
            act = "%d alert minutes, 5m peak %.1f, 1h peak %.1f" % (fired, peak5, peak60)

        elif name == "recovery":
            fast = fl["fast"]
            t0 = _first(fast, s.onset)
            clear = None
            if t0 is not None:
                clear = next((i for i in range(t0, len(fast)) if not fast[i]), None)
            delay = None if clear is None else clear - s.incident_end
            long_b = None if clear is None else engine.burn_series(s.series, 60)[clear]
            pages_end = sum(1 for n in _page_names(engine) if fl[n][-1])
            ok = (clean and delay is not None and delay <= CLEAR_DELAY
                  and long_b is not None and long_b >= FAST_BURN and pages_end == 0)
            exp = "fast page clears within %d min of outage end while 1h burn >= 14.4, no page at end" % CLEAR_DELAY
            act = "cleared +%s min after end, 1h burn then %s, pages at end %d%s" % (
                _show(delay), "none" if long_b is None else "%.1f" % long_b, pages_end, note)

        else:
            t = _first(fl["medium"], s.onset)
            ttd = None if t is None else t - s.onset
            fast_min = sum(fl["fast"])
            ok = clean and ttd is not None and ttd <= AGENT_TTD and fast_min == 0
            exp = "medium page within %d min, 0 fast page minutes" % AGENT_TTD
            act = "medium page at +%s min, %d fast page minutes%s" % (_show(ttd), fast_min, note)

        out.append(Result(name, bool(ok), exp, act, budget))
    return out


def determinism_check():
    a = scenarios.generate(scenarios.SEED)
    b = scenarios.generate(scenarios.SEED)
    c = scenarios.generate(scenarios.SEED + 1)
    same = all(a[k].series == b[k].series for k in a)
    differs = all(a[k].series != c[k].series for k in a)
    return Result("generator_determinism", same and differs,
                  "same seed identical, other seed differs",
                  "same seed identical=%s, other seed differs=%s" % (same, differs), None)


def format_line(r):
    tail = "" if r.budget is None else "; budget consumed %s" % r.budget
    return "%s %s: expected %s; actual %s%s" % ("PASS" if r.ok else "FAIL", r.name,
                                               r.expected, r.actual, tail)


def table(results):
    rows = ["| Scenario | Expected | Actual | Result | Budget consumed |",
            "|---|---|---|---|---|"]
    for r in results:
        rows.append("| %s | %s | %s | %s | %s |" % (r.name, r.expected, r.actual,
                                                    "PASS" if r.ok else "FAIL", r.budget))
    return rows


def main(argv):
    data = scenarios.generate(scenarios.SEED)
    path = os.environ.get("SLO_ENGINE") or os.path.join(HERE, "slo_burn.py")
    results = run_checks(load_module(path), data)
    if "--table" in argv:
        print("\n".join(table(results)))
        return 0
    results = results + [determinism_check()]
    for r in results:
        print(format_line(r))
    n = sum(1 for r in results if r.ok)
    print("checks %d/%d" % (n, len(results)))
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
