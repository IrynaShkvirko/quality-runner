# Orders — regression

**Note:** `qa-work/feature-notes/orders/PROJ-12.md`

## 1. Group

### TC-1.1 An order is created
**Static verdict:** 🔵 Must be run live

**Live verdict:** ✅ Confirmed (dev)

### TC-1.2 A refuted static fail
**Live verdict:** 🟣 The total is right after all

### TC-1.3 A bug with a ticket in the writes file
**Live verdict:** 🔴 Not confirmed — BUG-1

### TC-1.4 A bug with its ticket on the verdict line
**Live verdict:** ⚠️ Saved on the server only, PROJ-52

### TC-1.5 A bug nobody filed
**Live verdict:** 🔴 Not confirmed — BUG-2
  • Evidence: see PROJ-12

### TC-1.6 Partly
**Live verdict:** 🟡 Partly

### TC-1.7 Blocked
**Live verdict:** ⚪ blocked-env

### TC-1.8 Unverified
**Live verdict:** ⚠️ unverified, the build changed (PROJ-60)

### TC-1.9 Closed statically
**Static verdict:** ✅ Can be skipped in the manual run

### TC-2.1 Deferred
Deferred reason: needs the shipping stand

### TC-2.2 Never run
**Static verdict:** 🔵 Must be run live
