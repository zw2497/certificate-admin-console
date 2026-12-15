# Design decisions and verification

These decisions address the assessment brief’s A1–A7 scenarios and Section 5 evidence requirements. Commit IDs resolve in the local repository with `git show`.

## Tenant ownership and local dates

The approved design makes learners and courses tenant-owned. The review clarified that matching demo names imply no shared identity and narrowed uniqueness rules where an entity ID already identifies the tenant. We retained composite parent keys so SQLite can enforce same-tenant references. We kept the UTC issuance instant and stored the tenant-local calendar date for list sorting and CSV.

- **Session** [01a278d8-aea3-7800-863b-1dfcce8e4a3d](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L100)
- **Evidence** [A1](../backend/tests/test_a1.py) checks query isolation and rejects cross-tenant references. [A5](../backend/tests/test_a5.py) checks local dates, sorting, and Sydney’s repeated DST hour.
- **Commits** `e73e34f` schema, `979661f` reads, `feeca7c` tests.

## Atomic issuance, replay, and revocation

We accepted one SQLite write transaction for certificates, audit events, and the stored bulk result so concurrent retries can replay a committed outcome. The review narrowed savepoint recovery to a generated serial collision. An audit write failure rolls back the entire operation. Revocation records its audit event only on the first status change.

- **Session** [01a278d8-aea3-7800-863b-1dfcce8e4a3d](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L100)
- **Evidence** [A2](../backend/tests/test_a2.py), [A3](../backend/tests/test_a3.py), [A4](../backend/tests/test_a4.py), and [A7](../backend/tests/test_a7.py) verify replay, key conflicts, collision recovery, rollback, and one revocation audit event. A [Chromium check](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L628) confirmed that a retry after a dropped response reused the original key.
- **Commits** `3dab9ca` write paths, `e8b8480` UI retry, `feeca7c` tests.

## Stream CSV within the Flask request

We kept export in the existing Flask process. A dedicated SQLite WAL read connection streams batches while another server thread can serve the list. The review clarified stream cleanup and chose a bearer-authenticated browser fetch. The browser buffers the download as a Blob, which keeps the demo workflow simple at the tested size.

- **Session** [01a278d8-aea3-7800-863b-1dfcce8e4a3d](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L100)
- **Evidence** [A6](../backend/tests/test_a6.py) compares the ordered CSVs with independent expected rows. Two filtered exports took 0.107 s and 0.097 s, and the full 100,000-row export took 0.098 s. Chromium also verified the bearer header and West-only CSV content.
- **Commits** `979661f` streaming, `e8b8480` authenticated download, `feeca7c` tests.

## Require proof of live export overlap

The review required a second HTTP client to complete a list request while the first export was paused after delivering data. During implementation, Werkzeug surfaced a sandbox bind denial as `SystemExit`. We corrected the fixture to recognize that underlying permission error. The performance assertions remained in place, and the test agent tightened the event ordering check.

- **Sessions** [01a278d8-aea3-7800-863b-1dfcce8e4a3d](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L332) and [01a278e9-7888-7c02-8a50-e5d4bd328790](sessions/01a278e9-7888-7c02-8a50-e5d4bd328790.jsonl#L99)
- **Evidence** After loopback access was restored, the [live run](sessions/01a278d8-aea3-7800-863b-1dfcce8e4a3d.jsonl#L558) recorded list completion at 0.014054 s and export release at 0.014069 s. All 27 tests passed with no skips.
- **Commits** `a0d94e2` permission-error handling, `1000c23` overlap assertion, `7fb8dd2` verification record.
