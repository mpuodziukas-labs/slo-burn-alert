"""Seeded generator for the five planted scenarios. All data is generated here."""
import random
from collections import namedtuple

SEED = 20261125
RPM = 100            # nominal events per minute
WARM = 4320          # 3 days of baseline so every window is full at onset
BASE_P = 0.0002      # baseline bad-event probability (burn 0.2)
MONTH_EVENTS = RPM * 43200   # nominal events in the 30-day SLO window

Scenario = namedtuple("Scenario", "name series onset incident_end")

TOOLS = (("search", 0.4), ("code_exec", 0.3), ("http_fetch", 0.3))


def _minute(rng, p):
    n = RPM + rng.randint(-RPM // 10, RPM // 10)
    return (n, sum(1 for _ in range(n) if rng.random() < p))


def _agent_minute(rng, fail_p):
    """One minute of tool calls; a failed tool call is a bad event."""
    n = RPM + rng.randint(-RPM // 10, RPM // 10)
    bad = 0
    for _ in range(n):
        r = rng.random()
        acc = 0.0
        tool = TOOLS[-1][0]
        for name, share in TOOLS:
            acc += share
            if r < acc:
                tool = name
                break
        if rng.random() < fail_p[tool]:
            bad += 1
    return (n, bad)


def _build(rng, segments):
    series = []
    for minutes, p in segments:
        series.extend(_minute(rng, p) for _ in range(minutes))
    return series


def generate(seed=SEED):
    def rng(name):
        return random.Random("%s:%s" % (seed, name))

    out = {}

    s = _build(rng("fast_outage"), [(WARM, BASE_P), (30, 0.5), (30, BASE_P)])
    out["fast_outage"] = Scenario("fast_outage", s, WARM, WARM + 30)

    s = _build(rng("slow_leak"), [(WARM, BASE_P), (4320, 0.003)])
    out["slow_leak"] = Scenario("slow_leak", s, WARM, len(s))

    s = _build(rng("short_blip"), [(WARM, BASE_P), (3, 0.2), (57, BASE_P)])
    out["short_blip"] = Scenario("short_blip", s, WARM, WARM + 3)

    s = _build(rng("recovery"), [(WARM, BASE_P), (30, 0.5), (90, BASE_P)])
    out["recovery"] = Scenario("recovery", s, WARM, WARM + 30)

    r = rng("llm_agent_tools")
    healthy = {"search": BASE_P, "code_exec": BASE_P, "http_fetch": BASE_P}
    degraded = {"search": BASE_P, "code_exec": BASE_P, "http_fetch": 0.026}
    s = [_agent_minute(r, healthy) for _ in range(WARM)]
    s.extend(_agent_minute(r, degraded) for _ in range(480))
    out["llm_agent_tools"] = Scenario("llm_agent_tools", s, WARM, len(s))
    return out
