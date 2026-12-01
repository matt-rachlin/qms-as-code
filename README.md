# qms-as-code

Medical-device quality-system records (user needs, requirements, hazards, risk controls, tests,
results, SOUP and design reviews) kept as plain YAML files in git, one record per file, and
checked by a small CLI. A change that leaves a requirement without a test, a hazard without a
risk control, or a test whose latest result failed makes `qms check` exit 1, so a pull request
that breaks traceability fails CI the way a type error would. The same records produce a
traceability matrix, a risk matrix, a Graphviz graph and a design-history-style report, all
deterministic, so they can be checked in and diffed.

**This is not regulatory advice and it does not certify anything.** See [Limitations](#limitations).
The example device, Halcyon-1, is fictional.

## Why this exists

Opinion: design-control records tend to live in documents and spreadsheets that drift away from
the design. A missing link (a requirement nobody tests, a risk control nothing implements) is
found at an audit or a design review, weeks after it was introduced. Kept as code, the same
records get the tools software already has:

- **Review in pull requests.** Each record is a small YAML file, so a change to a requirement or
  a risk estimate is a readable diff with an author and a reason.
- **A CI gate.** `qms check` runs eleven structural rules plus a load check on every push. A
  broken trace fails the build, with GitHub annotations on the offending files.
- **Reports generated, not written.** The matrix and the report come from the records, so they
  cannot disagree with them.
- **Staleness from history.** Rule R007 compares when a requirement last changed (from git) with
  when its tests last ran, and flags verification that predates the change.

## Demo

Every block below is pasted from a real run in this repository on 2026-12-01 (qms 0.1.0).

The valid example passes:

```console
$ uv run qms check examples/halcyon-1
ok: 40 record(s), no findings
```

The broken copy has one deliberate error per rule, and exits 1:

```console
$ uv run qms check examples/halcyon-1-broken
examples/halcyon-1-broken/user_needs/UN-099.yaml: R000 error: UN-099 is not a valid user_need: source: Field required
examples/halcyon-1-broken/design_reviews/DR-2.yaml: R001 error: file name 'DR-2.yaml' does not match id DR-002
examples/halcyon-1-broken/design_reviews/DR-001.yaml: R002 error: DR-001.items_reviewed references REQ-099, which does not exist
examples/halcyon-1-broken/user_needs/UN-004.yaml: R003 error: UN-004 has no requirement deriving from it
examples/halcyon-1-broken/requirements/REQ-008.yaml: R004 error: REQ-008 has no test verifying it
examples/halcyon-1-broken/risk_controls/RC-005.yaml: R005 error: RC-005 is not implemented by any requirement
examples/halcyon-1-broken/tests/TST-006.yaml: R006 error: TST-006 latest result RES-007 (2026-12-01) is fail
examples/halcyon-1-broken/requirements/REQ-004.yaml: R007 error: REQ-004 changed on 2026-12-01, after its latest test results (TST-005 on 2026-01-15); verify it again
examples/halcyon-1-broken/hazards/HAZ-002.yaml: R008 error: HAZ-002 residual risk 10 is above the acceptability threshold 6 and has no benefit_risk_justification
examples/halcyon-1-broken/requirements/REQ-003.yaml: R009 error: REQ-003 is software class C but has no integration-level test
examples/halcyon-1-broken/soup/SOUP-002.yaml: R010 error: SOUP-002 (fictional-crc 1.0.4) anomaly list not reviewed
examples/halcyon-1-broken/soup/SOUP-003.yaml: R011 error: SOUP-003 is an orphan: nothing references it and it references nothing
12 error(s), 0 warning(s) in 44 record(s)
$ echo $?
1
```

The matrix of the broken copy shows its gaps as **MISSING** (an excerpt: the coverage table and
both traces; the full output also has a short legend):

```console
$ uv run qms matrix examples/halcyon-1-broken
```

| Check | Covered | Total |
|---|---|---|
| user needs with a requirement | 3 | 4 |
| requirements that trace to a user need | 8 | 8 |
| requirements with a test | 7 | 8 |
| tests whose latest result passes | 8 | 9 |
| hazards with a risk control | 3 | 3 |
| risk controls that control a hazard | 5 | 5 |
| risk controls implemented by a requirement | 4 | 5 |

Cells marked MISSING: 6.

| User need | Requirement | Via | Test | Level | Latest result | Outcome |
|---|---|---|---|---|---|---|
| UN-001 | REQ-001 |  | TST-001 | system | RES-002 | pass |
| UN-001 | REQ-002 |  | TST-002 | system | RES-003 | pass |
| UN-001 | REQ-006 | REQ-001 | TST-007 | unit | RES-008 | pass |
| UN-001 | REQ-006 | REQ-001 | TST-009 | validation | RES-010 | pass |
| UN-002 | REQ-003 |  | TST-004 | system | RES-005 | pass |
| UN-002 | REQ-004 |  | TST-005 | system | RES-006 | pass |
| UN-003 | REQ-005 |  | TST-006 | system | RES-007 | fail |
| UN-003 | REQ-007 |  | TST-008 | system | RES-009 | pass |
| UN-003 | REQ-008 |  | **MISSING** |  | **MISSING** |  |
| UN-004 | **MISSING** |  | **MISSING** |  | **MISSING** |  |

| Hazard | Initial risk | Risk control | Residual risk | Requirement |
|---|---|---|---|---|
| HAZ-001 | 12 | RC-001 | 4 | REQ-003 |
| HAZ-001 | 12 | RC-002 | 4 | REQ-004 |
| HAZ-002 | 15 | RC-003 | 10 | REQ-006 |
| HAZ-003 | 6 | RC-004 | 6 | REQ-007 |
| HAZ-003 | 6 | RC-005 | 6 | **MISSING** |

`qms matrix --format csv` gives the same rows as one CSV with a `trace` column (`design` or
`risk`).

The report bundles the facts, rule results, open items, matrix, risk grids, SOUP list and design
reviews. Its first lines for the valid example:

```console
$ uv run qms report examples/halcyon-1 | head -n 17
---
generated_by: qms-as-code 0.1.0 (qms report)
---

# Design history report: halcyon-1

Generated by `qms report` from the records in this project. It shows how the records link and what the checks found. It is not regulatory advice and it does not certify compliance with any standard.

| Field | Value |
|---|---|
| Project | `halcyon-1` |
| qms version | 0.1.0 |
| Records commit | `8620ae331213b316fbb7d89978fb47e6ac5563e4` (last commit that changed the project folder) |
| Records loaded | 40 |
| Acceptability threshold | 6 |
| Staleness source (R007) | git |
| Check result | pass: no findings |
```

For the broken copy, its open items section lists every rule error:

```console
$ uv run qms report examples/halcyon-1-broken
...
## Open items

Every rule error, then every open action recorded in a design review.

| Source | Record | Item |
|---|---|---|
| R000 | UN-099 | UN-099 is not a valid user_need: source: Field required |
| R001 | DR-002 | file name 'DR-2.yaml' does not match id DR-002 |
| R002 | DR-001 | DR-001.items_reviewed references REQ-099, which does not exist |
| R003 | UN-004 | UN-004 has no requirement deriving from it |
| R004 | REQ-008 | REQ-008 has no test verifying it |
| R005 | RC-005 | RC-005 is not implemented by any requirement |
| R006 | TST-006 | TST-006 latest result RES-007 (2026-12-01) is fail |
| R007 | REQ-004 | REQ-004 changed on 2026-12-01, after its latest test results (TST-005 on 2026-01-15); verify it again |
| R008 | HAZ-002 | HAZ-002 residual risk 10 is above the acceptability threshold 6 and has no benefit_risk_justification |
| R009 | REQ-003 | REQ-003 is software class C but has no integration-level test |
| R010 | SOUP-002 | SOUP-002 (fictional-crc 1.0.4) anomaly list not reviewed |
| R011 | SOUP-003 | SOUP-003 is an orphan: nothing references it and it references nothing |
...
```

The whole report for the valid example is checked in at
[`docs/examples/halcyon-1-report.md`](docs/examples/halcyon-1-report.md). A test fails when it
is out of date; regenerate it with:

```
uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md
```

## Install

qms-as-code needs Python 3.13 and [uv](https://docs.astral.sh/uv/). It is not on PyPI. From a
clone:

```
uv sync
uv run qms --help
```

To use it on your own records without a clone, install the tool from the repository URL
(replace `<owner>`):

```
uv tool install git+https://github.com/<owner>/qms-as-code
```

## Usage

A project is a folder with an optional `qms.toml` and one YAML file per record below it. The id
prefix gives the kind (`UN-`, `REQ-`, `HAZ-`, `RC-`, `TST-`, `RES-`, `SOUP-`, `DR-`). See
[`docs/concepts.md`](docs/concepts.md) for the model and [`docs/rules.md`](docs/rules.md) for
each rule.

| Command | What it does |
|---|---|
| `qms check [PATH] [--format text\|json\|github]` | Run every rule. Exit 1 on any error. `github` prints workflow annotations. |
| `qms new KIND [PATH]` | Write the next record of a kind with the next free id. |
| `qms matrix [PATH] [--format markdown\|csv] [--out FILE]` | Traceability matrix, UN -> REQ -> TST -> RES and HAZ -> RC -> REQ. Gaps read `MISSING`. |
| `qms risk [PATH] [--out FILE]` | Initial and residual risk on 5x5 severity by probability grids, plus a hazard table. |
| `qms graph [PATH] [--out FILE]` | The trace graph as Graphviz DOT. Render it with `dot -Tsvg`. |
| `qms report [PATH] [--out FILE] [--as-of YYYY-MM-DD]` | The design-history-style Markdown bundle. |

The report commands exit 0 even when the records have gaps: they document the state, and
`qms check` is the gate. Their output is sorted and carries no timestamp; `--as-of` adds a date
you choose.

`qms.toml`:

```toml
[risk]
acceptability_threshold = 6   # default 6; residual risk above this needs a justification

[staleness]
source = "git"                # "git" (default), "mtime" or "off"
```

`[staleness] source` sets where R007 reads a record's last change: `git` uses the last commit
that touched the file (and the file time for uncommitted files), `mtime` uses the file time
only, and `off` disables R007. **With `git`, CI must check out full history (`fetch-depth: 0`).**
A shallow clone gives every file the time of the newest commit, which makes every verified
record look stale.

## Rules

The R001 to R011 summaries are the ones registered in `src/qms/rules.py` (printed from `RULES`);
R000 is the loader's own check. Every rule is an error. Details, the reference table and known blind spots are in
[`docs/rules.md`](docs/rules.md).

| Rule | Checks that |
|---|---|
| R000 | every file loads as a valid record (schema, safe YAML, no duplicate keys) |
| R001 | every record id is unique and its file name matches its id |
| R002 | every reference resolves to an existing record of the right kind |
| R003 | every user_need has at least one requirement deriving from it |
| R004 | every requirement has at least one test verifying it |
| R005 | every hazard has a risk control; every risk control controls a hazard and is implemented by a requirement |
| R006 | every test has a latest result, and that result passes |
| R007 | a requirement or control whose verifying tests' latest results all predate its last change is stale |
| R008 | residual risk does not exceed initial risk; residual risk above the acceptability threshold has a benefit-risk justification |
| R009 | a software_class C requirement has a system-level and an integration-level test |
| R010 | every soup item has its anomaly list reviewed |
| R011 | no cycles in derivation and no orphan records |

## How it maps to the standards

Opinion, in general terms. The record kinds follow the structure that three standards describe.
This section names clause topics only; it does not reproduce any standard's text, and a mapping
like this is not a substitute for reading the standards or for a qualified reviewer.

| Standard (topic) | Records and checks here |
|---|---|
| ISO 13485, design and development inputs | user needs and requirements; R003 (every need has a requirement) |
| ISO 13485, design and development outputs and verification | tests and results against requirements; R004, R006, R009 |
| ISO 13485, design and development validation | tests at level `validation` against user-facing requirements |
| ISO 13485, design and development review | design review records (`DR-`), with items reviewed and open actions |
| ISO 13485, control of design and development changes | git history; R007 flags verification older than the last change |
| ISO 13485, design and development file | the repository itself and the `qms report` bundle |
| ISO 14971, risk analysis and risk evaluation | hazards with severity, probability and initial risk |
| ISO 14971, risk control and residual risk evaluation | risk controls, their implementing requirements and residual risk; R005, R008 |
| ISO 14971, benefit-risk analysis | `benefit_risk_justification` on a hazard whose residual risk is above the threshold; R008 |
| IEC 62304, software safety classification | `software_class` A, B or C on requirements; R009 for class C |
| IEC 62304, software requirements, integration and system testing | requirements of kind `software`; tests at `unit`, `integration` and `system` level |
| IEC 62304, SOUP and its known anomalies | SOUP records and R010 |
| IEC 62304, configuration and change control | git, and the records commit printed in the report |

## Limitations

- **Not regulatory advice, and no certification.** Passing `qms check` means the records are
  structurally linked. It says nothing about whether the requirements are right, the risk
  estimates are sound, the tests are adequate or the device is safe. It does not make anything
  compliant with ISO 13485, ISO 14971, IEC 62304 or any regulation, and a report from this tool
  is not a regulatory submission.
- It models the structure only. Severity and probability scales, the acceptability threshold and
  what counts as a justification are yours to define in your own procedures.
- Some deletions are invisible to the checker (a SOUP item, a design review, an older result);
  see "What the checker cannot see" in [`docs/rules.md`](docs/rules.md).
- R007 is only as good as its change times. With `source = "git"`, a shallow clone, a squash or
  a rebase that changes commit dates changes what is stale. `mtime` is unreliable after a fresh
  checkout. `off` turns the rule off.
- The report's "Records commit" is the last commit that changed the project folder. Regenerate a
  checked-in report after committing record changes, not before.
- No electronic signatures, approvals, access control or audit trail beyond what git and your
  forge provide.

## GitHub Actions

Copy into `.github/workflows/qms.yml` and set `records/` to your project folder:

```yaml
name: qms
on: [push, pull_request]
permissions:
  contents: read
jobs:
  qms:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0  # R007 reads commit times; a shallow clone makes every record stale
      - uses: astral-sh/setup-uv@v5
      - run: uv tool install git+https://github.com/<owner>/qms-as-code
      - run: qms check records --format github
      - if: always()
        run: qms report records --out qms-report.md
      - if: always()
        uses: actions/upload-artifact@v4
        with:
          name: qms-report
          path: qms-report.md
```

## Development

```
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest --cov
```

Snapshot tests for the report commands compare against `tests/snapshots/`; after an intended
change to an output, regenerate them with `QMS_UPDATE_SNAPSHOTS=1 uv run pytest
tests/test_reports.py` and review the diff. The design is in [`docs/DESIGN.md`](docs/DESIGN.md);
working rules for humans and agents are in [`AGENTS.md`](AGENTS.md).

MIT licence; see [`LICENSE`](LICENSE).

---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
