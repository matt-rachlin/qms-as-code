# Halcyon-1, broken on purpose

A copy of the fictional `halcyon-1` project with exactly one finding per rule, R000 to R016 (R016 is a warning, the rest are errors).
Fictional data; not regulatory advice. The test suite asserts one finding per rule
(`tests/test_examples.py`).

| Rule | Where | What was broken |
|---|---|---|
| R000 | `user_needs/UN-099.yaml` | no `source` field |
| R001 | `design_reviews/DR-2.yaml` | file name does not match id `DR-002` |
| R002 | `DR-001` | reviews `REQ-099`, which does not exist |
| R003 | `UN-004` | no requirement derives from it |
| R004 | `REQ-008` | no test verifies it |
| R005 | `RC-005` | no requirement implements it |
| R006 | `TST-006` | latest result fails |
| R007 | `REQ-004` | only result (2026-01-15) predates the requirement's last change |
| R008 | `HAZ-002` | residual risk 10 is above the threshold 6 with no justification |
| R009 | `REQ-003` | software class C with no integration-level test |
| R010 | `SOUP-002` | anomaly list not reviewed |
| R011 | `SOUP-003` | orphan: nothing references it and it references nothing |
| R012 | `RES-022` | dated 2099-01-01, after the day of the check |
| R013 | `REQ-009` | derives from nothing, so it does not trace to a user need |
| R014 | `RC-006` | no test verifies it, and `REQ-008`, which implements it, has no test |
| R015 | `UN-003` | no validation-level test (`TST-011` of the valid example is left out) |
| R016 | `TST-021` | `protocol_ref` still reads `TODO ...` (a warning) |

```
uv run qms check examples/halcyon-1-broken
```

ends with `16 error(s), 1 warning(s) in 53 record(s)` and exit status 1.

---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
