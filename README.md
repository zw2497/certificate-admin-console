# Certificate Admin Console

## Start locally

From the repository root, run `sh start.sh` with Python 3.11+ and either Node.js 20.x from 20.19 onward or Node.js 22.12+. The command installs declared dependencies, builds React, initializes the SQLite demo database, and starts threaded Flask on `http://127.0.0.1:5000`. Reruns preserve the existing database. Set `CERT_PORT` to override the port or `CERT_DATABASE` to use a separate SQLite file. The default is `data/demo.sqlite3`.

| Tenant | Admin | Demo token | Safety 101 course ID | Alex Lee certificate ID |
| --- | --- | --- | --- | --- |
| East (`Australia/Sydney`) | `alice@east.test` | `demo-east` | `1` | `1` |
| West (`Australia/Perth`) | `bob@west.test` | `demo-west` | `2` | `2` |

Select Alice or Bob in the browser’s **Demo actor** menu. For direct API calls, send the corresponding bearer token. This request lists certificates as Alice.

```sh
curl -i -H 'Authorization: Bearer demo-east' http://127.0.0.1:5000/api/certificates
```

Each tenant has an already-certified Alex Lee, a completed Jamie Chen enrollment eligible for issuance, and an incomplete Sam Rivera enrollment. The seeded East and West certificates use distinct serials and the same UTC issuance instant, with an issuance audit event for each.

## Generate the stress database

```sh
.venv/bin/python -m backend.seed_stress data/stress.sqlite3
```

The generator creates exactly 100,000 East certificates and one West control in a new SQLite file. It refuses existing files and the default or configured demo database path. A search for `lee` matches 80,000 East rows, with ties on all four issue dates. The others exercise exclusion. The West control also matches the search. To inspect the dataset in the app, run `CERT_DATABASE=data/stress.sqlite3 sh start.sh`.

## Run the tests

From the repository root, install the test dependencies in a fresh virtual environment or reuse the one created by `sh start.sh`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt

# Full suite, including the live A6 test when loopback is available
.venv/bin/python -m pytest -q -rs

# All tests that run without a listening port
.venv/bin/python -m pytest -q -m 'not performance'

# One scenario, or one test within it
.venv/bin/python -m pytest -q backend/tests/test_a4.py
.venv/bin/python -m pytest -q backend/tests/test_a4.py::test_a4_late_audit_failure_rolls_back_the_entire_operation

# Performance test alone, with timings and the overlap timeline on success
.venv/bin/python -m pytest -q -s -rs -m performance
```

Each test creates its own file-backed SQLite database. The performance test starts its own threaded Flask server on an ephemeral loopback port and creates a temporary stress database. Run it on a machine that permits loopback connections to measure A6. To build the frontend separately after installing its dependencies, run `npm --prefix frontend run build`.

## Reproduce acceptance scenarios

Run each file with `.venv/bin/python -m pytest -q <file>`. The scenarios follow section 4 of the original assessment brief and the [API contract](DESIGN.md#api-and-ui-contracts). They use the API and inspect persisted state where required.

| Scenario | Test file | Reproduction and expected results |
| --- | --- | --- |
| A1 · Tenant isolation | `backend/tests/test_a1.py` | As Bob, search lists and exports for the shared Alex Lee name, then for East's serial. Only the West row is visible. Bob gets the same 404 for East detail as for a missing ID. Bulk-issue East's course as Bob and verify 404 with no certificate, audit, or request writes. SQLite also rejects cross-tenant course and learner references. |
| A2 · Retry safety | `backend/tests/test_a2.py` | As Alice, submit the same key and course sequentially, then in a separate fixture with two concurrent callers. Check identical responses, one stored request, and one certificate and audit per eligible learner. Verify replay on a fresh client after discarding the initial response. |
| A3 · Key misuse | `backend/tests/test_a3.py` | As Alice, successfully use a key for Safety 101 and reuse it with another valid East course containing an eligible learner. Check 409 with both the original stored result and database rows intact. The original payload replays and the second course succeeds with a fresh key. |
| A4 · Learner outcomes | `backend/tests/test_a4.py` | Issue Safety 101 as Alice. Jamie is issued a certificate, Alex is skipped as already certified, and Sam is skipped as incomplete. Reissue with another key and check for zero additional writes to certificates or audits. Also verify a revoked certificate blocks reissuance, a real serial conflict affects just one learner, and a later audit failure rolls back earlier writes and the stored result. |
| A5 · DST and local date | `backend/tests/test_a5.py` | Retrieve each seeded certificate as its own admin. For the same UTC instant, East displays Jan 11 at 00:30 with UTC+11, and West displays Jan 10 at 21:30 with UTC+08. Verify each CSV date, list and export ordering across local midnight and calendar-date ties, and distinguish the two 02:30 times when Sydney clocks fall back. |
| A6 · Export growth | `backend/tests/test_a6.py` | Verify CSV filtering, quoting, and ordering across list pages on small fixtures. A1 also checks empty CSV output. Run the performance command above for the 100,000-row database. Compare two filtered CSVs with the independent expected rows and stable tie order, each within 60 seconds through the last byte. While the first stream is paused after data begins, fetch a valid list page on a separate HTTP connection and then let the export finish. The harness also checks and times all 100,000 rows unfiltered. |
| A7 · Revocation audit | `backend/tests/test_a7.py` | Revoke Alice's seeded East certificate twice. Both responses show revoked and exactly one revocation event is attributed to Alice. Repeat concurrently on a fresh fixture. Check that Bob cannot revoke the East certificate. |

## Verification and submission status

On 2026-12-15, all 27 acceptance tests passed from a clean Git archive, including A6 over live HTTP. Two filtered exports of 80,000 rows took 0.107 s and 0.093 s, and the unfiltered 100,000-row export took 0.107 s. The separate list request completed at 0.014995 s, before the harness released the first export at 0.015009 s. A separate live HTTP check also verified matching responses and single audit events under concurrent issuance and revocation.

The startup command installed the declared dependencies in the clean archive, built the frontend, and served it from a fresh demo database. Running the documented stress generator produced a separate database that passed SQLite integrity and foreign-key checks. The initial demo database’s checksum stayed unchanged. A Chromium smoke check covered actor switching, search and sort, loading, empty and error states, pagination, bulk submission protection and outcomes, revocation confirmation, authenticated CSV download, and the mobile-width layout.

No core defect was observed in these checks. The app uses a local demo server and fixed demo actors. See the [decision and verification log](ai/decision-log.md), [session index](ai/session-index.csv), and [evidence declaration](ai/completeness.md). Final submission still requires the candidate’s written answers, repository URL, and final commit SHA.
