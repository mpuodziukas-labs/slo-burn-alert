"""Multi-window, multi-burn-rate alert rules for a 99.9 percent, 30-day SLO.

A series is a list of (total, bad) request counts, one entry per minute.

Input rules: counts are plain ints with 0 <= bad <= total, else ValueError. List order is
the time axis; there are no timestamps, so a missing minute must be supplied as (0, 0). A
window with zero traffic has burn 0.0, so a total loss of traffic never fires. The SLO must
leave a budget (0 < budget < 1) and rule windows must satisfy 1 <= short <= long.
"""
from collections import namedtuple

SLO = 0.999
BUDGET = round(1 - SLO, 12)

Rule = namedtuple("Rule", "name long short burn action")

RULES = (
    Rule("fast", 60, 5, 14.4, "page"),
    Rule("medium", 360, 30, 6.0, "page"),
    Rule("slow", 4320, 360, 1.0, "ticket"),
)


def _check_budget():
    """SLO must leave a budget: 0 < BUDGET < 1. A 100 percent or 0 percent SLO has no burn rate."""
    if not 0 < BUDGET < 1:
        raise ValueError("SLO must be strictly between 0 and 1, got budget fraction %r" % (BUDGET,))


def _check_counts(bad, total):
    """Counts are plain integers (not bool, float, NaN or inf) with 0 <= bad <= total."""
    for v in (bad, total):
        if type(v) is not int:
            raise ValueError("counts must be int, got %r" % (v,))
    if bad < 0 or total < 0 or bad > total:
        raise ValueError("need 0 <= bad <= total, got bad=%r total=%r" % (bad, total))


def _check_rule(rule):
    ok = (type(rule.long) is int and type(rule.short) is int and 1 <= rule.short <= rule.long
          and type(rule.burn) in (int, float) and 0 < rule.burn < float("inf"))
    if not ok:
        raise ValueError("bad rule %r: need int windows 1 <= short <= long and 0 < burn < inf" % (rule,))


def window_burn(bad, total):
    """Burn rate of a window: error rate divided by the error budget fraction."""
    _check_budget()
    _check_counts(bad, total)
    if total == 0:
        return 0.0
    return bad / (total * BUDGET)


def burn_series(series, window):
    """Burn rate of the trailing window at every minute (shorter windows near the start)."""
    _check_budget()
    if type(window) is not int or window < 1:
        raise ValueError("window must be an int >= 1, got %r" % (window,))
    if series is None or isinstance(series, dict):
        raise ValueError("series must be a sequence of (total, bad) pairs, got %r" % (series,))
    try:
        series = list(series)
    except TypeError:
        raise ValueError("series must be a sequence of (total, bad) pairs, got %r" % (series,))
    totals = [0]
    bads = [0]
    for pair in series:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("each series element must be a (total, bad) pair, got %r" % (pair,))
        total, bad = pair
        _check_counts(bad, total)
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
    _check_budget()
    for rule in rules:
        _check_rule(rule)
    names = [rule.name for rule in rules]
    if len(set(names)) != len(names):
        raise ValueError("duplicate rule names: %r" % (names,))
    out = {}
    for rule in rules:
        long_b = burn_series(series, rule.long)
        short_b = burn_series(series, rule.short)
        out[rule.name] = [
            i >= rule.long - 1 and long_b[i] >= rule.burn and short_b[i] >= rule.burn
            for i in range(len(series))
        ]
    return out
