# Reconcile two complete catalog exports

Before switching systems a team wants to know which items were added, removed, or changed in effective eligibility or merchant mapping. Compare /app/before.tsv and /app/after.csv. These are synthetic full snapshots. Use the rules here as the entire specification.

Read quoted delimited text with UTF-8 and an optional byte-order mark. Values may span lines. The columns can move. Match by the exact unique id string including case and leading zeros. Ignore title and both variant_option columns.

For every matched item compute these three values separately for each snapshot.

* The column named native_commerce(checkout_eligibility:cart_eligibility) contains two Boolean values in checkout then cart order, separated by a colon. A blank cell means FALSE:TRUE. The new snapshot fully replaces the old one.
* The effective merchant identifier is merchant_item_id stripped of whitespace. If that leaves an empty string use the exact id.

Report only these changes. Use added or removed alone for IDs found on just one side. For matched items whose flags changed use checkout_on, checkout_off, cart_on or cart_off according to the NEW value. Include id_changed if the effective merchant identifier changed. A matched item may have several events. Omit unchanged items.

Write /app/output/report.json as a single UTF-8 JSON object of at most 1,000,000 bytes mapping each affected id to a nonempty array of its unique event strings. Use no other fields. Object and array order do not matter. Duplicate keys are invalid.

Illustrative shape with invented identifiers

    {"A": ["checkout_off", "id_changed"], "B": ["added"]}
