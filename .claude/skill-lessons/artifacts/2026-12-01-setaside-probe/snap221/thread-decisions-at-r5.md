## Decisions already made on the pull request's thread (do not re-argue these)

- `GET /appointments` takes only `forDate` plus the three uuid lists. `startDate`, `endDate` and `status` were removed from it on purpose, because no calendar view sends them.
- `POST /appointment/search` was routed through the same shared service/provider/location filter as the two calendar endpoints, so the three cannot drift apart.
- Serving the calendar through a FHIR Appointment resource instead was raised and deferred to a separate ticket; this pull request stays on the module's REST endpoints.
