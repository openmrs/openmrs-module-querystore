# Claude guidance for openmrs-module-querystore

Short orientation for sessions starting implementation work.

## Source of truth

[`docs/adr.md`](docs/adr.md) is the authoritative spec. Implementation must follow it. The conversation history that produced any given decision is *not* authoritative — if the ADR contradicts something a previous session said or remembered, the ADR wins.

When making non-trivial implementation choices: check whether the ADR already covers it. If yes, follow. If no, add to the ADR's [Open Questions](docs/adr.md#open-questions) before committing to a direction. The doc has a Conventions section near the top covering append-only-ness, supersession, and how open questions are mutated.

## Project layout

- `api/` — Java module API source.
- `omod/` — module packaging.
- `docs/adr.md` — architectural decisions (authoritative).
- `docs/migration-chartsearchai.md` — chartsearchai migration gap analysis.
- `docs/chartsearchai-port-map.md` — implementation-phase pointer to which chartsearchai files are worth porting and which are not.
- `docs/spi-providers.md` — step-by-step walkthrough for modules contributing custom resource types (verified by `ProviderEndToEndTest`).
- `pom.xml` — Maven build. Depends on OpenMRS Platform 2.9.0+ (bumped from 2.8 for #6084's event classes; see Decision 12).
- `.claude/` — the pipeline skills, hooks and run records, vendored path-for-path against `~/.claude/` (see [`.claude/hooks/README.md`](.claude/hooks/README.md)). `.claude/CLAUDE.md` is the user-level instruction file those sessions load; a session whose cwd is this repo loads it as project memory too, so its rules apply here alongside this file.

## Workflow notes

- Update `docs/adr.md` as decisions change. Use the supersession convention rather than rewriting accepted decisions.
- When you make an implementation choice the ADR doesn't address: either it's obvious from the principles in [`api/CLAUDE.md`](api/CLAUDE.md), or it's a new open question — add it.
- chartsearchai's eval dataset (153 records, query-recall benchmarks) is a real, available end-to-end validator. Once a basic indexing path exists, re-running those evals against querystore is a fast way to catch design regressions.

## Working norms

- **Verify OpenMRS APIs against the jar.** When picking a `Concept`/`Obs`/`Encounter`/etc. method, confirm it exists by disassembling `~/.m2/repository/org/openmrs/api/openmrs-api/*/openmrs-api-*.jar` with `javap -p` (or `javap -c` for behavior) rather than relying on training-data recall. The 2.x line has subtle differences that don't always surface in docs — e.g., `Concept.getSynonyms(Locale)` uses strict `Locale.equals`, while `Concept.getName(Locale)` does language-level fallback. Inventing methods or fields that don't exist is a recurring failure mode.
- **Promote emergent conventions to the ADR.** When two or more implementations of the same shape (per-type serializers, event handlers, backend backends, etc.) settle on the same pattern, capture the rule in the relevant Decision's conventions subsection so a fresh session re-derives it. Conventions that live only in conversation rot across sessions.
- **Iterative review has a stopping rule.** Successive `/simplify` or `/review` passes converge to "nothing actionable" within ~3-5 rounds for a typical slice. If agents start re-flagging items prior passes addressed, or returning stylistic-only findings, stop and ship rather than inventing concerns. Diminishing returns are a signal to commit.
- **Use `/harden` for slice hardening.** When a code slice is structurally complete (implementation done, tests passing, ready to commit), suggest `/harden` rather than manually orchestrating `/simplify` and `/review` loops. The skill runs review-first then simplify-second with built-in stopping rules. Don't auto-invoke it on every edit; it's slice-level work, not edit-level.
- **Handoff prompts stop at review, not commit.** When generating a prompt for a fresh session, sub-agent, or scheduled job, the deliverable is always "build, test, and report back for review" — never "commit" or "push" unless the user has explicitly authorized autonomous shipping. The user stays in the commit loop.
- **Mirror the closest sibling.** A new implementation of an established shape should match the most-similar shipped one. Inventing a divergent shape for similar work is a smell — surface what justifies the divergence before writing code.
- **Run `mvn -pl api install` before claiming success.** Compilation + test pass is the contract for "done." Surface real failures honestly rather than declaring partial success.
