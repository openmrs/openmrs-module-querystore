ultrathink

You are testing one proposed rule in a pull-request review method used on OpenMRS repositories. Try to break it.

The method is `/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77/skills/k12/SKILL.md`. Read its Step 2 in full. The rule under test is this sentence in Step 2's
opening paragraph:

> The ticket's own design is under judgment too: for each existing helper or utility class the PR rewrites, or that its ticket says to keep, search openmrs-core, every library on the module's classpath, transitive ones included, and the JDK for what each of its public methods does, counting a method only where they would serve its callers without changing what those callers fetch or hold. Where they do all of it, the verdict is that the class should go, whatever the ticket says about keeping it; where they do most of it, ask whether the class should stay at all, not only whether it should shrink, naming what they leave out and where else that could live, since whether that matters is the maintainers' call.

A case breaks the rule when a reviewer who follows this sentence does worse than one who doesn't. Two kinds count:

1. Noise: the sentence makes the reviewer ask whether a helper or utility class should stay, or say it should go, where
   the maintainers would rightly keep it.
2. Miss: a helper or utility class that a PR rewrites or keeps, or that its ticket says to keep, although openmrs-core,
   a library already on the module's classpath, or the JDK already does its job, and the sentence still lets the
   reviewer pass over it.

Spend most of your effort on the first kind, noise: helper or utility classes that a PR rewrote or kept, where core, a library or the JDK covers much of the class but the maintainers had a real reason to keep it (a behaviour difference that matters, a core version the module must still support, a data shape the platform method does not take, a call site that would get worse).

Use real code. Public OpenMRS repositories on GitHub (github.com/openmrs) are readable through the GitHub REST API
with curl (unauthenticated, so keep requests few) or by cloning into your own folder; Maven artifacts are under
`/Users/danielkayiwa/.m2`. Prefer merged pull requests from 2025-2026 that rewrite, port, migrate or keep a helper or
utility class (for example the Joda-Time and javax-to-jakarta migrations, or Platform 2.x to 3.x upgrades).

For each case, give: the pull request or file (URL), the class, what core or the library provides (class, method,
version), what this sentence would make the reviewer do, and why that is wrong. Verify each claim on the code and say
what you ran; mark anything you could not verify as unverified. If you find no case, say so, and say what you searched.

Constraints: read only. Post, comment, push or open nothing on GitHub or anywhere else. Do not read anything under
`/Users/danielkayiwa/Projects` or `/Users/danielkayiwa/.claude`, or under `/private/tmp/claude-501` other than the method
file above and your own session's files. Start no subagent.

End with a list of the cases, most damaging first, each with a one-line verdict: VERIFIED or UNVERIFIED.
