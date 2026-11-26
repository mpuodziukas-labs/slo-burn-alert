"""Multi-window, multi-burn-rate alert rules for a 99.9 percent, 30-day SLO.

A series is a list of (total, bad) request counts, one entry per minute.
"""
from collections import namedtuple

SLO = 0.999
BUDGET = 1 - SLO

Rule = namedtuple("Rule", "name long short burn action")

RULES = (
    Rule("fast", 60, 5, 14.4, "page"),
    Rule("medium", 360, 30, 6.0, "page"),
    Rule("slow", 4320, 360, 1.0, "ticket"),
)


def window_burn(bad, total):
    """Burn rate of a window: error rate divided by the error budget fraction."""
    if bad < 0 or total < 0 or bad > total:
        raise ValueError("need 0 <= bad <= total, got bad=%r total=%r" % (bad, total))
    if total == 0:
        return 0.0
    return (bad / total) / BUDGET


def burn_series(series, window):
    """Burn rate of the trailing window at every minute (shorter windows near the start)."""
    totals = [0]
    bads = [0]
    for total, bad in series:
        if bad < 0 or total < 0 or bad > total:
            raise ValueError("need 0 <= bad <= total, got bad=%r total=%r" % (bad, total))
        totals.append(totals[-1] + total)
        bads.append(bads[-1] + bad)
    out = []
    for i in range(len(series)):
        lo = max(0, i + 1 - window)
        out.append(window_burn(bads[i + 1] - bads[lo], totals[i + 1] - totals[lo]))
    return out


def evaluate(series, rules=None):
    """Return {rule name: [firing flag per minute]}.

    A rule fires when its long window is fully populated and the long AND short
    window burn rates are both at or above the rule constant.
    """
    rules = RULES if rules is None else rules
    out = {}
    for rule in rules:
        long_b = burn_series(series, rule.long)
        short_b = burn_series(series, rule.short)
        out[rule.name] = [
            i >= rule.long - 1 and long_b[i] >= rule.burn and short_b[i] >= rule.burn
            for i in range(len(series))
        ]
    return out
