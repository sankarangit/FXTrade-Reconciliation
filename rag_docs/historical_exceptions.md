# Demo/Synthetic Historical Exception Cases

> These cases are fictional and contain no real customer or bank information.

## Case H01 — Manual BO rate amendment
Symptoms: FO and BO economics matched except for rate; market snapshot aligned with FO. Root cause: manual BO rate amendment. Resolution: human approved correction of the BO demo rate followed by successful re-reconciliation. Tags: RATE_MISMATCH.

## Case H02 — Wrong notional
Symptoms: BO notional was one decimal place smaller. Root cause: incorrect notional booking. Resolution: source confirmation was validated before a human-approved demo correction. Tags: NOTIONAL_MISMATCH.

## Case H03 — Holiday value-date error
Symptoms: value dates differed by one business day. Root cause: holiday/calendar handling error. Resolution: calendar and confirmation evidence supported a human-approved value-date correction. Tags: VALUE_DATE_MISMATCH.

## Case H04 — Outdated SSI
Symptoms: BO settlement account differed from active SSI master. Root cause: outdated settlement instruction. Resolution: settlement hold, independent SSI validation and human escalation; no blind automated account change. Tags: SSI_MISMATCH.

## Case H05 — Missing downstream booking
Symptoms: FO trade had no BO record. Root cause: downstream interface failure. Resolution: operations validated the source and approved creation of a simulated downstream record. Tags: MISSING_TRADE.

## Case H06 — Duplicate booking
Symptoms: two BO records shared one trade identifier. Root cause: message replay. Resolution: human reviewed both records before simulated duplicate cancellation. Tags: DUPLICATE_TRADE.

