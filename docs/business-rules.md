# Business Rules

## Master Records

The Active Alert workbook defines the incidents. Every row produces one record, in source order, including rows whose F26 is missing or duplicated. `Source Row` is the worksheet row number and identifies a record throughout review, reporting, and history. F26 is never used as a row identity.

Active Alert is authoritative for the address, coordinates, city, state, and received date. The Call Log must be selected for an import, but nothing in it affects the results.

## F26 Matching

Active Alert `cad_code` is compared with Ops Report `EMS Response Number - eResponse.04`. Only surrounding whitespace is removed. `00123` and `123` are different identifiers.

The Ops Report supplements a record only when the F26 appears exactly once in each source. It can supply the covering agency and a fallback date. A blank `Covering Other EMS Agency` means the call was not covering another agency.

| Situation | Handling |
|---|---|
| Missing Active Alert F26 | Record kept and flagged; no Ops data |
| Duplicate Active Alert F26 | Every row kept and flagged; no Ops data |
| Duplicate Ops F26 | Flagged; no Ops data |
| Ops record with no Active Alert match | Listed as an exception, never as an incident |

## Dispatch Dates

| Situation | Dispatch Date Source |
|---|---|
| Usable Active Alert `received` | `Active Alert received` |
| Otherwise, a unique F26 match with a usable `eTimes.03` | `Ops Report eTimes.03` |
| Otherwise | `Date review required` |
| Date entered by a reviewer | `MANUAL REVIEW APPROVAL` |

The application uses the calendar date the source displays. `EDT`, `EST`, and the offsets `-04:00` and `-05:00` are recognized and removed without converting the time, so the date cannot shift. Numeric dates are read month first. Any other time zone, an impossible date, a year before 2000, or unrecognized text is not a usable date.

Original source values are stored unchanged beside the normalized date. Dates are never inferred from neighboring records.

A reviewer may leave a date blank. The record is still reported and saved, stays flagged `DATE REVIEW REQUIRED`, and is excluded from official totals. Local AI reads up to 50 unrecognized date texts per import. A suggestion is discarded unless it restates the month, day, and year in the text, and it is used only when the reviewer clicks it or types it in.

## Geographic Verification

Each record is checked using its own Active Alert address and coordinates, whatever its F26 status. It is `VERIFIED` only when the coordinates fall in an approved municipality and the county address reference gives the same municipality. Only verified records with a date count toward official totals.

Records outside the approved municipalities or the available county boundaries keep that status and appear on the Outside Service Area sheet.

## Import History

Each import saves every record with all its fields. The same three files cannot be imported twice. Files that differ in any way count as a new import, and the application does not detect incidents already saved from an earlier import, so importing overlapping files counts those incidents more than once in the totals.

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
