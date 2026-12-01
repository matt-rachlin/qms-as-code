---
generated_by: Claude Opus 5.5 (claude-opus-5-5)
---
# Rules

`qms check` runs every rule below over a project folder. It exits 1 if any finding has severity
`error` (or, with `--strict`, any finding at all), and 2 if it cannot run (a usage error or an
internal error). Every rule is an `error` except R016, a `warning`. The rules check the
structure of the records; passing them is not evidence of regulatory compliance, and this is
not regulatory advice.

Each rule is one function in `src/qms/rules.py`, registered with its id, severity and summary.
Each has a passing fixture (`tests/fixtures/minimal/`) and at least one failing fixture in
`tests/test_rules.py`; `examples/halcyon-1-broken/` breaks each rule exactly once.

## Project layout

A project is a folder with an optional `qms.toml` and one or more `.yaml` or `.yml` files (any
letter case) below it, one record per file. Hidden files and folders are skipped; any other
file is listed as skipped in the output of `qms check`. The record's kind comes from its id
prefix: `UN-`, `REQ-`, `HAZ-`, `RC-`, `TST-`, `RES-`, `SOUP-`, `DR-`, followed by three or more
digits. `qms new <kind>` writes the next free id into the folder where that kind already lives.

```toml
[risk]
acceptability_threshold = 6   # default 6; residual risk above this needs a justification

[staleness]
source = "git"                # "git" (default), "mtime" or "off"; where R007 reads change times
```

Risk is severity times probability, each on a 1 to 5 scale, so 1 to 25.

## R000 records load

Not a rule from the design list, but reported the same way: a file that is not valid YAML, that
repeats a key or uses an unhashable key (a list or a mapping as a key), that has no `id`, whose
id has no known prefix or has digits other than ASCII `0` to `9`, or whose fields do not match
the schema for its kind (missing field, unknown field, value out of range). Types are strict:
`4.0`, `true` or `"4"` is not a severity, and `yes` or `1` is not `anomaly_list_reviewed`. A
requirement of kind `software` must carry `software_class`. YAML is read with a safe loader
only. A record that fails to load is left out of every other rule.

Also R000: a `qms.toml` that does not parse, or that has an unknown table, an unknown key or a
mistyped value; a record file that is a symbolic link (refused, not followed); and a project
folder with no record files at all.

## R001 ids are unique and match file names

Two files with the same `id`, or a file whose name (without extension) is not its `id`.

## R002 references resolve

Every reference names an existing record of an allowed kind:

| Field | May reference |
|---|---|
| `requirement.derives_from` | user_need, requirement |
| `hazard.controls` | risk_control |
| `risk_control.implemented_by` | requirement |
| `test.verifies` | requirement, risk_control, user_need (validation-level tests only) |
| `result.test` | test |
| `soup.hazards` | hazard |
| `design_review.items_reviewed` | any kind |

## R003 user needs have requirements

Each user need has at least one requirement whose `derives_from` names it.

## R004 requirements have tests

Each requirement is named in at least one test's `verifies`.

## R005 hazards and risk controls are linked

Each hazard lists at least one existing risk control. Each risk control is implemented by at
least one existing requirement, and is listed by at least one hazard.

## R006 latest results pass

Each test has at least one result, and its latest result (latest `date`, then highest id number
on the same day) has outcome `pass`.

## R007 verification is not stale

For each user need, requirement and risk control that has test results: if the latest result of every test
that verifies it is dated before the day the record last changed, it is stale. A risk control's
tests are the ones that verify it directly and the ones that verify a requirement implementing
it (the same set R014 uses), so a changed control goes stale even when it is verified only
through its requirement. Days are UTC days. The change time is
set by `[staleness] source` in `qms.toml`:

| `source` | Change time used |
|---|---|
| `git` (default) | The author time of the last git commit that touched the file, in UTC. Untracked or modified files, and projects outside git, use the file modification time. |
| `mtime` | The file modification time, always. Useful where history is not available, but a fresh checkout sets every mtime to the checkout time, so in CI every verified record looks stale. |
| `off` | No change time; R007 reports nothing. Use it when neither source is trustworthy, and say so in your review records. |

