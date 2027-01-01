> Created: 2026-11-01

## 3. Define

#### R-ORD-01 Unique number
- statement: the order number is unique.
- edges: Edge Case #1 — duplicate number
  Given: order A exists. When: B is created with A's number. Then: rejected.

#### R-ORD-02 Totals
- statement: total = sum of lines.
- edges: —

### Lifecycle
| From → To | Guard |
|---|---|
| open → closed | all lines shipped |
