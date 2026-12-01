---
generated_by: Claude Sonnet 5.5 (claude-sonnet-5-5)
---
# qms-as-code: design

Quality-system records for a medical device as plain YAML in git, checked by a CLI and CI.
A change that leaves a requirement without verification, a hazard without a risk control, or a
risk control without evidence fails the build, the way a type error would.

Not legal or regulatory advice. It models the structure of ISO 13485 design controls, ISO 14971 risk
management and IEC 62304 software lifecycle records. It does not certify compliance. The example
device is fictional.

## Stack
Python 3.13, uv, pydantic v2, typer, ruamel.yaml or PyYAML (safe load only), pytest, hypothesis, ruff, mypy (strict).
Layout: `src/qms/`, `tests/`, `examples/halcyon-1/` (fictional syringe pump), `docs/`.

## Record types (one YAML file per record, id in the file name)
| Kind | Id pattern | Key fields |
|---|---|---|
| user_need | UN-nnn | text, source |
| requirement | REQ-nnn | text, kind (functional, performance, safety, software), derives_from [UN], software_class (A/B/C, optional) |
| hazard | HAZ-nnn | hazardous_situation, harm, severity (1-5), probability (1-5), initial_risk (computed), controls [RC] |
| risk_control | RC-nnn | text, kind (inherent, protective, information), implemented_by [REQ], residual_severity, residual_probability |
| test | TST-nnn | text, level (unit, integration, system, validation), verifies [REQ or RC], protocol_ref |
| result | RES-nnn | test, outcome (pass, fail, blocked), date, executed_by, evidence_ref, software_version |
| soup | SOUP-nnn | name, version, anomaly_list_reviewed (bool), hazards [HAZ] |
| design_review | DR-nnn | phase, date, attendees, items_reviewed [ids], open_actions |

## Rules the checker enforces (each has an id, a severity, a test and a docs entry)
- R001 every record id is unique and its file name matches its id
- R002 every reference resolves to an existing record of the right kind
- R003 every user_need has at least one requirement deriving from it
- R004 every requirement has at least one test verifying it
- R005 every hazard has at least one risk control, and every risk control is implemented by a requirement
- R006 every test has a latest result, and the latest result for each test passes
- R007 a requirement or control verified only by tests whose latest result predates a change to the requirement is stale (use the git commit time of the record)
- R008 residual risk must not exceed initial risk, and a residual risk above the acceptability threshold in `qms.toml` needs a recorded benefit-risk justification
- R009 software_class C requirements need a system-level test and an integration-level test
- R010 every soup item has anomaly_list_reviewed true before release
- R011 no cycles in derivation, no orphan records (nothing references them and they reference nothing)

## Commands
- `qms check [path]`: run all rules, exit 1 on any error, `--format text|json|github` annotations
- `qms matrix`: traceability matrix (UN -> REQ -> TST -> RES, HAZ -> RC -> REQ) as Markdown and CSV
- `qms risk`: risk matrix report (initial and residual, 5x5 grid) as Markdown
- `qms report`: a design-history-style Markdown bundle: matrix, risk, open items, rule results, with the git commit hash
- `qms graph`: Graphviz DOT of the trace graph
- `qms new <kind>`: scaffold the next record with the next free id

## Quality bar
- 100 percent of rules have a passing and a failing fixture
- property tests: generating a random valid project never fails `check`; deleting any one record from a valid project always fails at least one rule
- strict mypy and ruff clean; coverage reported in CI
- the example device passes `check`, and a sibling `examples/halcyon-1-broken/` fails with one error per rule
- docs: README with a 30-second demo (commands and real output pasted from a run), `docs/rules.md`, `docs/concepts.md`
