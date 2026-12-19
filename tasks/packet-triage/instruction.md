# Review a batch of returned permit packets

The fictional town of Alder Quay needs to route resubmissions to its intake team. Some applicants uploaded revised sheets after responding to reviewers. The export also contains drafts, older rounds and duplicate events. Check the completeness of the replies. Do not assess design quality, issue permits or contact applicants.

Read `/app/input/register.json` and `/app/input/replies.json`. Write the single artifact `/app/output/report.json` in UTF-8, at most 1,000,000 bytes.

## Reconcile the records

The register lists the current round for each packet and the exact sheet and revision required for each comment. Keep every registered comment, even those with no replies. Match the packet, round and comment together. Match all identifier strings exactly, including case and leading zeros. Ignore events outside this scope.

1. Discard drafts. Collapse duplicate copies of the same event ID. Copies are identical.
2. For each comment, keep only the highest **numeric** version among the remaining events, including withdrawals. File order carries no meaning. Never fall back to an earlier version.
3. Record the retained event IDs in ascending lexical order. Use an empty array if none remain.
4. Choose the first matching action below.

| Condition | Comment action |
|---|---|
| No events remain | `request_reply` |
| More than one distinct event remains, even if the contents agree | `resolve_conflict` |
| The single event is withdrawn | `request_reply` |
| The single posted event has empty or whitespace-only text | `complete_reply` |
| Either the sheet or its revision differs from the register | `correct_reference` |
| Otherwise | `accept_reply` |

Route a packet to `escalate` if any comment has a conflict. Otherwise use `ready` if every reply was accepted and `return` in all other cases.

## Output

Use one object keyed by packet ID, with a route and a comments object keyed by comment ID. Each comment has exactly two fields, `action` and `events`. Include no additional keys. Object key order is immaterial. Duplicate keys are invalid.

Illustrative shape with invented identifiers

```json
{
  "EX-1": {
    "route": "return",
    "comments": {
      "04": {"action": "accept_reply", "events": ["M-1"]},
      "06": {"action": "request_reply", "events": []}
    }
  }
}
```
