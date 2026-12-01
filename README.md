# qms-as-code

Medical-device quality-system records (user needs, requirements, hazards, risk controls, tests,
results, SOUP and design reviews) kept as plain YAML files in git, one record per file, and
checked by a small CLI. A change that leaves a requirement without a test, a hazard without a
risk control, or a test whose latest result failed makes `qms check` exit 1, so a pull request
that breaks traceability fails CI the way a type error would. The same records produce a
traceability matrix, a risk matrix, a Graphviz graph and a design and development file, all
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
- **A CI gate.** `qms check` runs sixteen structural rules (fifteen errors and one warning) plus
  a load check on every push. A broken trace fails the build, with GitHub annotations on the
  offending files.
- **Reports generated, not written.** The matrix and the report come from the records, so they
  cannot disagree with them.
- **Staleness from history.** Rule R007 compares when a record last changed (the author time of
  its last git commit) with when its tests last ran, and flags verification that predates the
  change.

## Demo

Every block below is pasted from a real run in this repository on 2026-12-01 (qms 0.1.0).

The valid example passes. Files that are not records are named, so nothing is skipped silently:

```console
$ uv run qms check examples/halcyon-1
skipped 1 file(s) that are not records: examples/halcyon-1/README.md
ok: 44 record(s), no findings
```

The broken copy has one deliberate finding per rule, and exits 1:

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
examples/halcyon-1-broken/results/RES-022.yaml: R012 error: RES-022 is dated 2099-01-01, more than one day after the date of the check (UTC); a result records a run that has happened
examples/halcyon-1-broken/requirements/REQ-009.yaml: R013 error: REQ-009 does not trace to a user need: no chain of derives_from reaches one
examples/halcyon-1-broken/risk_controls/RC-006.yaml: R014 error: RC-006 is not verified: no test verifies it and no requirement that implements it has a test
examples/halcyon-1-broken/user_needs/UN-003.yaml: R015 error: UN-003 has no validation-level test that names it in verifies
examples/halcyon-1-broken/tests/TST-021.yaml: R016 warning: TST-021.protocol_ref is still a placeholder ('TODO the protocol for the event log test'); fill it in
skipped 1 file(s) that are not records: examples/halcyon-1-broken/README.md
16 error(s), 1 warning(s) in 53 record(s)
$ echo $?
1
```

R016 is a warning: on its own it does not fail `qms check`, but `qms check --strict` does.

The matrix of the broken copy shows its gaps as **MISSING** (an excerpt: the coverage table and
both traces; the full output also has a short legend):

```console
$ uv run qms matrix examples/halcyon-1-broken
```

| Check | Covered | Total |
|---|---|---|
| user needs with a requirement | 3 | 4 |
| user needs with a validation-level test | 3 | 4 |
| requirements that trace to a user need | 8 | 9 |
| requirements with a test | 8 | 9 |
| tests whose latest result passes | 11 | 12 |
| hazards with a risk control | 3 | 3 |
| risk controls that control a hazard | 6 | 6 |
| risk controls implemented by a requirement | 5 | 6 |
| risk controls verified, directly or through a requirement | 5 | 6 |

Cells marked MISSING: 7.

| User need | Requirement | Via | Test | Level | Latest result | Outcome |
|---|---|---|---|---|---|---|
| UN-001 | REQ-001 |  | TST-001 | system | RES-022 | pass |
| UN-001 | REQ-002 |  | TST-002 | system | RES-003 | pass |
| UN-001 | REQ-006 | REQ-001 | TST-007 | unit | RES-008 | pass |
| UN-001 | REQ-006 | REQ-001 | TST-009 | validation | RES-010 | pass |
| UN-002 | REQ-003 |  | TST-004 | system | RES-005 | pass |
| UN-002 | REQ-004 |  | TST-005 | system | RES-006 | pass |
| UN-003 | REQ-005 |  | TST-006 | system | RES-007 | fail |
| UN-003 | REQ-007 |  | TST-008 | system | RES-009 | pass |
| UN-003 | REQ-008 |  | **MISSING** |  | **MISSING** |  |
| UN-004 | **MISSING** |  | **MISSING** |  | **MISSING** |  |
| **MISSING** | REQ-009 |  | TST-021 | system | RES-021 | pass |

| Hazard | Initial risk | Risk control | Residual risk | Requirement |
|---|---|---|---|---|
| HAZ-001 | 12 | RC-001 | 4 | REQ-003 |
| HAZ-001 | 12 | RC-002 | 4 | REQ-004 |
| HAZ-001 | 12 | RC-006 | 8 | REQ-008 |
| HAZ-002 | 15 | RC-003 | 10 | REQ-006 |
| HAZ-003 | 6 | RC-004 | 6 | REQ-007 |
| HAZ-003 | 6 | RC-005 | 6 | **MISSING** |

`qms matrix --format csv` gives the same rows as one CSV with a `trace` column (`design` or
`risk`). Validation tests of user needs are counted in the coverage table; the design trace
rows show the tests of requirements.

The report is a design and development file: the facts, rule results, open items, matrix, risk
grids, SOUP list and design reviews. Its first lines for the valid example:

```console
$ uv run qms report examples/halcyon-1 | head -n 17
---
generated_by: qms-as-code 0.1.0 (qms report)
---

