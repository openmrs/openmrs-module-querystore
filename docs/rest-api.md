# Query Store REST API

The query store's primary in-JVM consumer surface is the Java `QueryStoreService`; see
[ADR Decision 14](./adr.md#decision-14-authorization-and-consumer-api-surface). The REST API adds:

- a thin read adapter for authorized non-JVM clients and external services such as med-agent-hub; and
- operational endpoints for observing and repairing index state.

The read adapter delegates to the existing service methods and applies their read policy,
including the per-type privilege filter. Full-chart reads report the service's completeness
signals (`chartTruncated`, `projectionComplete`); the adapter does not reconcile or repair the
index per request.

All endpoints are served under the OpenMRS REST namespace (the module requires the
`webservices.rest` module):

```
/ws/rest/v1/querystore/...
```

Authenticate with any OpenMRS REST mechanism (HTTP Basic shown below).

---

## GET `/ws/rest/v1/querystore/patientrecord`

Returns query-store records through the existing `QueryStoreService` behavior:

| Parameters | Service method | Ordering |
|---|---|---|
| `patient=<uuid>` | `getPatientChart(patient)` | Full materialized patient chart, newest first |
| `patient=<uuid>&q=<text>` | `searchByPatient(patient, q, k)` | Ranked patient results |
| `q=<text>` | `search(q, k)` | Ranked cross-patient results |
| `patient=<uuid>&mode=context&q=<text>&interpret=true` | `getContextSlice(patient, q, request)` | Tiered question context in chart order |

- **Privilege:** `Get Patients`. Records of a type the caller cannot read through core are
  omitted: obs need `Get Observations`, conditions `Get Conditions`, orders `Get Orders`, and so
  on for each core type ([ADR Decision 14](adr.md#decision-14-authorization-and-consumer-api-surface)).
  The full chart's `totalCount` counts the records returned, and a ranked read can return fewer
  than `limit`.
- **Paging:** `limit` defaults to `50`; `startIndex` defaults to `0`. A `limit` above the
  configured absolute maximum (`webservices.rest.maxResultsAbsolute`, default `100`) is clamped
  to that maximum silently, where framework-backed resources reject it; the response's `links`
  carry the effective page size. Paging links use the request's complete endpoint URL,
  including the web application's context path, so clients can follow them directly.
  A ranked read whose window (`startIndex + limit`) would extend
  past that maximum returns `400`, because ranked windows are not paged past the maximum result
  count.
- **Shape:** `results`, `totalCount`, and `links`. Full-chart reads also include
  `chartTruncated`. It is `true` when a documented cap or handled backend read failure may have
  omitted records, or while this patient's last projection has left records out; that mark is held
  in memory and does not survive a restart. For full-chart reads,
  `totalCount` is the number of records materialized by the configured backend, so clients must not
  infer completeness from the count. `projectionComplete` is true only when every currently
  registered resource type has completed a bootstrap into the configured backend; a type whose earlier bootstrap completed
  still counts while a restart's top-up walks it again, and a type being reset or resynced does
  not. An older `QueryStoreService` implementation that cannot prove this reports false.
  Full-chart reads also name in `withheldTypes` every core type the caller holds no core read
  privilege for, whose records the chart left out, and carry a stable
  `snapshotId` for the complete materialized chart. Ranked top-K reads use `null` because the
  service does not expose a browseable total.
- **Records:** `resourceType`, `resourceUuid`, ISO `date` (the record's sort date),
  `clinicalDate` (the event date safe for temporal use, or `null`), `dateKind`
  (`clinical_event`, `administrative`, or `unknown`), `lastModified`, `text`, and `metadata`.
  Consumers must not treat `date` as a clinical event date when `dateKind` is not
  `clinical_event`. Ranked records also carry a 1-based `rank`.
- **Excluded:** embeddings and backend scores are never returned.

Context mode adds a `tier` to every record. A record selected by the similarity tier carries its
original 1-based search `rank`, and keeps it when panel completion promotes it to the protected
`panel` tier, even though the slice itself remains in chart order. A search hit that a higher tier
already selected carries no `rank`. The
response returns `chartSize`, `chartTruncated`,
`effectiveTypes`, `withheldTypes`, `temporalApplied`, `chartSnapshotId`, and `sliceId`.
`withheldTypes` names every core type the caller holds no core read privilege for, whether or not
it was requested; those types are left out of `effectiveTypes` and the mandatory tier, so an empty
tier is never a type the caller was refused. The `chartSnapshotId`
fingerprints the complete chart materialization from which the selection was made. Consumers that
combine a full-chart ledger with a later context slice must require matching snapshot IDs and retry
or fail when they differ. The `sliceId` fingerprints the complete ordered
selection and its effective interpretation, so an external client can reject pages from different
context slices. It is not a full-chart snapshot, an HTTP cache validator, or a promise that the
underlying chart is complete. Context pages are question-dependent and are not cached.

For a full-chart page, the response has a strong page-specific `ETag`, which also changes with
the types withheld from the caller, and
`Cache-Control: private, no-cache, must-revalidate`. Send that token as `If-None-Match` on the
same page request: an unchanged page returns `304 Not Modified` with no clinical payload. The
`snapshotId` covers the materialized records and their completeness state, so a multi-page consumer
rejects pages whose snapshot does not match the first page. Ranked searches are intentionally
uncached windows.

The endpoint surfaces, but does not repair, projection completeness. Operational diagnosis and
repair remain the responsibility of `/indexingstatus`, `/drift`, and `/reindex`; ordinary reads do
not trigger a full patient rebuild.

```bash
curl -s -u patient-reader:secret \
  'https://your-server/openmrs/ws/rest/v1/querystore/patientrecord?patient=patient-uuid&limit=500'

curl -s -u patient-reader:secret \
  'https://your-server/openmrs/ws/rest/v1/querystore/patientrecord?patient=patient-uuid&mode=context&q=current%20medications&interpret=true&limit=100'
```

**Errors:** missing `patient` and `q`, a blank `patient`, invalid paging, or malformed parameters return `400`; an
unknown patient returns `404`; failed authentication/authorization returns `401`/`403`.
The `types`, `temporal`, and `interpret` parameters require `mode=context`; supplying
them on a full-chart or ranked read returns `400` instead of silently ignoring them.
Explicit context `types` must name registered serializers; unknown names return
`400`. Registered module types are accepted even if they have no bootstrapper.

---

## Patient-scoped endpoints: `/ws/rest/v1/querystore/patient/{uuid}/...`

Four endpoints for a client working inside one patient's chart, such as the O3 omnibar's chart
lookup. They differ from `/patientrecord` on purpose:

- **The patient is always in the path,** so every call reads in an access log as "this user looked
  at this patient".
- **There is no cross-patient mode and no full chart.** A page holds at most 50 records, and
  `offset` stops at 1000.
- **Each call asks core for the patient** (`PatientService.getPatientByUuid`) before touching the
  index, so whatever patient-level restriction a deployment applies to core's patient read applies
  here too. A uuid core doesn't return, a voided patient among them, is a `404`.
- **Privilege:** `Get Patients`, plus each type's core read privilege, as for `/patientrecord`
  (obs needs `Get Observations`, and so on). A type with no mapped privilege, such as one a module
  contributes, is never searched. Naming a type in `types` that the caller can't read, or that isn't
  registered, gets the same `403`, which doesn't echo the name. A caller who can read no registered
  type gets a `403` too.

Errors are `{"error": "..."}` with `400`, `403` or `404`. A server or backend message is never
echoed.

### POST `.../patient/{uuid}/warm`

Projects a never-indexed patient on a background thread, or retries one whose last projection
failed, and returns at once.

| Status | Body | Meaning |
|---|---|---|
| `200` | `{"status": "indexed"}` | Nothing to do. |
| `202` | `{"status": "projecting"}` | A projection started, or one is already running. |
| `503` + `Retry-After` | `{"status": "not_indexed" \| "failed"}` | Nothing could start: every projection slot is busy, or the daemon isn't up yet (`Retry-After: 5`), or a failed chart is still in its retry backoff (`Retry-After` is the backoff's remaining seconds). |

A `failed` chart is retried with a full re-projection, but only once its backoff has run out: 30
seconds after one failure, doubling with each failure in a row, up to an hour. A retry deletes the
chart first, so until that delete lands every search on the patient answers `projecting` with no
hits rather than rows that are about to go. An admin reindex does the same from the moment it is
asked for, and a patient merge's reindex of the surviving patient once its sync task gets to it.

### GET `.../patient/{uuid}/status`

`{"status": "indexed" | "projecting" | "not_indexed" | "failed"}`. A patient reads `projecting`
while any projection of it runs, and `failed` when its last one threw or left records out. The
projecting and failed states are held per JVM.

### GET `.../patient/{uuid}/recent`

The patient's newest records: `limit` (default 5, at most 50), `types` (comma-separated), and
`wait` (default `false`). A cold patient is warmed and answered `projecting` unless `wait=true`.

While a chart is `projecting`, a caller who can read every registered type gets the records of the
types whose indexing has finished, with the `projecting` status, plus `progress: {"done", "total"}`
counted in resource types. A type still indexing is left out: its records land 200 at a time,
earliest entered first, so its newest record so far can be an old one. Any other caller gets
`projecting` with no hits and no progress until the chart is indexed, because rows land type by
type, and their timing would show how much of an unreadable type the patient has.

A `failed` patient is answered `failed` with no hits. The warm a search makes retries it once its
backoff has run out, as `POST warm` does.

### GET `.../patient/{uuid}/search`

| Parameter | Values | Default |
|---|---|---|
| `q` | Up to 500 characters; required | |
| `mode` | `keyword` (BM25 only, no encoder call: for type-ahead) \| `hybrid` | `hybrid` |
| `types` | Comma-separated registered types | every type the caller can read |
| `sort` | `relevance` \| `recent` | `relevance` |
| `collapse` | `none` \| `concept` | `none` |
| `facets` | `resourceType` | none |
| `limit`, `offset` | 1–50, 0–1000 | 10, 0 |
| `wait` | `true` projects a cold patient first, within the slot wait | `true` |

The body is `{"status", "hits": [...]}`, with `groups` when `collapse=concept` and `facets` when
asked for. A hit carries `resourceType`, `resourceUuid`, `date`, `snippet` (the stored text) and
`score` (not comparable across queries), plus `conceptUuid`, `conceptName`, `valueNumeric` and
`units` when the record has them. A `projecting` chart is answered as for `recent`: the finished types' rows and `progress` only for a caller who can read every type, no hits otherwise. A `failed` chart gets no hits.

- **`collapse=concept`** groups hits by concept. Each group carries `count` and `latest` (that
  concept's newest value) and `recentValues` (its last five values with dates). Both come from the
  patient's whole chart, not only from the hits, because a relevance-ranked pool need not hold the
  newest value. A group whose concept's name or synonym is the query comes first.
- **`sort=recent` and facets** run over the keyword matches only, since a hybrid pool has no
  "matches" boundary. The facet counts are marked `approximate`.

```bash
curl -s -u admin:Admin123 \
  'https://your-server/openmrs/ws/rest/v1/querystore/patient/dd9836d7-1691-11df-97a5-7038c432aabf/search?q=cd4&mode=keyword&collapse=concept&limit=5'
```

See the ADR's "Consumer query API and REST surface" section for the design and what is still open.

---

## GET `/ws/rest/v1/querystore/indexingstatus`

Returns the per-resource-type bootstrap (initial-backfill) status, plus a single derived
`complete` flag answering **"is this deployment fully indexed?"**. A row written for another
`querystore.backend` counts as not started: the next bootstrap resets it, and the configured
backend holds none of its documents.

- **Privilege:** `Get Patients` — a `failureMessage` can contain internal record/patient
  identifiers, so it is gated like the query store's read API.
- **Request body:** none.

**Response `200`:**

```json
{
  "complete": false,
  "types": [
    {
      "resourceType": "obs",
      "status": "RUNNING",
      "documentsIndexed": 320795,
      "cursorDateChanged": "2006-05-25T12:41:31Z",
      "startedAt": "2026-05-30T19:35:29.849Z",
      "completedAt": null,
      "failureMessage": null,
      "backend": "lucene"
    },
    {
      "resourceType": "diagnosis",
      "status": "FAILED",
      "documentsIndexed": 0,
      "cursorDateChanged": null,
      "startedAt": "2026-05-29T13:31:01.404Z",
      "completedAt": null,
      "failureMessage": "FetchNotFoundException: Entity `org.openmrs.Patient` with identifier value `49` does not exist",
      "backend": "lucene"
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `complete` | `true` **only** when every currently registered type has a `COMPLETED` progress row. Any missing, `RUNNING`, `FAILED`, or `NOT_STARTED` type — or an empty registered-type set — yields `false`. This is the headline "fully indexed?" answer. |
| `types[].status` | `NOT_STARTED` \| `RUNNING` \| `COMPLETED` \| `FAILED`. A registered type with no persisted progress row is included as `NOT_STARTED`, so an interrupted bootstrap identifies what never began. |
| `types[].documentsIndexed` | Documents written for that type so far. |
| `types[].cursorDateChanged` | The backfill resume cursor (ascending `dateChanged`); records changed after this are not yet indexed. ISO-8601, or `null`. |
| `types[].startedAt` / `completedAt` | ISO-8601 timestamps, or `null`. |
| `types[].failureMessage` | Populated when `status` is `FAILED` (e.g. an orphaned row referencing a deleted patient). |
| `types[].backend` | The backend that row was written against (`lucene` \| `mysql` \| `elasticsearch`). |

```bash
curl -s -u admin:Admin123 \
  https://your-server/openmrs/ws/rest/v1/querystore/indexingstatus
```

---

## POST `/ws/rest/v1/querystore/reindex`

Re-indexes the read store in one of three scopes, selected by the request body. All are destructive,
expensive maintenance operations gated by **`Manage Global Properties`** (stricter than the read
endpoint's `Get Patients`).

### Per-patient — `{"patient": "<uuid>"}`

Forces a full re-projection of **one patient** — deletes that patient's read-store documents and
re-indexes every resource type from core — then reports the resulting document count. This is the
only no-restart way to repair a **partially-indexed** patient (e.g. one whose recent records
arrived via a SQL dump): the lazy cold-touch projection refuses such patients because they already
have *some* documents.

- **Synchronous:** runs in the request thread; latency scales with the patient's record count
  (each record is re-embedded). Bounded to one patient.
- **Bounded:** it runs in one of the per-patient projection slots (`querystore.projection.maxConcurrent`,
  default 4), waiting at most `querystore.projection.syncWaitSeconds` (default 10) for one. When
  none comes free it answers `503` with a `Retry-After` header and runs nothing.

**Response `200`:**

```json
{ "patient": "dd9836d7-1691-11df-97a5-7038c432aabf", "documentsIndexed": 154, "status": "indexed" }
```

If any record could not be re-projected (a type failed, or a record could not be embedded or
written), the call returns `500` with the same `patient` and `documentsIndexed` (what did project
stays indexed), `status: "failed"`, and an `error` saying records were left out; the counts are in
the server log. Full-chart reads of that patient then report `chartTruncated: true` until a
projection completes, or until a restart, since the mark is held in memory.

```bash
curl -s -X POST -u admin:Admin123 -H 'Content-Type: application/json' \
  -d '{"patient":"dd9836d7-1691-11df-97a5-7038c432aabf"}' \
  https://your-server/openmrs/ws/rest/v1/querystore/reindex
```

### Global — `{"scope": "all"}`

Launches the **full backfill** over every patient and resource type — the same scan the
`querystore.bootstrap.autostart` startup path runs — on a daemon thread, and returns immediately.
This is the no-restart way to kick off (or resume) the global bootstrap on a live, already-running
instance; previously it could only start at module startup. Poll
[`GET /indexingstatus`](#get-wsrestv1querystoreindexingstatus) until `complete` is `true`.

- **Asynchronous:** a full-corpus scan can't run in a request thread, so the call returns `202
  Accepted` and the work proceeds in the background. Overlapping `scope:"all"` requests collapse to
  a single in-flight run via an in-flight guard in the launcher; even if two runs did overlap, the
  per-resource-type locks keep the progress bookkeeping safe.
- **Opt-in by design:** the global scope is requested *explicitly* with `scope:"all"` (matched
  case-insensitively), never by omitting `patient` — an absent field overlaps with a malformed
  request, and the global scan is the most expensive operation in the module.

**Response `202`:**

```json
{ "accepted": true }
```

```bash
curl -s -X POST -u admin:Admin123 -H 'Content-Type: application/json' \
  -d '{"scope":"all"}' \
  https://your-server/openmrs/ws/rest/v1/querystore/reindex
```

### Per-type — `{"scope": "type", "resourceType": "<type>"}`

Reconciliation remediation: forces a full re-walk of **one resource type** from core to correct
drift surfaced by [`GET /drift`](#get-wsrestv1querystoredrift), without the cost of a global
rebuild. Resets that type's bootstrap cursor and re-scans it from the start, so records the original
scan skipped (poison rows) or never saw (lost events, post-bootstrap arrivals before the cursor) are
picked up. Poll [`GET /indexingstatus`](#get-wsrestv1querystoreindexingstatus) for that type's
status; re-check `GET /drift` afterward.

- **Asynchronous:** a full single-type scan can't run in a request thread, so the call returns `202
  Accepted` and the work proceeds on a daemon thread.
- **Re-walk only:** corrects **under-indexing** (positive drift — the common case). It does **not**
  delete *stale extras* (negative drift: documents whose core record was voided/deleted but never
  evented out), since the scan only visits live core records.
- **Validated:** `resourceType` is checked against the registered indexed types; an unknown value is
  rejected with `400` synchronously, rather than a `202` that fails silently on the daemon thread.

**Response `202`:**

```json
{ "accepted": true, "resourceType": "obs" }
```

```bash
curl -s -X POST -u admin:Admin123 -H 'Content-Type: application/json' \
  -d '{"scope":"type","resourceType":"obs"}' \
  https://your-server/openmrs/ws/rest/v1/querystore/reindex
```

### Errors

| Status | Body | When |
|---|---|---|
| `400` | `{"error": "patient or scope (\"all\" or \"type\") is required"}` | neither `patient` nor `scope` supplied |
| `400` | `{"error": "Unknown scope '<x>'; supported scopes are \"all\" and \"type\""}` | `scope` set to anything other than `all` or `type` |
| `400` | `{"error": "Specify only one of patient, scope:\"all\", or scope:\"type\" + resourceType"}` | `scope:"all"` supplied together with `patient` or `resourceType` (ambiguous) |
| `400` | `{"error": "Specify either patient or scope:\"type\", not both"}` | both `patient` and `scope:"type"` supplied (ambiguous) |
| `400` | `{"error": "scope:\"type\" requires a resourceType"}` | `scope:"type"` without a `resourceType` |
| `400` | `{"error": "Unknown resourceType '<x>'"}` | `scope:"type"` with a `resourceType` that is not a registered indexed type |
| `503` | `{"error": "Cannot start reindex: the bootstrap daemon is not yet available"}` | `scope:"all"` requested while the module's daemon token is unavailable — normally a misconfiguration, since the token is wired during module startup, before the server serves requests |
| `503` | `{"error": "Cannot start re-sync: the bootstrap daemon is not yet available"}` | `scope:"type"` requested while the daemon token is unavailable (same cause as above) |

**Semantics & caveats:**

- **Delete-before-reproject, under a per-patient lock** (per-patient scope). The delete and
  re-projection are atomic with respect to the lazy cold-touch projection (they share the same
  per-patient lock), so a concurrent first-touch can't interleave with the delete.
- **Transient partial reads** (per-patient scope). A concurrent search for the *same* patient may
  briefly observe partial or empty results while the rebuild is in flight (the read path's existence
  probe runs outside the lock). The full chart is restored by the time this call returns. Avoid
  triggering a reindex during active charting on that patient.
- **Concurrent bridge writes converge.** A live `saveObs` (etc.) during either scope's reindex is
  reconciled by the version-protection invariant (newer write wins, older dropped) — no corruption.
- **Single-type backfill.** To advance just one resource type in-process (e.g. retry a `FAILED`
  type after fixing its data), `BootstrapService.bootstrap(resourceType)` is available on the Java
  service; only the per-patient and `scope:"all"` triggers are exposed over REST.
