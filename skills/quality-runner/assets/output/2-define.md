# P2 · Define — phase output

## Gate P2 → P3

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **does "how it should be" match "how it is", and what
must the human decide before cases are written.**

**Numbers line:** rules · of them critical · skeptic checked (yes · separate session without a guard · no —
`unaudited`) · questions to the PM · interpretations I ask to confirm. Numbers — from the coverage summary line of the
rules block.

**In the table — first of all:** discrepancies between the ticket and the system; rules lost in migration
(bug candidates); consequences the human may not have seen (links to integrations, data of other orgs).

**Decision:** questions to the PM (send now or postpone) and OK on the interpretations "bug / design /
improvement" from the decision list. The decision list itself is in note §3; the report links to it.

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.

<example>
## P2 · How it should be — order-rename
`18 rules · checked by the skeptic · 2 questions to the PM · 8 interpretations I decide myself`

**Conclusion:** The ticket asks to rename orders imported from the external CRM, and the system deliberately forbids it. Before testing, a PM decision is needed.

| What we found | Why it matters |
|---|---|
| The ticket's example order is one imported from the CRM | The product recognises imported orders by their name: renaming breaks the link and resets the status to "To do" |
| An order created in the product with a name like a CRM number blocks a future imported order | That imported order silently never arrives in the product |
| The 25-character limit and the ban on duplicates were lost in the migration | A regression; these are bug candidates |

**Decision:**
1. Two questions to the PM: send them now or postpone? *I recommend sending them and meanwhile testing what already exists.*
2. OK on 8 interpretations: what I consider a regression, what is by design and what is an improvement.

Context freshness: unchanged since 2026-11-07T10:15Z
Tokens: P2 2.40M (input 18k · output 95k · cache write 380k · cache read 1.91M) · run 4.26M · API-equivalent cost: P2 $6.85 · run $10.97 (list prices as of 2026-12-01)
Security: quarantined 1 (kept 1) · code suspects 2 · blocked hosts 0 · blocked commands 0

Details: Note, section 3 (decision list and rules)
</example>
