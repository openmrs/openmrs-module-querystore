# Description of what I changed

This PR replaces Joda-Time with `java.time` in `ConceptReferenceRangeUtility` and its test.

Changes:
- Replace `org.joda.time.LocalTime` with `java.time.LocalTime`
- Add `Clock` injection for testability
- Add boundary tests (midnight, 23:59, hour wrapping)
- Remove `joda-time` dependency from POMs and BOM

# Issue

https://openmrs.atlassian.net/browse/TRUNK-6765

# Testing

- Ran `mvn test -Dtest=ConceptReferenceRangeUtilityTest -pl api -am`
- All 74 tests pass ✅
- Verified no `org.joda` imports remain
- Verified Joda-Time removed from all POMs