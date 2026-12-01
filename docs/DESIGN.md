---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
---
# qms-as-code: design

This is the design record: the intent and the decisions behind the tool, kept in step with the
code. Where they differ, the code and its tests are the authority and this file is out of date.
The original design was written by Claude Sonnet 5.5 (claude-sonnet-5-5); this revision brings
it in line with the code after a review (rules R012 to R016, author-time change detection, the
records tree id, the weakened deletion property).

Quality-system records for a medical device as plain YAML in git, checked by a CLI and CI.
A change that leaves a requirement without verification, a hazard without a risk control, or a
risk control without evidence fails the build, the way a type error would.

Not legal or regulatory advice. It models the structure of ISO 13485 design controls, ISO 14971 risk
management and IEC 62304 software lifecycle records. It does not certify compliance. The example
device is fictional.

## Stack
Python 3.13, uv (lock pinned with a seven-day `exclude-newer` span in `pyproject.toml`),
pydantic v2 (strict ints and bools for risk levels and flags), typer, PyYAML (a safe loader that
refuses duplicate and unhashable keys), pytest, pytest-cov (95 percent floor), hypothesis, ruff,
mypy (strict). Git is read through its command line, never written.
Layout: `src/qms/`, `tests/`, `examples/halcyon-1/` (fictional syringe pump),
`examples/halcyon-1-broken/`, `docs/`.

## Record types (one YAML file per record, id in the file name)
| Kind | Id pattern | Key fields |
|---|---|---|
| user_need | UN-nnn | text, source |
| requirement | REQ-nnn | text, kind (functional, performance, safety, software), derives_from [UN or REQ], software_class (A/B/C; required for kind software) |
| hazard | HAZ-nnn | hazardous_situation, harm, severity (1-5), probability (1-5), initial_risk (computed), controls [RC], benefit_risk_justification (optional) |
| risk_control | RC-nnn | text, kind (inherent, protective, information), implemented_by [REQ], residual_severity, residual_probability |
| test | TST-nnn | text, level (unit, integration, system, validation), verifies [REQ or RC; UN for validation level only], protocol_ref |
| result | RES-nnn | test, outcome (pass, fail, blocked), date, executed_by, evidence_ref, software_version |
| soup | SOUP-nnn | name, version, anomaly_list_reviewed (bool), hazards [HAZ] |
| design_review | DR-nnn | phase, date, attendees, items_reviewed [ids], open_actions |

Id digits are ASCII. Record files end in `.yaml` or `.yml` in any case; symbolic links are
refused.

## Rules the checker enforces (each has an id, a severity, a test and a docs entry)
- R000 every file loads (schema, strict types, safe YAML, a valid `qms.toml` with no unknown keys, at least one record file)
- R001 every record id is unique and its file name matches its id
- R002 every reference resolves to an existing record of the right kind; only a validation-level test may verify a user need
- R003 every user_need has at least one requirement deriving from it
- R004 every requirement has at least one test verifying it
- R005 every hazard has a risk control; every risk control controls a hazard and is implemented by a requirement
- R006 every test has a latest result, and the latest result for each test passes
- R007 a user need, requirement or risk control whose verifying tests' latest results all predate its last change is stale; a control's verifying tests include those of the requirements implementing it. The change time is the git author time of the record's last commit (kept by a rebase), compared as a UTC day
- R008 residual risk must not exceed initial risk, and a residual risk above the acceptability threshold in `qms.toml` needs a recorded benefit-risk justification
- R009 software_class C requirements need a system-level test and an integration-level test (a deliberate simplification)
- R010 every soup item has anomaly_list_reviewed true
- R011 no cycles in derivation, no orphan records (nothing references them and they reference nothing)
- R012 no result is dated more than one day after the date of the check (UTC)
- R013 every requirement reaches a user need through derives_from
- R014 every risk control is verified by a test, directly or through a requirement that implements it
- R015 every user need is verified by at least one validation-level test
- R016 (warning) no field still holds a `TODO` placeholder from `qms new`

## Commands
- `qms check [path]`: run all rules; exit 1 on any error (or any warning with `--strict`), 2 when qms itself fails; `--format text|json|github`
- `qms matrix`: traceability matrix (UN -> REQ -> TST -> RES, HAZ -> RC -> REQ) as Markdown and CSV
- `qms risk`: risk matrix report (initial and residual, 5x5 grid) as Markdown
- `qms report`: the design and development file as one Markdown bundle: matrix, risk, open items, rule results, with the git tree id of the project folder
- `qms graph`: Graphviz DOT of the trace graph
- `qms new <kind>`: scaffold the next record with the next free id; its placeholders fail R016

## Quality bar
- every rule has a passing and a failing fixture
- property tests: a random valid project never fails `check`. The deletion property is weaker than first designed: deleting any record other than a SOUP item or a design review from a lean project (one result per test, each hazard with its own controls) fails at least one rule, and deleting any record another record references fails R002. Nothing references a SOUP item or a design review, and in a rich project an older result or a shared control is redundant, so no rule can notice those deletions.
- derivation graphs are walked iteratively: a 3000-deep chain and a 12-layer, 4-wide diamond each check and render in under 5 seconds
- strict mypy and ruff clean; coverage at least 95 percent
- the example device passes `check`, and a sibling `examples/halcyon-1-broken/` has one finding per rule
- docs: README with a demo (commands and real output pasted from a run), `docs/rules.md`, `docs/concepts.md`