A result dated the same day as the change counts as current. With `git`, CI needs full history
(`fetch-depth: 0`); a shallow clone gives every file the boundary commit's time, which makes
every record look changed on the day of the newest commit. `qms check` warns when the clone is
shallow, and `qms report` says so in its facts table.

`git` reads the **author** time, not the committer time. A rebase, a cherry-pick or a
rebase-merge rewrites the committer time of every commit it replays but keeps the author time,
so replaying a commit does not make its records stale (`test_change_time_survives_a_rebase` in
`tests/test_changetimes.py`). The trade-offs: a squash made with `git merge --squash` is a new
commit with a new author time, so every record it touches looks changed on that day (a forge's
squash button may or may not keep an older author date); `git commit --amend`
keeps the original author time; and a change authored before a test run but merged after it is
not flagged. If you rely on R007, merge with merge commits or rebase-merge, and record results
after the change lands.

Change times and result dates are compared as UTC days: the change time is converted to UTC
before its date is taken.

## R008 residual risk

For each hazard and each of its risk controls, the control's residual risk must not exceed the
hazard's initial risk. The hazard's residual risk is the lowest residual risk among its controls;
if that is above `acceptability_threshold`, the hazard needs a `benefit_risk_justification`.
The threshold is one number on the 1 to 25 scale, controls are not combined, and a control's
kind is not weighed; see Limitations in the README.

## R009 class C requirements have system and integration tests

A requirement with `software_class: C` is verified by at least one `system`-level and at least one
`integration`-level test.

This is a deliberate simplification. It sets a floor for class C only and asks nothing of class
A or B; it is not a statement of what IEC 62304 requires for any class.

## R010 SOUP anomaly lists are reviewed

Each SOUP item has `anomaly_list_reviewed: true`.

## R011 no derivation cycles, no orphans

No requirement derives from itself through any chain of `derives_from`. No record is an orphan:
one that no other record references and that references nothing.

## R012 no result is dated in the future

A result records a run that has happened, so its `date` must not be later than the day of the
check plus one day of slack (so a result written late in the day in a time zone ahead of UTC
still passes). The day of the check is today's date in UTC.

## R013 requirements trace to a user need

Each requirement reaches at least one user need by following `derives_from`, directly or
through other requirements. A requirement that derives from nothing, or only from requirements
that never reach a user need (for example a cycle), fails. The chain the matrix shows is the
shortest one (`RefGraph.user_need_chains` in `src/qms/graph.py`).

## R014 risk controls are verified

Each risk control is verified by at least one test: a test that names it in `verifies`, or a
test of a requirement listed in its `implemented_by`. A control that nothing verifies, directly
or through its requirement, fails.

## R015 user needs are validated

Each user need is named in the `verifies` of at least one test whose `level` is `validation`.
Only a validation-level test may verify a user need at all (R002 reports any other level).
Verification of the requirements that derive from a need does not count: validation asks
whether the need is met, which a requirement test does not show.

## R016 no placeholders are left (warning)

`qms new` writes `TODO ...` into every text field it cannot fill. A text field, or an item of a
list of text, that still starts with the word `TODO` (upper case, as a whole word) is reported
as a warning. Warnings do not change the exit status of `qms check` unless `--strict` is given;
with `--strict`, any warning exits 1. A record written by `qms new` and left as it is also fails
at least one error rule (for example a requirement that derives from nothing fails R013, and a
result's `test: TST-000` fails R002).

## What the checker cannot see

Deleting a SOUP item or a design review leaves no dangling reference, because no other kind
refers to them, so no rule notices. Likewise deleting an older result of a test, a second test
of a requirement, or a hazard whose controls are all shared with other hazards. The property
tests in `tests/test_properties.py` therefore state the deletion guarantee in a weaker form:
deleting any record other than a SOUP item or a design review from a *lean* generated project
(one result per test, each hazard with its own controls) fails at least one rule, and deleting
any record that another record references fails R002 in any generated project.

The checker reads structure, not meaning: it cannot tell whether a test actually exercises what
it claims to verify, whether a risk estimate is sound, or whether a validation test involved
real users.
