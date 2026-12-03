## Requirements

- [x] This PR has a title that briefly describes the work done including the ticket number. If there is a ticket, make sure your PR title includes a [conventional commit](https://o3-docs.openmrs.org/en-US/docs/frontend-modules/contributing/#contributing-guidelines) label. See existing PR titles for inspiration.
- [ ] My work is based on designs, which are linked or shown either in the Jira ticket or the description below. (See also: [Styleguide](http://om.rs/o3ui))
- [x] My work includes tests or is validated by existing tests.

## Summary

With the UI in English, stock item fields could show unit names in another language, such as "Comprimido" for Tablet. `getConceptNamesByConceptIds` returned every fully specified name in every locale, and its callers took the first one they found.

It now returns one name per concept, chosen by `ConceptNameLocaleUtil.selectBestNames` in this order:

1. The user's exact locale
2. The user's language, preferring a name with no country (for example, `en` over `en_US` for an `en_GB` user)
3. The default locale
4. The default locale's language
5. Any other name, so a concept with a name never ends up blank

Every caller of `getConceptNamesByConceptIds` gets this without being changed, including stock items, stock operation items, transactions, order items, stock rules and report line items.

The packaging unit lookup also had its own locale filter, which fell back to any locale when there was no exact match. An `en_GB` user could still get "Comprimido" there. That filter is no longer needed, so I removed it.

## Screenshots

None. This is a backend change, and seeing it in the UI needs a running backend, which I couldn't start in my environment.

## Related Issue

https://openmrs.atlassian.net/browse/O3-6222

## Other

**Testing:** Added `ConceptNameLocaleUtilTest` with 9 unit tests covering the locale order, one name per concept, names with no locale and an empty list. They pass with `mvn -pl api -am test -Dtest=ConceptNameLocaleUtilTest -Djacoco.skip=true`.

**Not tested:**

- I haven't run this against a real backend or database. `BaseModuleContextSensitiveTest` can't load its Spring context on the Java 25 I have, even on clean `master`, so the DAO change is only compiled, not run.
- For that reason, this PR has no DAO-level test. I wrote one but removed it because I couldn't see it pass. I can add it back if that would help.

**Behaviour to check:**

- `Context.getLocale()` is now read inside the lookup, so it also applies to report generation, which may run outside a user's request. I haven't confirmed which locale reports get in that case.
- If two names tie in the same step, the first one the query returns is used.
