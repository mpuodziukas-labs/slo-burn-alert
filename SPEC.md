# SPEC: multi-window, multi-burn-rate SLO alerting

Problem: show, with a seeded synthetic series and a mutation check, that a multi-window multi-burn-rate rule set pages fast on a constructed outage, tickets a slow leak, ignores a short blip, and clears once the short window recovers.

Audience: reviewers who want a runnable check of the published alerting pattern, not a monitoring product.

## Fixed parameters

- SLO 99.9 percent over 30 days. Error budget fraction 0.001.
- Burn rate of a window = (bad / total) / 0.001.
- A rule fires at minute t when the long window AND the short window both have burn >= the rule constant, and the long window is fully populated.

| Rule | Long | Short | Burn | Action | Check |
|------|------|-------|------|--------|-------|
| fast | 1h | 5m | 14.4 | page | `make test` |
| medium | 6h | 30m | 6 | page | `make test` |
| slow | 3d | 6h | 1 | ticket | `make test` |

## Requirements (each is pass or fail)

- R1 Burn rate of a window equals (bad / total) / 0.001; a window with zero traffic has burn 0.0. Oracle: `python3 tests/test_spec.py TestEngine` prints `OK`.
- R2 The rule table is exactly the three rules above. Oracle: `python3 tests/test_spec.py TestEngine` prints `OK`.
- R3 The generator is deterministic: the same seed gives byte-identical series; a different seed gives a different series. Oracle: `python3 tests/test_spec.py TestGenerator` prints `OK`.
- R4 fast_outage: the fast rule fires within 5 minutes of onset. Oracle: `python3 -I verify.py` prints `PASS fast_outage: expected fast page within 5 min of onset; actual fast page at +1 min; budget consumed 35.8%`.
- R5 slow_leak: the slow rule fires within 1440 minutes of onset and no page rule ever fires. Oracle: `python3 -I verify.py` prints `PASS slow_leak: expected ticket within 1440 min, 0 page minutes; actual ticket at +1216 min, 0 page minutes; budget consumed 30.4%`.
- R6 short_blip: no rule fires at any minute; the 5m burn peaks at or above 14.4 while the 1h burn peaks below 14.4. Oracle: `python3 -I verify.py` prints `PASS short_blip: expected 0 alert minutes, 5m burn peak >= 14.4, 1h burn peak < 14.4; actual 0 alert minutes, 5m peak 147.3, 1h peak 13.2; budget consumed 1.8%`.
- R7 recovery: the fast rule clears within 6 minutes of outage end, at a minute where the 1h burn is still at or above 14.4; no page rule is firing at the end of the series. Oracle: `python3 -I verify.py` prints `PASS recovery: expected fast page clears within 6 min of outage end while 1h burn >= 14.4, no page at end; actual cleared +4 min after end, 1h burn then 249.3, pages at end 0; budget consumed 34.9%`.
- R8 llm_agent_tools: tool-call failures count as bad events; the medium rule fires within 330 minutes of onset and the fast rule never fires. Oracle: `python3 -I verify.py` prints `PASS llm_agent_tools: expected medium page within 330 min, 0 fast page minutes; actual medium page at +321 min, 0 fast page minutes; budget consumed 7.7%`.
- R9 `/usr/bin/python3 -I verify.py` is the one command. It exits 0 and its last line is `VERIFY 9/9`; the ninth check runs tests/test_qa_boundary.py against the engine file; it exits 1 when any check misses. Oracle: `python3 -I verify.py` exits 0 and its last line is `VERIFY 9/9`; `python3 tests/test_spec.py TestVerify` prints `OK`.
- R10 Mutation check: the unmodified copy passes every scenario; each of 15 mutants (long-window only, short-window only, fast burn 144, fast burn 1.44, slow burn 10, no warm-up check, swapped burn constants, slow rule as page, swapped window pair, integer check off, budget check off, strict greater than, trailing window off by one, fast rule as ticket, medium rule as ticket) fails the check named for it; the last four are named for qa_boundary, the boundary tests. Each mutant edit must change the source (no-op edit fails the check). A mutant the engine rejects with an error counts as failing every check. Oracle: `python3 -I verify.py` prints `mutants killed 15/15`.
- R11 Hostile inputs, each by a stated rule: an empty series, a series shorter than every window, all-zero traffic, a total loss of traffic after healthy traffic, and a (0, 0) gap minute give no crash; zero traffic has burn 0, so a total loss of traffic never fires (stated limit). Counts that are not plain integers (NaN, infinity, bool, float), negative counts, bad greater than total, and timestamped tuples raise ValueError, including a single NaN minute before an outage. An SLO of 100 percent, 0 percent or above 100 percent raises ValueError. A rule with a window below 1, short longer than long, or a burn constant that is NaN, infinite, a bool, zero or negative raises ValueError, as do two rules with the same name, a window below 1 and a series that is None, a dict or holds anything but (total, bad) pairs. List order is the time axis; there are no timestamps, so out-of-order samples cannot be detected. Oracle: `python3 -I verify.py` prints `PASS hostile_inputs: expected 23 hostile-input rules hold (loud ValueError or stated quiet rule); actual 23/23 hold`.
- R12 README line 1 is `# slo-burn-alert`, line 2 is blank, line 3 starts with `Shows: `; its Results block equals the output of `verify.py` and its scenario table equals `python3 evaluate.py --table`; it says once that the data is synthetic. Oracle: `python3 tests/test_spec.py TestReadme` prints `OK`.
- R13 Seed robustness: with the 20 seeds after the shipped one, every scenario check passes (20/20), and the README states the count and the observed range for the two thin margins (llm_agent_tools bound 321 against 330, short_blip 1h peak 13.2 against 14.4). Oracle: `python3 tests/test_spec.py TestSeedRobustness` prints `OK`.

