# LIB-31 — Holds on checked-out books

> Created: 2026-12-17
> Updated: 2026-12-17
> Status: 🔄 in progress
> Run: `qa-work/quality-runner/runs/2026-12-17-holds-web.md`

---

## 1. Progress — what was done and where we stopped

- [x] P1 · As is — gate passed: scope = placing a hold, the queue position, the ready email, the fines rule
- [ ] P2 · Define — at the gate

## 3. Define (Phase 2 — validated oracle for Phase 3)

### 🔍 Decision list (the human validates judgments, not text)
⛔ Disposition ≠ ticket: 🟢 is only an interpretation; the candidate is confirmed live in Phase 5, the ticket — only in Phase 6 after the human's approval.
**🟢 You can decide (QA) — ✓bug / ✓design:**
- A patron who owes more than 10 in fines cannot place a hold; the human confirmed it at the P1 gate, so it is by design and Phase 3 gives it a case.
**🔴 Escalate to client/PM:**
1. **Hold expiry.** The description and the API say a hold expires 7 days after the patron is notified, while the PO's comment of December 4 says the policy is now 3 days. I take 3 days, the newer statement; it decides every expiry case.
   *Legacy silent:* no-legacy · Disposition: 🔴 residual — two sources state the expiry differently
2. **Lost copy.** A developer asked what happens to the queue when a copy is lost, and nobody answered. I assume the holds move to another copy of the same title; without an answer the cases cannot say where a waiting patron ends up.
   *Legacy silent:* no-legacy · Disposition: 🔴 residual — the requirement is missing

### Purpose (feature purpose)
- What/who/why: a patron reserves a book that someone else has, and gets it next when it comes back. · Distinction: a hold ≠ a loan
- Consumers: the account page (queue position), the ready email
- Edges (FK): hold → CASCADE when the patron is removed

### Rules
#### R-LIB-01  Holds are served in the order they were placed
- statement:   the patron who placed a hold first gets the book first
- evidence:    `catalog/holds.py:6` — the hold is appended to the book's queue
- oracle:      corroborated — CTX-1: "Holds are served in the order they were placed"
- consequence: a patron waits longer than one who came later [cross-entity]
- risk:        L3×I4=12 → High
- edges:       Edge Case #1 — Given two holds on one book, When it is returned, Then the earlier hold is served
- questions:   —

#### R-LIB-02  A hold expires 3 days after the patron is notified
- statement:   a hold the patron does not collect within 3 days of the ready email expires
- evidence:    `catalog/holds.py:1` — HOLD_EXPIRY_DAYS = 7 (diverges)
- oracle:      candidate — CTX-1 says 7 days; the PO's comment in CTX-1 says 3 days
- consequence: a book stays reserved for days nobody uses it [data]
- risk:        L4×I3=12 → High
- ↯ oracle≠is: oracle=3 days, is=7 days
- edges:       Edge Case #1 — Given a ready hold, When 3 days pass, Then it expires
- questions:   1

#### R-LIB-03  A patron owing more than 10 in fines cannot place a hold
- statement:   placing a hold is refused while the patron owes more than 10
- evidence:    `catalog/holds.py:4` — refuses with HoldRefused("fines")
- oracle:      corroborated — human answer at the P1 gate
- consequence: a patron with debts reserves books [money]
- risk:        L3×I3=9 → Medium
- edges:       Edge Case #1 — Given fines of 10.01, When the patron places a hold, Then it is refused
- questions:   —

#### R-LIB-04  The patron sees their place in the queue on the account page
- statement:   the account page shows each hold's position in its queue
- evidence:    CTX-4 — the holds panel on the account page
- oracle:      corroborated — CTX-1: "AC2: the patron sees their place in the queue on the account page"
- consequence: the patron cannot tell how long to wait [cross-entity]
- risk:        L2×I2=4 → Low
- edges:       Edge Case #1 — Given the third hold on a book, When the patron opens the account page, Then it shows 3
- questions:   —

#### R-LIB-05  The patron gets an email when the book is ready
- statement:   when the book comes back for the first hold in the queue, that patron gets an email
- evidence:    CTX-3 — the PR body: expiry job and notifications
- oracle:      corroborated — CTX-1: "AC3: the patron gets an email when the book is ready"
- consequence: the hold expires without the patron knowing [data]
- risk:        L3×I3=9 → Medium
- edges:       Edge Case #1 — Given a returned book with a hold, When it is checked in, Then the first patron gets an email
- questions:   2

Summary: 5 rules | 2 critical | oracle C 4 / D 1 / L 0 | 2 decisions | 1 divergence flag
