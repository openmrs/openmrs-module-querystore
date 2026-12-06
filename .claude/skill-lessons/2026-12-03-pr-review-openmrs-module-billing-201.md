# openmrs/openmrs-module-billing #201, round 2 (head 9015d8592f6aa526b46dad3bd9dc92b3c47bb33a): round 1 missed the read-only role

- What was missed: round 1 (2026-12-01, head b2004339) asked for an upgrade grant for roles holding "Manage Cashier
  Bills" and the author added changesets 014-017. Neither round 1 nor the author covered a role holding only "View
  Cashier Bills": at the head it gets 403 on GET /billing/paymentMode (200 on main), and esm-billing-app's invoice page
  loads payment modes for every non-pending bill and shows "Error loading payment modes" (paid bills included, since the
  error check precedes the disablePayment check). Round 2 found it on the rig (viewer role in the seed) and in the
  frontend source.
- Seen or not: round 1 saw the consumer (its record: "payment form reads paymentMode") but framed the affected roles as
  the PR body did ("roles that create bills or record payments") and never drove the read-only role. Never noticed.
- Rule that should have caught it: none stated it. Step 3's test-coverage paragraph lists "roles a user inherits" as an
  input kind, which round 1 applied (inheriting role) without the sibling kind: a role holding only the weaker privilege
  of the family the grant keys on. Candidate rule: for a change that adds privilege checks, list each privilege of the
  family the migration keys on that a role can hold alone (View vs Manage Cashier Bills here) and drive each frontend
  consumer as a user holding only that one.
- Also from this round's whole-PR agent: a role holding only the Cashier Metadata privileges loses payment modes and
  billable services management on upgrade (base 201, head 403). Round 1 weighed reusing those privileges but not
  migrating their holders; round 2 measured it and set it aside (PR body tells admins to assign; fail-closed management).
- Session: 9e10ac9c-d7cb-4b2f-b6cc-d900dc5c53ec.
