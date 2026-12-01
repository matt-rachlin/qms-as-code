# Traceability matrix

A gap is marked **MISSING**. A reference to a record that does not exist reads `<id> (not found)`. *Via* lists the requirements between a derived requirement and its user need. *Latest result* is the test's latest result by date, then id.

## Coverage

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

## User needs to requirements to tests to results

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

## Hazards to risk controls to requirements

| Hazard | Initial risk | Risk control | Residual risk | Requirement |
|---|---|---|---|---|
| HAZ-001 | 12 | RC-001 | 4 | REQ-003 |
| HAZ-001 | 12 | RC-002 | 4 | REQ-004 |
| HAZ-001 | 12 | RC-006 | 8 | REQ-008 |
| HAZ-002 | 15 | RC-003 | 10 | REQ-006 |
| HAZ-003 | 6 | RC-004 | 6 | REQ-007 |
| HAZ-003 | 6 | RC-005 | 6 | **MISSING** |
