## Description of what I changed

Ports the `core-3.x` change from #66 to master: `DateUtil` now uses `java.time`, and the `joda-time` dependency is gone from `api/pom.xml`. No class imports Joda Time any more.

The implementation is the one from #66 as it is (only spotless formatting differs), so it keeps the same behaviour, including the DST gap handling: a date on its own is the start of that day (`atStartOfDay(zone)`), and a local time that a DST change skips is rejected. Public method signatures didn't change, so none of the callers needed touching.

`DateUtilTest` comes over from #66 too, moved to JUnit 5.

I left `formatDDMMMyyyy`'s shared `SimpleDateFormat` alone because #76 fixes that; whichever merges second will have a one-line conflict there.

## Issue I worked on

see https://openmrs.atlassian.net/browse/O3-6338

## Checklist: I completed these to help reviewers :)

- [x] My IDE is configured to follow the [**code style**](https://wiki.openmrs.org/display/docs/Java+Conventions) of this project.
- [x] I have **added tests** to cover my changes.
- [x] I ran `mvn clean package` right before creating this pull request and added all formatting changes to my commit.
- [x] All new and existing **tests passed**.
- [x] My pull request is **based on the latest changes** of the master branch.
