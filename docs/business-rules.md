# Business Rules

## Chadds Ford, Pennsylvania — Manual Verification Exception

Chadds Ford remains an approved reporting municipality.

Due to its relatively low call volume (approximately five calls per month), management has approved manual municipality verification rather than obtaining and maintaining a separate Delaware County address-point dataset.

The application must:

1. Retain Chadds Ford in the approved municipality list.
2. Use Delaware County municipal boundary data to identify calls geographically located in Chadds Ford Township.
3. Flag Chadds Ford calls as `MANUAL MUNICIPALITY REVIEW`.
4. Exclude these calls from verified municipality totals until manually reviewed.
5. Allow manually reviewed calls to be included in monthly and year-to-date reporting.
6. Preserve the original Active Alert address and coordinates for audit purposes.

This is an intentional business exception approved by management, not a data-processing error.

All other approved municipalities continue through the standard automated address and coordinate verification process.
