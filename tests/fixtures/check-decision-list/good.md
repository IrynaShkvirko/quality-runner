> Created: 2026-11-01

## 3. Decision list

**🔴 Escalation:**

1. **Can an order be cancelled after shipping?**
   *Legacy says:* the old handler rejects it, see `legacy/orders.js:44`.
   Disposition: keep the old behaviour, no owner question.

2. **Is the discount rounded?**
   *Legacy silent:* query: `round|discount` in `legacy/`; nothing found.
   Disposition: escalate to the owner.

**🟢 Resolved:**

1. **Currency** - USD.
