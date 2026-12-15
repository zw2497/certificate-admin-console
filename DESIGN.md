# Certificate Admin Console System Design

## Scope and business assumptions

Use React, Flask, and a file-backed SQLite database. Flask serves the built UI and API from one origin. One documented command installs declared dependencies, builds the UI, initializes demo data, and starts the app. Bulk issuance and revocation run within their API requests. CSV export is a streamed response.

- **Tenant ownership.** Each learner and course belongs to exactly one tenant for its lifetime. A learner record represents that tenant’s participant, and a course record represents that tenant’s offering. Matching names or course titles across tenants imply no shared identity or enrollment. The demo has no shared catalog, cross-tenant enrollment, or tenant transfers.
- **Demo actors.** East uses `Australia/Sydney` and `alice@east.test`. West uses `Australia/Perth` and `bob@west.test`. Each tenant has `Safety 101`, a learner named Alex Lee, and completed, incomplete, and already-certified enrollment examples. The selector offers both seeded admins using documented demo tokens.
- **Eligibility and dates.** A completed enrollment can receive one certificate. Revocation is terminal and the enrollment stays ineligible for reissuance. Tenant time zones are fixed for the demo. Store the UTC issuance time and the tenant-local calendar date at issuance. Detail displays local time with its offset. List date sorting and CSV use the local calendar date.
- **Required UI.** The certificate list supports actor selection, search, sort, pagination, and loading, empty, and error states. Bulk issue has a course selector, pending status, duplicate-submit protection, and per-learner results. Detail shows certificate fields and requires revocation confirmation. Export uses the current search and sort across all matching rows.
- **Optional work.** The brief permits automated verification but requires README reproduction steps for A1–A7. This design uses focused checks for concurrency and export timing. An audit-history UI and progress polling are outside this design.

## System invariants

1. The token determines the admin and tenant. Every resource query uses the resulting tenant scope. Cross-tenant references also fail database constraints.
2. An enrollment has at most one certificate. Each committed issuance has one issuance audit event. Revocation changes status once and creates one revocation audit event in the same transaction.
3. A committed bulk key binds one admin to one normalized payload and stored result. Matching retries replay that result without additional writes. A different valid in-tenant payload produces `409`.
4. List and export use the same search and ordering rules. Certificate ID breaks sort ties. Each export reads one snapshot, and repeated exports have the same order when the data is unchanged.
5. The large-data fixture uses a separate database. Starting the quick-start app again preserves its current demo state.

## Database schema

Entity IDs are unique across all tenants **within their own table**. Use integer primary keys and `NOT NULL` for the listed fields. Store timestamps as ISO 8601 UTC text and local dates as `YYYY-MM-DD`.

| Table | Columns and constraints |
| --- | --- |
| `tenants` | `id` PK, `name`, `timezone` as an IANA identifier |
| `admins` | `id` PK, `tenant_id` FK to `tenants`, `email`, `demo_token` unique for actor lookup |
| `courses` | `id` PK, `tenant_id` FK to `tenants`, `title` |
| `learners` | `id` PK, `tenant_id` FK to `tenants`, `name` |
| `enrollments` | `id` PK, `tenant_id`, `course_id`, `learner_id`, `status` constrained to `INCOMPLETE` or `COMPLETED`. Unique `(course_id, learner_id)`. |
| `certificates` | `id` PK, `tenant_id`, `enrollment_id` unique, `serial_number` unique, `issued_at_utc`, `issued_local_date`, `status` constrained to `ACTIVE` or `REVOKED`. |
| `certificate_audit` | `id` PK, `tenant_id`, `certificate_id`, `admin_id`, `event_type` constrained to `ISSUED` or `REVOKED`, `occurred_at_utc`. Unique `(certificate_id, event_type)`. |
| `bulk_issue_requests` | `admin_id`, `idempotency_key`, `tenant_id`, `course_id`, `result_json`, `created_at_utc`. Composite PK `(admin_id, idempotency_key)`. The validated `course_id` is the entire normalized payload. |

