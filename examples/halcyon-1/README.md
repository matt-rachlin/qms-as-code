# Halcyon-1: a fictional syringe pump

Halcyon-1 is **fictional**. No real company, device, patient or test data is used. The
requirements, hazards, risk numbers, test protocols and results are invented to show how the
records fit together. It is not regulatory advice and not a template for a real risk file.

| Kind | Records |
|---|---|
| user needs | UN-001 to UN-003 |
| requirements | REQ-001 to REQ-007 (REQ-003 is software class C) |
| hazards | HAZ-001 to HAZ-003 |
| risk controls | RC-001 to RC-004 |
| tests | TST-001 to TST-011 (TST-009 to TST-011 are validation-level and verify the user needs) |
| results | RES-001 to RES-012 (RES-001 is an earlier failed run of TST-002) |
| SOUP | SOUP-001, SOUP-002 |
| design reviews | DR-001, DR-002 |

Check it:

```
uv run qms check examples/halcyon-1
```

Output from a run on 2026-12-01:

```
skipped 1 file(s) that are not records: examples/halcyon-1/README.md
ok: 44 record(s), no findings
```

The staleness rule R007 compares the author date of each record's last git commit (a UTC day)
with its test result dates (`date: 2026-12-01`). Editing a user need, requirement or risk
control here and committing it on a later day makes it stale until a newer result is recorded,
which is the rule doing its job.

`../halcyon-1-broken/` is the same device with one deliberate finding for each rule.

---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