- R14 Traceability: every requirement above is covered by a test tagged `covers: R<n>`, no tag names a missing requirement, and `python3 tests/test_spec.py` fails when either rule breaks. Oracle: `python3 tools/spec_trace.py` prints `spec-trace: GREEN requirements covered 14/14`.

## Traceability

`python3 tools/spec_trace.py --table` prints the requirement-to-test map. `python3 tests/test_spec.py` runs the same check through `tests/test_spec_trace.py`.

## Out of scope

Real traffic, a metrics backend, notification routing, ticket creation, SLO windows other than 30 days, per-service tuning.

## Threats to the claim

Steelman (strongest case this proves nothing):
- The scenarios are generated by the same author as the rules, so they confirm the author's expectations only.
- Detection bounds are set from the analytic expectation plus margin, so they can hide a slow rule.
- A synthetic series has no diurnal traffic, so low-traffic noise is not tested.

What an SRE would say this does not prove: it shows that a few dozen lines of arithmetic implement the published rule table on five series the same author wrote, and that fifteen edits to that arithmetic are noticed. It does not show that 14.4, 6 and 1 are the right constants for any service, that the windows suit a service with daily traffic cycles or sparse traffic (where one failed request can cross a threshold), or that a page would reach a human, since there is no routing, deduplication or inhibition. Per-minute integer counts hide the real work of collecting them: scrape gaps, counter resets, late data and clock skew all arrive before this code and are out of reach of it. A total loss of traffic is silent by the stated zero-traffic rule, so an absence alert is still needed. The seed range (20/20, and 100/100 on a wider run) shows the thin margins are not a one-seed accident, but all seeds share one generator and one traffic shape, so it says nothing about other shapes. The mutation count is a floor on test strength, not a measure of it: an equivalent edit, such as swapping which window is called long in the AND, cannot be killed because it changes nothing.

Pre-mortem (how it fails in front of a screener):
- A reviewer changes a constant or condition outside the fifteen listed edits and the checks still pass: the README lists exactly which edits are covered and says other edits are not checked.
- A reviewer reads "short blip suppressed by the short window" and finds the long window did the suppression: the README states which window does what, and the recovery scenario is the one that exercises the short window.
- A reviewer asks for real incident data or a seed that breaks a margin: the README says the data is synthetic, gives the seed counts, and says a seed far outside the range could miss the 330 minute bound.
