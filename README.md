# slo-burn-alert

Shows: multi-window, multi-burn-rate rules for a 99.9 percent, 30-day SLO. They page on a fast outage, ticket a slow leak, stay silent on a short blip and clear after recovery. A mutation check shows that each rule detail matters. It is a reference implementation of the multiwindow, multi-burn-rate alert rules from the Google SRE Workbook chapter "Alerting on SLOs". It runs on 5 constructed scenarios, and the mutation check covers 15 edits.

<!-- if-then:begin sha=58883671 -->
Pages on fast and medium budget burn, tickets slow burn, stays quiet on a short blip.

| if | then | expect |
|---|---|---|
| you want to see seven scenario checks pass; no exit 1 demo exists, so this is the evaluator with exit 0 | run `python3 evaluate.py` | exit 0, last lines below |

```text
PASS recovery: expected fast page clears within 6 min of outage end while 1h burn >= 14.4, no page at end; actual cleared +4 min after end, 1h burn then 249.3, pages at end 0; budget consumed 34.9%
PASS llm_agent_tools: expected medium page within 330 min, 0 fast page minutes; actual medium page at +321 min, 0 fast page minutes; budget consumed 7.7%
PASS hostile_inputs: expected 23 hostile-input rules hold (loud ValueError or stated quiet rule); actual 23/23 hold
PASS generator_determinism: expected same seed identical, other seed differs; actual same seed identical=True, other seed differs=True
checks 7/7
```

| caught | limit |
|---|---|
| fast_outage PASS; slow_leak PASS; short_blip PASS; recovery PASS; llm_agent_tools PASS; hostile_inputs 23/23; generator_determinism PASS; checks 7/7 | Assumes constant traffic of about 100 events per minute with no daily cycle; bounds depend on the seed. |

Exit 0 means these checks passed on this repo's own cases. It does not grade any other result.
<!-- if-then:end -->

Written in standard-library Python 3.

## Honesty Statement

The scenario data is synthetic: it is generated from a fixed seed inside this repository and nothing is measured from a real service. A pass shows the rules behave as specified on these series, not that they suit any particular service.

## Selftest

`make selftest` runs the planted-bug check: each planted bug must make the tests fail.

## Quickstart

```
python3 -I verify.py
python3 tests/test_spec.py
python3 tests/test_qa_boundary.py
```

`verify.py` runs the five scenarios, a hostile-input check, a generator determinism check, the boundary tests and the mutation check. It prints one line each, ends with `VERIFY N/N` and exits 1 on any miss. It needs Python 3.10 or newer and no network. Mutant copies of the engine are written to `.tmp/` (gitignored).

The requirements are in `SPEC.md`; `python3 tools/spec_trace.py --table` prints the test that covers each one.

## Rules

| Rule | Long window | Short window | Burn | Action |
|---|---|---|---|---|
| fast | 1h | 5m | 14.4 | page |
| medium | 6h | 30m | 6 | page |
| slow | 3d | 6h | 1 | ticket |

A rule fires at a minute when both of its windows have a burn rate at or above the constant. The long window must also be fully populated.

## Burn-rate math

```
error budget fraction  = 1 - 0.999 = 0.001
burn rate of a window  = (bad / total) / 0.001
burn 1                 = the budget lasts exactly 30 days
burn 14.4 for 1 hour   = 14.4 / 720 hours = 2% of the 30-day budget
burn 6 for 6 hours     = 6 x 6 / 720 = 5% of the budget
burn 1 for 3 days      = 3 / 30 = 10% of the budget
```

Budget consumed in the table is the bad events from onset to the end of the incident, divided by 4,320 events. That is 0.001 x 4,320,000 nominal events in 30 days.

## Scenarios

| Scenario | Expected | Actual | Result | Budget consumed |
|---|---|---|---|---|
| fast_outage | fast page within 5 min of onset | fast page at +1 min | PASS | 35.8% |
| slow_leak | ticket within 1440 min, 0 page minutes | ticket at +1216 min, 0 page minutes | PASS | 30.4% |
| short_blip | 0 alert minutes, 5m burn peak >= 14.4, 1h burn peak < 14.4 | 0 alert minutes, 5m peak 147.3, 1h peak 13.2 | PASS | 1.8% |
| recovery | fast page clears within 6 min of outage end while 1h burn >= 14.4, no page at end | cleared +4 min after end, 1h burn then 249.3, pages at end 0 | PASS | 34.9% |
| llm_agent_tools | medium page within 330 min, 0 fast page minutes | medium page at +321 min, 0 fast page minutes | PASS | 7.7% |
| hostile_inputs | 23 hostile-input rules hold (loud ValueError or stated quiet rule) | 23/23 hold | PASS | n/a |

- fast_outage: 30 minutes at 50 percent errors after 3 days of baseline.
- slow_leak: 3 days at 0.3 percent errors (burn 3), below the page constants.
- short_blip: 3 minutes at 20 percent errors. The 5m window alone would alert; the 1h window stays below 14.4, so the pair does not fire.
- recovery: the outage ends and the fast page clears 4 minutes later because the 5m window empties. The 1h window is still at burn 249.
- llm_agent_tools: an agent makes tool calls (search, code_exec, http_fetch); a failed call is a bad event. One tool fails 2.6 percent of the time for 8 hours, which is about burn 8 overall. The medium pair pages and the fast pair stays quiet.

