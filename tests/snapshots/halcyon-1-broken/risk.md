# Risk matrix

Risk is severity (S) times probability (P), each from 1 to 5. The acceptability threshold from `qms.toml` is 6; risks above it are in bold. A hazard's residual risk is the lowest residual risk among its risk controls, placed at that control's residual severity and probability.

## Summary

| Measure | Count |
|---|---|
| hazards | 3 |
| initial risk above the threshold | 2 |
| residual risk above the threshold | 1 |
| residual risk above the threshold without a justification | 1 |
| hazards without a risk control | 0 |
| controls with residual risk above initial risk | 0 |

## Initial risk

| Severity / Probability | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| S5 | 5 | **10** | **15**: HAZ-002 | **20** | **25** |
| S4 | 4 | **8** | **12**: HAZ-001 | **16** | **20** |
| S3 | 3 | 6: HAZ-003 | **9** | **12** | **15** |
| S2 | 2 | 4 | 6 | **8** | **10** |
| S1 | 1 | 2 | 3 | 4 | 5 |

## Residual risk

| Severity / Probability | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| S5 | 5 | **10**: HAZ-002 | **15** | **20** | **25** |
| S4 | 4: HAZ-001 | **8** | **12** | **16** | **20** |
| S3 | 3 | 6: HAZ-003 | **9** | **12** | **15** |
| S2 | 2 | 4 | 6 | **8** | **10** |
| S1 | 1 | 2 | 3 | 4 | 5 |

Every hazard has at least one risk control.

## Hazards

| Hazard | Hazardous situation | Harm | S | P | Initial | Controls | Residual | Status |
|---|---|---|---|---|---|---|---|---|
| HAZ-001 | A downstream occlusion goes undetected while the pump runs. | Under-infusion of a time-critical medication. | 4 | 3 | 12 | RC-001, RC-002, RC-006 | 4 (RC-001: S4 P1) | acceptable |
| HAZ-002 | A rate ten times higher than intended is entered and started. | Over-infusion. | 5 | 3 | 15 | RC-003 | 10 (RC-003: S5 P2) | **above threshold, NOT JUSTIFIED** |
| HAZ-003 | The battery runs out during an infusion without warning. | Interrupted therapy. | 3 | 2 | 6 | RC-004, RC-005 | 6 (RC-004: S3 P2) | acceptable |
