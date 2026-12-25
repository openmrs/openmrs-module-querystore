# openmrs-module-stockmanagement #85, round 1 of 2026-11-24 (head 8f7bb30d): a wildcard import in a new test, not raised
- What was missed: `import static org.junit.jupiter.api.Assertions.*;` at `PropertiesUtilTest.java:12`. denniskigen asked for it to be spelled out on a later head (r4780585138, 2026-12-03): "nit: master dropped wildcard imports in #103."
- What weakens it: #103 merged on 2026-12-01, a week after our round. When we read the PR, the project's own tests still used wildcard imports.
- Seen or not: the round record does not mention it. In four replays at that head with 0.50.0, at max, the effort of the owner's reviews, none lists it, posted or kept off, though all four list an import the PR moved.
- Rule that should have caught it: none. 0.53.0 adds a line for it. The replays question `ModuleConstants`' helpers, not `PropertiesUtil`, the class this test covers, so Step 2 does not hold the nit.
- Written on 2026-12-25 from the PR's thread and the replays (the ledger's 2026-12-25 section on mattpocock/skills), not by the session that reviewed it.