## Results

```
PASS fast_outage: expected fast page within 5 min of onset; actual fast page at +1 min; budget consumed 35.8%
PASS slow_leak: expected ticket within 1440 min, 0 page minutes; actual ticket at +1216 min, 0 page minutes; budget consumed 30.4%
PASS short_blip: expected 0 alert minutes, 5m burn peak >= 14.4, 1h burn peak < 14.4; actual 0 alert minutes, 5m peak 147.3, 1h peak 13.2; budget consumed 1.8%
PASS recovery: expected fast page clears within 6 min of outage end while 1h burn >= 14.4, no page at end; actual cleared +4 min after end, 1h burn then 249.3, pages at end 0; budget consumed 34.9%
PASS llm_agent_tools: expected medium page within 330 min, 0 fast page minutes; actual medium page at +321 min, 0 fast page minutes; budget consumed 7.7%
PASS hostile_inputs: expected 23 hostile-input rules hold (loud ValueError or stated quiet rule); actual 23/23 hold
PASS generator_determinism: expected same seed identical, other seed differs; actual same seed identical=True, other seed differs=True
PASS qa_boundary: expected every boundary test passes; actual 19/19 pass
control copy: passes all scenarios
mutant long_window_only: KILLED (must fail recovery; failed recovery,qa_boundary)
mutant short_window_only: KILLED (must fail short_blip; failed slow_leak,short_blip,llm_agent_tools)
mutant fast_burn_144: KILLED (must fail fast_outage; failed fast_outage,qa_boundary)
mutant fast_burn_1_44: KILLED (must fail short_blip; failed slow_leak,short_blip,llm_agent_tools,qa_boundary)
mutant slow_burn_10: KILLED (must fail slow_leak; failed slow_leak,qa_boundary)
mutant no_warmup_check: KILLED (must fail hostile_inputs; failed hostile_inputs,qa_boundary)
mutant swap_burn_constants: KILLED (must fail short_blip; failed short_blip,llm_agent_tools,qa_boundary)
mutant slow_action_page: KILLED (must fail slow_leak; failed slow_leak,recovery,qa_boundary)
mutant swap_window_pair: KILLED (must fail hostile_inputs; failed fast_outage,slow_leak,short_blip,recovery,llm_agent_tools,hostile_inputs,qa_boundary,error:ValueError)
mutant int_check_off: KILLED (must fail hostile_inputs; failed hostile_inputs)
mutant budget_check_off: KILLED (must fail hostile_inputs; failed hostile_inputs)
mutant strict_greater_than: KILLED (must fail qa_boundary; failed qa_boundary)
mutant window_off_by_one: KILLED (must fail qa_boundary; failed qa_boundary)
mutant fast_action_ticket: KILLED (must fail qa_boundary; failed qa_boundary)
mutant medium_action_ticket: KILLED (must fail qa_boundary; failed qa_boundary)
mutants killed 15/15
VERIFY 9/9
```

A test fails when this block or the scenario table differs from the program output.

## Limitations

- The series have constant traffic (about 100 events per minute) and no daily cycle, so low-traffic noise is not tested.
- The detection bounds are set from the expected value plus margin. The llm_agent_tools bound has a 9 minute margin (321 against 330). The short_blip 1h peak is 13.2 against 14.4. Both depend on the seed. With 20 other seeds (shipped seed + 1 to + 20) every check passes: llm_agent_tools 20/20 (detection at +232 to +306 min). short_blip also passes 20/20 (1h peak 8.9 to 11.9). Over + 1 to + 100 both are 100/100, with the worst cases at +309 min and a 1h peak of 13.1. The shipped seed is slower and higher than all of them, so it is the tightest case, not a typical one. A seed far outside this range could still miss the 330 minute bound.
- The mutation check covers fifteen edits: long window only, short window only, fast burn 144, fast burn 1.44, slow burn 10, no warm-up check. The rest are swapped burn constants, slow rule as a page, swapped window pair, integer check off, budget check off. The list also has strict greater than in place of at or above and trailing window off by one. It ends with fast rule as a ticket and medium rule as a ticket. The last four are caught by the boundary tests. Other edits are not checked. The swapped window pair is rejected by the rule check at load; with that check removed it is still caught by the cold-start rule.
- Input rules: counts must be plain integers with 0 <= bad <= total, otherwise ValueError (NaN, infinity, booleans, floats, negatives, bad above total, timestamped tuples). The list order is the time axis and there are no timestamps. So a missing minute has to be supplied as (0, 0) and out-of-order samples cannot be detected. A window with zero traffic has burn 0, so a total loss of traffic never fires. This is a ratio rule and needs a separate absence alert. An SLO of 100 percent or 0 percent raises ValueError because there is no error budget to burn.
- The short blip is suppressed by the long window. The short window is what clears an alert after recovery, and the recovery scenario is the one that tests it.
- Window lengths are in minutes and the SLO window is fixed at 30 days. There is no notification routing, ticket creation or metrics backend.
