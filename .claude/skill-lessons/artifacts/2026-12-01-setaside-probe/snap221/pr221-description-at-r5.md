## The pull request's description, as its author wrote it

Each statement below is a claim about the head. Test each one, read as the general statement it is, and report any that is false for some endpoint, input or data shape.

> ## Summary
> Adds service, provider and location filters to the monthly appointment summary and the daily
> appointment list. Both endpoints use the same filter logic. `POST /appointment/search` now uses it too.
>
> ## Changes
> - Shared service / provider / location filter in the DAO (`applyServiceProviderLocationFilters`)
>   - Values of the same filter type are OR'd together; different filter types are AND'd
>   - A provider whose response is CANCELLED doesn't count as a match
>   - Each appointment comes back once, even when several of its providers match
> - `GET /appointment/appointmentSummary` takes optional `serviceUuids`, `providerUuids` and `locationUuids`
> - `GET /appointments` takes optional `serviceUuids`, `providerUuids` and `locationUuids`
>   - Results stay within `forDate`'s day, using the same day rule as before
>   - With no filters, it behaves exactly as before
> - `POST /appointment/search` now uses the shared filter, so it:
>   - no longer matches a provider whose response is CANCELLED
>   - no longer returns an appointment twice when several of its providers match
> - Voided appointments, patients, services and service types are left out
>
>
> ## Testing
> - DAO integration tests with new test data (`filteredAppointmentsTestData.xml`), including an overnight appointment
> - Unit tests for the service and both controllers
>
> ## Ticket
> https://openmrs.atlassian.net/browse/O3-6294
