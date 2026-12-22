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
| Duplicate Ops F26 | Every entry kept and flagged; no Ops data; each entry counts as a call |
| Ops record with no Active Alert match | Listed as an exception, never as an incident |

## Call Counts

Two patients in one accident are two calls. Each has its own Ops Report entry with the same F26, so an Active Alert record counts once for each matching Ops entry, and at least once. If the F26 repeats in Active Alert, each of those rows counts once instead. `Call Count` shows the number used in the municipality totals.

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

The Active Alert latitude and longitude decide the municipality, whatever the F26 status. Coordinates inside an approved municipality make the record `VERIFIED`. Only verified records with a date count toward official totals.

If the coordinates are missing, invalid, or on a shared line, the address decides instead, provided the county address list places it in one approved municipality. If neither can place the call, it is marked `MANUAL REVIEW - LOCATION UNKNOWN` and waits in the Review Center.

For those calls, local AI may suggest which county address a misspelled one was meant to be. It can only choose from similar county addresses with the same house number, for up to 50 calls per import. A suggestion is never applied until the reviewer accepts it. The reviewer can pick any approved municipality, or leave the call flagged and out of the totals. Chosen municipalities are recorded with the source `Manual review`.

The address is otherwise a cross-check. These records are counted by their coordinates and listed on the Exceptions sheet as `LOCATION CHECK - COUNTED`:

- The county list places the address in a different municipality.
- The call is within 10 meters of a municipal line and the address does not confirm the municipality.

`Municipality Source` shows whether coordinates or the address decided. Records outside the approved municipalities or the available county boundaries keep that status and appear on the Outside Service Area sheet. Chadds Ford calls appear in the same review, as described below.

## Review Center

An import never stops for a decision. Items that need a person are saved and can be reviewed at any time:

- **Missing date** and **Municipality needed**: the call is left out of official totals until it is decided.
- **Location check**: counted by its coordinates. The reviewer confirms or changes the municipality.
- **Outside service area** and **Missing F26**: marked as checked. This does not change any total.

Each decision records the reviewer's name, the time, and the values it replaced. Reopening a review restores those values. The name is typed in, not verified.

The tally counts items, not calls, because one call can need more than one review. `Create updated report` writes a new workbook with every saved decision. The tally is on its `Review Progress` sheet and the individual decisions are on `Review Items`. Earlier workbooks are not changed.

When a newer import replaces a call, its decisions carry over only if the F26, received date, address, and coordinates are identical and identify one call. Otherwise it must be reviewed again.

## Import History

The same three files can be imported only once under the same counting rules. When the rules change, `RULES_VERSION` is raised, and the same files can be imported again. That import replaces the earlier one completely.

Each import saves every record with all its fields. The same three files cannot be imported twice. When files overlap an earlier import, the newest import replaces the earlier copy of each call, so it is not counted twice. The replaced copy stays in the database, marked with the import that replaced it, and is left out of totals.

Copies are matched by exact F26. If either copy has no F26, the received text and address must both match. Entries within one import never replace each other. A call that the newer files do not contain keeps its earlier record.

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

All other approved municipalities follow the Geographic Verification rules above.
