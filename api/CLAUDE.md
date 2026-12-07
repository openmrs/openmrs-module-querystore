# Claude guidance for the querystore API

Loaded when working under `api/`. The authoritative spec is [`docs/adr.md`](../docs/adr.md); see the root `CLAUDE.md` for workflow and working norms.

## Principles to internalize

The ADR is dense; here is the minimal load-bearing set with anchors.

- **CQRS + self-sufficiency** ([Decision 1](../docs/adr.md#decision-1-cqrs-pattern--separate-read-store-from-transactional-database)). The read store answers its declared queries without round-tripping to core. Core is permitted only for content fetches (binaries, audit history). Going to core to enrich a result or fall back on un-indexed patterns is a smell — denormalize, or decide whether to index, or declare out of scope.
- **Per-type indices, `querystore_` prefix** ([Decision 4](../docs/adr.md#decision-4-per-type-indices-over-a-single-index)). Core types are `querystore_<type>`; module-contributed types are `querystore_<moduleid>_<type>`. Cross-type queries use `querystore_*`.
- **Plain-text serialization** ([Decision 5](../docs/adr.md#decision-5-plain-text-serialization-over-json-or-fhir)). Labeled prose, not JSON or FHIR.
- **Document = text + embedding + structured** ([Decision 6](../docs/adr.md#decision-6-document-model--text-embeddings-and-structured-metadata)). Cross-cutting field contract applies to every document.
- **Date separation** ([Decision 7](../docs/adr.md#decision-7-date-separation--excluded-from-embeddings-included-at-query-time)). Record timestamps in metadata, not in embedded text. Clinically significant dates (onset, resolution) belong in embedded text.
- **Locale + multilingual embeddings** ([Decision 8](../docs/adr.md#decision-8-locale-specific-serialization-with-multilingual-embeddings)).
- **Coded fields = UUID + name** ([Decision 9](../docs/adr.md#decision-9-coded-fields--store-both-uuid-and-name)). Default is both. Exception only for small, stable, locale-invariant value sets.
- **Voided → delete, retired → preserve** ([Decisions 10](../docs/adr.md#decision-10-voided-records--deleted-from-the-read-store-not-marked) and [11](../docs/adr.md#decision-11-retired-metadata--data-references-preserved-names-snapshotted)).
- **Sync = events** ([Decision 12](../docs/adr.md#decision-12-sync-mechanism--events-first-aop-as-last-resort-gap-filler)). `CoreServiceEventListener` consumes core's #6084 `*ServiceEvent`s (module targets 2.9) and projects via `RecordProjector` — the sole sync path. The AOP migration bridge and the `querystore.syncMode` switch were removed once events was verified end-to-end (no production deployments to soak). The surviving infra (`RecordProjector`, `RecordIndexer`, `AfterCommitDispatcher`, `SyncExecutor`) was renamed off its historical `bridge`-package name into the neutral `sync` package once the bridge was gone. CDC (#6151 + the pre-alpha debezium module) is the reserved heavier-coverage path.
- **Module contributions via SPI** ([Decision 13](../docs/adr.md#decision-13-module-extension-spi-service-provider-interface-for-custom-resource-types)). Modules contribute resource types via the contribution interface; querystore knows nothing about specific modules.

## Implementation priorities

The fastest path to a useful querystore is unblocking [chartsearchai's migration](../docs/migration-chartsearchai.md). Authorization and the v1 consumer API surface are now settled by [Decision 14](../docs/adr.md#decision-14-authorization-and-consumer-api-surface). The remaining [open questions](../docs/adr.md#open-questions) on the chartsearchai-blocking path:

1. [Patient merge handling](../docs/adr.md#patient-merge-handling) — **resolved** (rides the incidental `SaveServiceEvent<PersonMergeLog>`; delete-loser + reindex-winner via `CoreServiceEventListener.reconcileMerge`).
2. [Initial backfill / bootstrap](../docs/adr.md#initial-backfill--bootstrap)
3. [Long-text chunking for embeddings](../docs/adr.md#long-text-chunking-for-embeddings)
4. [Sync reliability and reconciliation](../docs/adr.md#sync-reliability-and-reconciliation)

Other open questions (migration-time re-projection hook, event-handler idempotency, embedding model versioning, complex obs handling, re-index/alias strategy, backend SPI residual, tier upgrade operational signals, name-refresh re-projection, PII scopes, concept-set queries, knowledge-base and reference-data projection, time-zone convention, Person vs Patient) can be tackled after these or in parallel, depending on what surfaces during code work.
