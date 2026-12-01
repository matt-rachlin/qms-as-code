---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
---
# Concepts

How qms-as-code models design-control records, and what each report shows. Not regulatory
advice; the model follows the general structure of design controls, risk management and the
software lifecycle, and certifies nothing. Statements about the tool's behaviour are backed by
the code and tests named in each section; statements about why are labelled as opinion.

## Records

A project is a folder of YAML files, one record per file, named by its id. The id prefix gives
the kind. Fields are checked by the pydantic models in `src/qms/models.py`; an unknown field, a
missing field or an out-of-range value is a load error (R000).

| Kind | Prefix | What it is | Points at |
|---|---|---|---|
| user need | `UN-` | What a user needs from the device, and where that came from. | nothing |
| requirement | `REQ-` | A testable statement the design must meet. `kind` is functional, performance, safety or software; `software_class` is A, B or C, and required when `kind` is software. | the user needs or requirements it derives from |
| hazard | `HAZ-` | A hazardous situation and the harm it can lead to, with severity and probability on 1 to 5 scales. | its risk controls |
| risk control | `RC-` | A measure that reduces a hazard's risk, with the residual severity and probability after the measure. | the requirements that implement it |
| test | `TST-` | A verification or validation activity at a level: unit, integration, system or validation. | the requirements and risk controls it verifies; a validation-level test may also name user needs |
| result | `RES-` | One run of a test: outcome, date, who, evidence, software version. | its test |
| SOUP | `SOUP-` | Software of unknown provenance the device uses, and whether its known-anomaly list was reviewed. | the hazards it can contribute to |
| design review | `DR-` | A review meeting: phase, date, attendees, items reviewed, open actions. | anything |

A reference always lives on the record that "knows" about the other: a requirement names its
parents, a test names what it verifies, a result names its test. Rule R002 checks every
reference resolves to a record of an allowed kind.

## The two traces

**Design trace.** User need, then the requirements that derive from it (possibly through other
requirements), then the tests that verify each requirement, then each test's latest result.
Every requirement must reach a user need this way (R013). Opinion: this is the question an
auditor asks first, "show me how this need was met and how you know".

**Validation.** Verification shows the requirements are met; validation shows the user needs
are. A test of level `validation` may name user needs in `verifies`, and every user need needs
at least one such test (R015). No other level may verify a user need (R002). The matrix counts
validated user needs in its coverage table.

**Risk trace.** Hazard, then its risk controls, then the requirements that implement each control.
A risk control is verified by a test that names it, or by a test of a requirement that
implements it; every control must be verified one way or the other (R014).

`qms matrix` prints both traces as tables, one row per chain. When a link is absent the cell
reads `MISSING`, so a gap shows as a word rather than an empty cell. A reference to a record that
does not exist reads `<id> (not found)`. A requirement that derives from another requirement
shows the chain in the *Via* column; where several chains reach the same user need the shortest
is shown (the first in sort order on a tie), and derivation cycles are cut (R011 reports them).
The chains come from one breadth-first search down from each user need, so a chain thousands of
requirements deep or a wide diamond of derivations stays fast (`tests/test_scale.py`). Rows are sorted. See
`src/qms/matrix.py` and `tests/test_reports.py`.

## Latest result

A test's latest result is the one with the latest `date`; on the same day, the one with the
highest id number. Earlier results stay in the record set as history. R006 requires the latest
one to pass, and the matrix shows only the latest. (`RefGraph.latest_result` in
`src/qms/graph.py`.)

## Risk

Risk is severity times probability, so 1 to 25. A hazard's *initial* risk uses its own severity
and probability. Each risk control carries a *residual* severity and probability. The hazard's
residual risk is the **lowest residual risk among its risk controls**, the convention rule R008
uses. Opinion: this treats each control as one complete option and does not combine controls;
if your process combines them, record the combined estimate on one control. A control's kind
(inherent, protective, information) is recorded but not weighed, and acceptability is one
number on the 1 to 25 scale rather than regions of a risk matrix.

`qms risk` places each hazard on two 5x5 grids, severity from 5 at the top to 1, probability
from 1 to 5 across. On the residual grid a hazard sits at the residual severity and probability
of the control that gives its lowest residual risk; on a tie, the lower residual severity wins,
then the lower control id. A hazard with no risk control is not placed on the residual grid and
is listed under it. Cells whose risk is above the `acceptability_threshold` in `qms.toml` are in
bold. Residual risk above the threshold needs a `benefit_risk_justification` on the hazard
(R008), and no control may have a residual risk above the hazard's initial risk (R008). See
`src/qms/risk.py`.

## Staleness

Verification goes stale when the thing verified changes after the test ran. R007 compares the
last change of each user need, requirement and risk control with the dates of the latest
results of the tests that verify it (for a control, including the tests of the requirements
that implement it); if every one of those results is from an earlier UTC day, the record is
stale.

The last change comes from `[staleness] source` in `qms.toml`:

| `source` | Last change |
|---|---|
| `git` (default) | The author time of the last commit that touched the file. Files with uncommitted changes, untracked files and projects outside git use the file time. |
| `mtime` | The file time, always. |
| `off` | None; R007 reports nothing. |

With `git`, a shallow clone reports the newest commit for every file, so CI must fetch full
history (`fetch-depth: 0` on `actions/checkout`). With `mtime`, a fresh checkout sets every file
time to the checkout time, so `mtime` suits a working copy, not CI. Author time is used because
a rebase keeps it while rewriting the committer time; a squash made with `git merge --squash`, by
contrast, gives the squashed records a new author time (see R007 in `docs/rules.md`). Tests:
`tests/test_staleness.py` and `tests/test_changetimes.py`.

Results cannot be dated in the future: R012 allows at most one day after the date of the check
(UTC).

## Software safety class

A requirement may carry `software_class` A, B or C, and must when its `kind` is software. R009
asks a class C requirement for at least one integration-level and one system-level test.
Opinion: this is a deliberate simplification and a floor, not a full software lifecycle; it
asks nothing of class A or B, and unit-level verification and the rest of the lifecycle
activities are left to your process.

## SOUP

Each SOUP item records its name, version, the hazards it can contribute to, and whether its
published anomaly list was reviewed. R010 requires the review. The report lists every item.

## Determinism

Every report sorts its rows and carries no timestamp, so two runs over the same records produce
the same bytes (checked by `test_output_is_deterministic` in `tests/test_reports.py`). The only
date in `qms report` is the one you pass with `--as-of`. The report names the *records tree*:
the git tree id of the project folder's files, computed in a temporary index and object store
so the repository is not touched. It depends only on the files' content, so it is the same
before and after they are committed (`git rev-parse <commit>:<folder>` prints it), the report can
be committed together with the records, and a squash or rebase does not change it. A report
kept outside the project folder does not change the id either.

The example report in `docs/examples/halcyon-1-report.md` is regenerated with:

```
uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md
```

and `tests/test_report_cli.py` fails when it no longer matches. In a shallow clone that test
skips and says why: R007 cannot read real change times there.

## The graph

`qms graph` prints Graphviz DOT: one node per record, grouped by kind and sorted by id, and one
edge per reference, from the record holding the reference to the record it names, labelled with
the field. Failed or blocked results are red. A reference to a missing record becomes a dashed
red node. Render it with `qms graph examples/halcyon-1 | dot -Tsvg -o trace.svg` (Graphviz is
not a dependency of this package).
