# How statements are imported

```
upload (CSV/PDF)
   -> detect type and check it really is a Capitec statement
   -> extract rows                     app/etl/extract/
   -> integrity checks (warnings only) app/etl/transform/validate.py
   -> clean and standardise            app/etl/transform/normalize.py
   -> fingerprint                      app/etl/transform/fingerprint.py
   -> load in one DB transaction       app/etl/load.py
   -> import summary
```

## What we learned from real Capitec files

1. **CSV exports stop at 2,000 rows.** A CSV requested for three years can end after about one year. The importer warns when a file hits the cap. The PDF statement fills the gap.
2. **The CSV has fees as separate rows; the PDF prints the fee on the same line.** The PDF extractor
   splits each such line into a principal row and a fee row, and gives each the running balance it
   has in the CSV. After that, the same transaction looks identical from either source.
3. **Pending card transactions** appear at the end of a CSV as "(Pending) ..." with no balance.
   They are left out, because they come back with a balance once they clear.
4. **Some rows move no money** ("Acc Status Enq", failed debit order notices). They are counted as skipped.
5. **Newer PDFs mark some amounts with `*`** (VAT). The marker is stripped.
6. **The bank's own printing is not perfect.** In about 6,300 PDF rows there were 5 places where the
   printed running balance does not follow (a 4 cent rounding gap, and rows printed out of order within a day). The importer reports such days; it does not "fix" bank data.

## Deduplication

Fingerprint = SHA-256 of `account key | posting date | amount in cents | running balance in cents | occurrence`.

- The running balance after a transaction makes the key effectively unique.
- The description is not part of the key, because CSV and PDF word the same transaction differently.
- `occurrence` separates the rare legitimate repeats inside one statement (a purchase, its reversal and the
  same purchase again on one day all end on the same balance).
- The raw account number never goes into the key; a one-way hash of bank and number is used.
- The database enforces `UNIQUE (user_id, fingerprint)`, so even two simultaneous uploads cannot create copies.

Measured on the real history: every PDF row in the period covered by both PDF and CSV matched a CSV
row exactly, with nothing left over in either direction.

**Possible duplicates** are rows from a new statement with the same date and amount as an older row
that this statement does not contain, but a different balance. They are inserted (money movements are
never dropped silently) and listed in `possible_duplicates` for the person to confirm or dismiss.

## Import summary

Every import returns and stores: rows extracted, new, duplicates, enriched, skipped, possible duplicates,
rows needing review, warnings, and whether the exact same file was imported before.

## Verification on the real data

```
8 files, imported twice
first pass:  every transaction inserted once (six years of history)
second pass: 0 new
sum of all transactions = closing balance on the latest statement, to the cent
```
