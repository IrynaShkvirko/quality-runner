# Orders — regression

## Coverage map

| Rule | Technique | Cases |
|---|---|---|
| R-1 | — | TC-1.1 |

## Cases

### TC-1.1 Manager renames an order

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** positive
**Role:** manager

> A template hint that must not leak into the export.

**Tags:** orders, regression, positive, manager

**Preconditions:**
- Maria (manager) is signed in
- The order `Brake service` exists

**Steps:**
1. Click **Rename** on `Brake service`
   - the dialog opens
2. Type `Van 7` and press **OK**
   - "Saved" is shown
   - the row shows "Van 7"

**Expected final result:**
- The order is stored as "Van 7"

**Notes:** Ticket DEMO-1.

**Live verdict:** ✅ live-confirmed
  • Evidence: screenshot 1

---

### TC-1.2 Viewer cannot rename

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** permission
**Role:** viewer
**TMS ID:** C1042

**Tags:** orders, regression, permission, viewer

**Preconditions:**
- Victor (viewer) is signed in

**Steps:**
1. Open the orders page
   - no **Rename** button

**Live verdict:** 🔴 live-fail — the button is visible
  • Evidence: screenshot 2

---

### TC-1.3 Deferred case

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager

**Steps:**
1. Do the thing
   - it works

**Live verdict:** 🔧 grounding-failure

---

## Checklist before the run

- Environment: dev
