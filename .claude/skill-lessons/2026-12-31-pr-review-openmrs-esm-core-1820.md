# openmrs-esm-core #1820, round of 2026-07-31 13:49Z (head a5edd49f): uneven space around the banner's dots, not raised
- What was missed: the new separator's margin adds to the row's gap, so each dot gets 8px on its left and 4px on its right, where main has 6px on both sides (denniskigen, r3737858991, 2026-08-07).
- Seen or not: not recorded for that round. In four replays with 0.54.0 at max, two with a sentence that says to render the change in a browser and two without, all four raised it, each after rendering the banner in a browser by itself.
- Rule that should have caught it: the text of today already does. No change is needed for it.
- Written on 2026-12-31 from the PR's threads and the replays (`~/.claude/blind-runs/inputs/2026-12-31-facto/PROTOCOL.md`) by session 6b2b9284-75fd-4e29-8a13-6eac1e37e30d, not by the session that reviewed it.