# Design and development file: halcyon-1

Generated by `qms report` from the records in this project. It shows how the records link and what the checks found. It is not regulatory advice and it does not certify compliance with any standard.

| Field | Value |
|---|---|
| Project | `halcyon-1` |
| qms version | 0.1.0 |
| Records tree | `0ed5b916c57dbbad39007333bae3eb072034f402` (git tree id of the project folder's files; `git rev-parse <commit>:<folder>` prints the same id for a commit that holds them) |
| Records loaded | 44 |
| Acceptability threshold | 6 |
| Staleness source (R007) | git |
| Check result | pass: no findings |
```

For the broken copy, its open items section lists every rule error (warnings appear in the
findings table, not here):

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
| R012 | RES-022 | RES-022 is dated 2099-01-01, more than one day after the date of the check (UTC); a result records a run that has happened |
| R013 | REQ-009 | REQ-009 does not trace to a user need: no chain of derives_from reaches one |
| R014 | RC-006 | RC-006 is not verified: no test verifies it and no requirement that implements it has a test |
| R015 | UN-003 | UN-003 has no validation-level test that names it in verifies |
...
```

The whole report for the valid example is checked in at
[`docs/examples/halcyon-1-report.md`](docs/examples/halcyon-1-report.md). A test fails when it
is out of date; regenerate it with:

```
uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md
```

The report names the *records tree*: the git tree id of the project folder's files, computed
from their content without writing to the repository. Once the files are committed,
`git rev-parse <commit>:<folder>` prints the same id, so a reader can tell which records a report
describes, and the report can be regenerated and committed in the same commit as the records. A
squash or a rebase does not change it. In a shallow clone the freshness test skips (R007 cannot
read real change times there) and says so.

## Install

qms-as-code needs Python 3.13 and [uv](https://docs.astral.sh/uv/). It is not on PyPI. From a
clone:

```
uv sync
uv run qms --help
```

To use it on your own records without a clone, install the tool from the repository URL:

```
uv tool install git+https://github.com/matt-rachlin/qms-as-code
```

## Usage

A project is a folder with an optional `qms.toml` and one YAML file per record below it. The id
prefix gives the kind (`UN-`, `REQ-`, `HAZ-`, `RC-`, `TST-`, `RES-`, `SOUP-`, `DR-`). See
[`docs/concepts.md`](docs/concepts.md) for the model and [`docs/rules.md`](docs/rules.md) for
each rule.

| Command | What it does |
|---|---|
| `qms check [PATH] [--format text\|json\|github] [--strict]` | Run every rule. Exit 1 on any error, or on any warning with `--strict`; exit 2 if qms cannot run. `github` prints workflow annotations. |
| `qms new KIND [PATH]` | Write the next record of a kind with the next free id. Its `TODO` placeholders fail R016 (a warning) and at least one error rule until they are filled in. |
| `qms matrix [PATH] [--format markdown\|csv] [--out FILE]` | Traceability matrix, UN -> REQ -> TST -> RES and HAZ -> RC -> REQ. Gaps read `MISSING`. |
| `qms risk [PATH] [--out FILE]` | Initial and residual risk on 5x5 severity by probability grids, plus a hazard table. |
| `qms graph [PATH] [--out FILE]` | The trace graph as Graphviz DOT. Render it with `dot -Tsvg`. |
| `qms report [PATH] [--out FILE] [--as-of YYYY-MM-DD]` | The design and development file as one Markdown bundle. |

The report commands exit 0 even when the records have gaps: they document the state, and
`qms check` is the gate. Their output is sorted and carries no timestamp; `--as-of` adds a date
you choose. Any command exits 2 with one line on stderr (and an error annotation under
`--format github`) if qms itself fails, so a crash is never mistaken for a failed check.

Record files end in `.yaml` or `.yml` in any letter case. A folder with no record files is an
error, a record file that is a symbolic link is refused, and hidden files and folders are
skipped. Every other file is named as skipped.

`qms.toml` (an unknown table or key is an R000 error):

```toml
[risk]
acceptability_threshold = 6   # default 6; residual risk above this needs a justification

[staleness]
source = "git"                # "git" (default), "mtime" or "off"
```

`[staleness] source` sets where R007 reads a record's last change: `git` uses the author time of
the last commit that touched the file (and the file time for uncommitted files), `mtime` uses
the file time only, and `off` disables R007. Days are compared in UTC. **With `git`, CI must
check out full history (`fetch-depth: 0`).** A shallow clone gives every file the time of the
newest commit, which makes every verified record look stale; `qms check` warns when it sees one.

## Rules

The R001 to R016 summaries are the ones registered in `src/qms/rules.py` (printed from `RULES`);
R000 is the loader's own check. Every rule is an error except R016, a warning. Details, the
reference table and known blind spots are in [`docs/rules.md`](docs/rules.md).

| Rule | Checks that |
|---|---|
| R000 | every file loads as a valid record (schema, strict types, safe YAML, no duplicate or unhashable keys, a valid `qms.toml`, at least one record file) |
| R001 | every record id is unique and its file name matches its id |
| R002 | every reference resolves to an existing record of the right kind |
| R003 | every user_need has at least one requirement deriving from it |
| R004 | every requirement has at least one test verifying it |
| R005 | every hazard has a risk control; every risk control controls a hazard and is implemented by a requirement |
| R006 | every test has a latest result, and that result passes |
| R007 | a user need, requirement or control whose verifying tests' latest results all predate its last change is stale (a control counts the tests of the requirements that implement it) |
| R008 | residual risk does not exceed initial risk; residual risk above the acceptability threshold has a benefit-risk justification |
| R009 | a software_class C requirement has a system-level and an integration-level test |
| R010 | every soup item has its anomaly list reviewed |
| R011 | no cycles in derivation and no orphan records |
| R012 | no result is dated after the day of the check (one day of slack) |
| R013 | every requirement traces to a user need through derives_from |
| R014 | every risk control is verified by a test, directly or through a requirement that implements it |
| R015 | every user need is verified by at least one validation-level test |
| R016 | no field still holds a TODO placeholder from qms new (warning) |

## How it maps to the standards

Opinion, in general terms. The record kinds follow the structure that three standards describe.
This section names clause topics only; it does not reproduce any standard's text, and a mapping
like this is not a substitute for reading the standards or for a qualified reviewer.

| Standard (topic) | Records and checks here |
|---|---|
| ISO 13485, design and development inputs | user needs and requirements; R003 (every need has a requirement), R013 (every requirement traces to a need) |
| ISO 13485, design and development outputs and verification | tests and results against requirements and risk controls; R004, R006, R009, R012, R014 |
| ISO 13485, design and development validation | tests at level `validation` that verify user needs directly; R015 (every need has one), R002 (only validation tests may verify a need) |
| ISO 13485, design and development review | design review records (`DR-`), with items reviewed and open actions |
| ISO 13485, control of design and development changes | git history; R007 flags verification older than the last change to a need, requirement or control |
| ISO 13485, design and development file | the repository itself and the `qms report` bundle |
| ISO 14971, risk analysis and risk evaluation | hazards with severity, probability and initial risk |
| ISO 14971, risk control and residual risk evaluation | risk controls, their implementing requirements, their verification and residual risk; R005, R008, R014 |
| ISO 14971, benefit-risk analysis | `benefit_risk_justification` on a hazard whose residual risk is above the threshold; R008 |
| IEC 62304, software safety classification | `software_class` A, B or C on requirements; R009 for class C |
| IEC 62304, software requirements, integration and system testing | requirements of kind `software`; tests at `unit`, `integration` and `system` level |
| IEC 62304, SOUP and its known anomalies | SOUP records and R010 |
| IEC 62304, configuration and change control | git, and the records tree id printed in the report |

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
- Risk acceptability is one scalar threshold on severity times probability. It does not model a
  risk matrix with regions, separate limits per severity, or "as low as reasonably practicable"
  arguments. A hazard's residual risk is the lowest residual risk among its controls; controls
  are not combined, and a control's kind (inherent, protective, information) is not weighed, so
  an information-only control counts the same as an inherent design measure.
- R009 asks only class C requirements for system and integration tests. It is a deliberate
  simplification, not a statement of what IEC 62304 requires for any class.
- R007 is only as good as its change times. With `source = "git"` it reads the author time of
  the last commit, which a rebase, a cherry-pick or a rebase-merge keeps. A squash made with
  `git merge --squash` gets a new author time, so the records it touched look changed on the
  merge day and tests run before that day no longer count (whether a forge's squash button
  keeps an older author date depends on the forge; check yours). `git commit
  --amend` keeps the original author time, and a change authored before a test run but merged
  after it is not flagged. Choose rebase-merge or merge commits if you rely on R007, and record
  results after the change lands. A shallow clone makes every record look changed; `mtime` is
  unreliable after a fresh checkout; `off` turns the rule off. Days are UTC days.
- R012 compares result dates with the date of the check in UTC, with one day of slack.
- No electronic signatures, approvals, access control or audit trail beyond what git and your
  forge provide.

## GitHub Actions

Copy into `.github/workflows/qms.yml` and set `records/` to your project folder. R007 reads the
author time of each record's last commit, so merge pull requests with merge commits or
rebase-merge; a squash can give every record it touches a new change time (see
[Limitations](#limitations)).

```yaml
name: qms
on: [push, pull_request]
permissions:
  contents: read
jobs:
  qms:
    runs-on: ubuntu-latest
    steps:
      # Pinned to full commit SHAs read from each action's release page on 2026-12-01.
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          # R007 reads commit author times; a shallow clone makes every record look stale.
          fetch-depth: 0
      - uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d # v10.4.0
        with:
          version: "0.11.21"
      - run: uv tool install git+https://github.com/matt-rachlin/qms-as-code
      # --strict also fails on warnings, such as a TODO left by qms new.
      - run: qms check records --format github --strict
      - if: always()
        run: qms report records --out qms-report.md
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: qms-report
          path: qms-report.md
```

## Development

```
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest --cov   # fails below 95 percent coverage
```

Snapshot tests for the report commands compare against `tests/snapshots/`; after an intended
change to an output, regenerate them with `QMS_UPDATE_SNAPSHOTS=1 uv run pytest
tests/test_reports.py` and review the diff. The design record is [`docs/DESIGN.md`](docs/DESIGN.md);
working rules for humans and agents are in [`AGENTS.md`](AGENTS.md).

MIT licence; see [`LICENSE`](LICENSE).

---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
