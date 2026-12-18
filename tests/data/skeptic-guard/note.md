# Note

## 2. Code map
- Modal: `app/web/src/components/orders/report/Modal.tsx:12`
- API: `OrdersApi.ts:40` · server: `helpers/orderReport.js:5-9`
- Legacy: `app/web/src/legacy/old/index.js:3` · generic name: `index.tsx:3`
- Reference from the task: `components/orders/other/Confirm.tsx:2`
- Migration of the feature: `migrations/2_feature/up.sql:7` · initial: `migrations/1_init/up.sql:9`
- Conventions the rules lean on: `components/orders/conv/Conv.tsx:3`

## 3. Define

### Purpose (feature purpose)
- What/who/why: customer machines.
- Consumers: table, card.
- Edges (FK): asset -> CASCADE (`up.sql:12`)

### Rules
#### R-X-01  Uniqueness
- statement:   The number is unique per org.
- evidence:    -> note §2 (up.sql:1974 UNIQUE(name) without org_id)
- oracle:      corroborated — DI-05 (confirmed): "per-org"; convention `components/orders/conv/Conv.tsx:3`
- consequence: org B cannot create the number [compliance]
- risk:        L4xI4=16 -> High
- ↯ oracle≠is: oracle=per-org; is=global -> flag
- edges:       Edge Case #1 — same name
               Given: company A has a maker.
               When:  B creates.
               Then:  created.
- questions:   —

#### R-X-02  Deletion
- **statement:** Deletion keeps history,
  even for deleted products.
- **evidence:** `server/src/handler.ts:120-145`
- **oracle:** candidate — DI-03
- **consequence:** history lost [data]
- **edges:**
  - [cascade] Given a deleted product; When deleted; Then it stays.

### Lifecycle
#### Transitions
| From | To | Guard | Risk·Coverage |
|---|---|---|---|
| open | closed | `server/src/x.ts:12` status checked | RISK-HIGH-77 TC-1 |

Drafter open question: DRAFTER-PROSE-999 probably a bug

## 4. Flows
- not for the skeptic