Use `(tenant_id, referenced_id)` foreign keys for enrollment → course and learner, certificate → enrollment, audit → certificate and admin, and bulk request → admin and course. Retain `UNIQUE (tenant_id, id)` on `courses`, `learners`, `enrollments`, `certificates`, and `admins` because SQLite requires a matching unique parent key for each composite foreign key. The composite keys enforce ownership even when the referenced ID exists under a different tenant. Direct tenant foreign keys on the three tenant-owned parent tables anchor the remaining ownership chains. Use the default restrictive foreign-key behavior. [SQLite foreign-key support](https://sqlite.org/foreignkeys.html)

Global entity IDs already imply the tenant in enrollment uniqueness, certificate-per-enrollment uniqueness, audit event uniqueness, and idempotency key scope. The table uses the narrower keys for those rules. Learner names, course titles, admin emails, and tenant names are labels in this demo. The enrollment unique index also supports course lookup by its leading `course_id`. Add `(tenant_id, issued_local_date, id)` on certificates for default ordering. Measure search and joined-name sort on the stress fixture before adding indexes.

## API and UI contracts

Every API request uses `Authorization: Bearer <demo-token>`. Resolve the token on the server before accessing tenant data. JSON errors have shape `{"error":{"code":"...","message":"..."}}`.

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /api/courses` | No parameters | `200 {"items":[{"id":1,"title":"Safety 101"}]}` scoped to the actor |
| `GET /api/certificates` | Shared search and sort fields below, plus `page` ≥ 1 and `pageSize` 1–100. Defaults are page 1 and size 25. | `200 {"items":[Certificate],"page":1,"pageSize":25,"total":42}`. An out-of-range page has empty `items`. |
| `GET /api/certificates/{id}` | Positive integer ID | `200 Certificate` |
| `POST /api/certificates/bulk-issue` | `Idempotency-Key` header of 1–128 characters and JSON body `{"courseId":1}`. Reject unknown body fields. | `200 BulkResult` for a new operation or matching replay |
| `POST /api/certificates/{id}/revoke` | Positive integer ID and empty body | `200 Certificate` with `REVOKED` status, including on repeat |
| `GET /api/certificates/export.csv` | Shared search and sort fields | `200 text/csv; charset=utf-8` with attachment filename `certificates.csv`. Columns are `learner_name,course_title,serial_number,issue_date`. The header is present for empty results. |

The list and export accept optional `q`, `sort` (`issueDate`, `learnerName`, or `serialNumber`), and `direction` (`asc` or `desc`). Default order is `issueDate desc`. Trim `q` and use it as a literal substring on learner name or serial number, with ASCII case-insensitive matching. Escape wildcard characters, bind search values, and map sort names to fixed SQL expressions. Apply the requested direction to both the primary sort field and the ID tie-breaker. Use normal CSV quoting for delimiters, quotes, and newlines.

```text
Certificate {
  id: integer
  serialNumber: string
  courseTitle: string
  learnerName: string
  issuedLocalDate: string       // YYYY-MM-DD
  issuedLocalDateTime: string   // ISO 8601 with UTC offset
  status: "ACTIVE" | "REVOKED"
}

BulkResult {
  courseId: integer
  outcomes: [{
    learnerId: integer
    learnerName: string
    status: "issued" | "skipped" | "failed"
    certificateId: integer | null
    reason: "incomplete" | "already_certified" | "issuance_failed" | null
  }]
}
```

Return outcomes in learner ID order. Error codes are `401 invalid_actor`, `400 invalid_request`, `404 not_found` for missing or out-of-scope IDs, `409 idempotency_conflict`, `503 database_busy`, and `500 internal_error`. Check course visibility before comparing bulk keys so foreign IDs consistently return `404`. A new bulk submission gets a fresh key. A retry after a timeout or ambiguous failure uses the original key. Switching actors clears tenant-specific state and cancels or discards pending responses from the previous actor.

**Authenticated download.** The UI uses same-origin `fetch` with the selected actor’s bearer header and current search and sort. It checks the response status, reads the successful response as a Blob, triggers a download through an object URL, and revokes that URL after handing it off to the browser. Tokens stay out of URLs. Network or body-read failures show an export error without offering a file. The server streams in bounded batches. The browser buffers the CSV for the Blob, which is an explicit tradeoff for the assessment dataset.

## SQLite runtime and transaction boundaries

**Runtime.** Use a local SQLite file and one threaded Flask server process bound to loopback for the demo, with debug and the reloader disabled. A streaming request occupies one request thread while a list request can run in another. Use one connection per request or stream, owned by its handling thread. Initialize the database and enable `journal_mode=WAL` before serving, and verify that SQLite reports WAL mode. On every connection enable `foreign_keys=ON`, set `busy_timeout=5000` milliseconds and `synchronous=FULL`, and use explicit SQL transaction boundaries with driver-managed implicit transactions disabled. Keep the default WAL checkpoint policy. WAL permits concurrent readers and writers, while SQLite still serializes writers. [SQLite pragmas](https://sqlite.org/pragma.html), [SQLite WAL](https://sqlite.org/wal.html), [SQLite transactions](https://sqlite.org/lang_transaction.html)

**Bulk issue.** Authenticate, validate, and authorize the course. Start `BEGIN IMMEDIATE` before reading the key or enrollment eligibility. Under the write lock, replay the stored result for a matching key or return `409` for a payload mismatch. For a new key, read enrollments in learner ID order. Skip incomplete and already-certified enrollments. For each eligible learner, insert the certificate and issuance audit. Persist the result in the same transaction and return success only after commit. Another same-key request waits for the writer, then reads the committed result. A different key is subject to the same eligibility and uniqueness rules.

**Savepoint recovery.** The sole recoverable learner-level write failure in this design is a generated serial colliding with an existing serial. Handle it at the certificate insert with a conflict target limited to `serial_number`, roll back and release that learner’s savepoint, and record `failed` with `issuance_failed`. Verify this path by supplying a known duplicate serial for one learner in a test. An unexpected uniqueness error, foreign-key or check violation, audit write failure, or database exception aborts the entire operation. A failed savepoint rollback or release also aborts the operation. There is no generic catch-and-continue path.

**Write failures.** On an error during begin, writes, or commit, roll back if the transaction is still active and close the connection. If rollback itself fails, log it and discard the connection. Return `503 database_busy` when SQLite reports `SQLITE_BUSY` after the configured wait or on commit. Return `500 internal_error` for unexpected failures and log the underlying error server-side. Avoid retrying statements inside a failed transaction. If the client loses the commit response, replaying the same key on a fresh request resolves whether the operation committed. [SQLite result codes](https://sqlite.org/rescode.html), [SQLite transaction errors](https://sqlite.org/lang_transaction.html)

**Revocation.** Begin an immediate write transaction, select the certificate within the actor’s tenant, and conditionally update `ACTIVE` to `REVOKED`. Insert a revocation audit event only if the update changes a row. Commit before returning the current certificate. Concurrent repeats serialize and return the revoked state.

**List and export.** Use a short read transaction for list count and page. For export, authenticate and validate before opening a dedicated read connection. Start a read transaction and execute the query before sending headers so setup errors can still return JSON. The response iterator owns the cursor and connection and emits CSV in batches of up to 1,000 rows. Close the cursor, end the read transaction, and close the connection on completion, error, or disconnect. Register response-close cleanup for a stream that never begins iterating, with cleanup safe to invoke twice. A failure after headers aborts the body and is logged. The export does not keep a normal request connection or a write transaction open. A slow client can hold its read snapshot open and delay WAL checkpoint progress until cleanup. [SQLite WAL](https://sqlite.org/wal.html)

## Acceptance verification

Document the quick-start command, demo tokens, stress-data command, and these reproduction steps in the README once implemented.

| Case | Verification and pass criteria |
| --- | --- |
| **A1 · Tenant isolation** | Use distinct serials for East and West alongside the shared `Safety 101` and Alex Lee labels. As Bob, check list and export against the expected West serials. Request an East detail ID and bulk issue against the East course. Both return `404`. Confirm neither tenant gains any certificate or audit event from the rejected requests. In a direct database check, try inserting a cross-tenant enrollment and confirm the composite foreign key rejects it. |
| **A2 · Retry safety** | Run sequential same-key requests on a fresh fixture. On a second fresh fixture, send two same-key requests and use a test-only barrier outside the write path to observe the second reaching transaction entry while the first holds the write lock. Both return `200` with identical results. Assert one stored operation and exactly one certificate and issuance audit event per eligible learner. Discard a success response and confirm replay still returns the committed result. |
| **A3 · Key misuse** | Commit an issue request, then reuse its key against a different valid course in the same tenant. Assert `409`, unchanged certificate and audit counts, and exact replay with the original course. |
| **A4 · Learner outcomes** | Seed a completed eligible enrollment, an incomplete enrollment, and an already-certified enrollment. Check the exact outcomes and reasons, plus one new certificate and one issuance audit event. In a focused test, force a generated serial collision for one eligible learner and verify a later learner can still be issued a certificate. Force an audit write failure in a separate test and verify the entire operation rolls back, including its stored result. |
| **A5 · DST and local date** | Seed `2026-01-10T13:30:00Z` for both tenants. Expect East at `2026-01-11 00:30` and West at `2026-01-10 21:30`, with the corresponding CSV dates. Add timestamps across local midnight and equal local dates with IDs in a different order from their UTC times to verify date sorting and tie-breaking. |
| **A6 · Export growth** | Create 100,000 East certificates in a separate database, including ties and search matches and nonmatches, plus West control rows. Time two identical authenticated filtered exports from request start through the final byte. Each must finish within 60 seconds. Parse both CSVs and compare columns and ordered serials with independent fixture expectations. Also record the unfiltered 100,000-row export time. Use the overlap procedure below on the first filtered download. |
| **A7 · Revocation audit** | Revoke one active East certificate twice and assert both responses show `REVOKED` and exactly one revocation audit event is attributed to Alice. Repeat with two concurrent requests on a fresh certificate. |

**A6 overlap procedure.** Use two independent HTTP clients against the same threaded server and database. In the verification harness only, wrap the first export’s response iterator and pause it after sending the first data batch, while the query snapshot is open. After the export client receives CSV data, send the list request as Alice on the second connection. Require the list response to return `200` with a valid page before releasing the export iterator. Record the first-batch receipt, list start and completion, gate release, and export completion in one harness timeline. A missing event, a gate timeout, or a list response after export completion fails the overlap check. Include the time spent waiting for the list in the first export’s 60-second limit. Run the second export with no gate. The harness adds no application endpoint or production code path.

### Test harness integration

The A2 race test uses a SQLite trace callback in the test harness to observe transaction entry and pause the first caller at its certificate insert while it holds the write lock. It leaves the actual connection, transaction, and writes in place.

A4's collision test sets the Flask app config value `CERTIFICATE_SERIAL_FACTORY` to a zero-argument callable. Call it once per eligible learner when configured and use the normal serial generator otherwise. The test supplies a serial already in SQLite and then a unique one. The audit rollback test uses a SQLite trigger on the fixture database.
