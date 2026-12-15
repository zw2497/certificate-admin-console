# Design decisions and verification

## Accept SQLite transactions for issuance and replay

The design uses a single `BEGIN IMMEDIATE` transaction for the issuance result, certificates, and audit events. Keeping all three together means a retry can recover a committed result after a lost response, and a failed audit insert can roll back the entire operation. The candidate approved this design before implementation.

- Session `01a278d8-aea3-7800-863b-1dfcce8e4a3d`
- Commit `3dab9ca` implements issuance, replay, and revocation. Test commit `feeca7c` provides A2, A3, A4, and A7.
- Verification covered concurrent same-key requests, payload conflicts, audit failure and rollback, and replay after discarding a response. A live HTTP check also sent two requests per mutation and verified matching responses and one resulting audit event per state change. In Chromium, the server committed a bulk request whose response was deliberately dropped. The retry reused its original key and returned the committed result.

## Correct how the live test reports a denied socket

The original A6 fixture assumed a bind permission error would leave Werkzeug as an `OSError`. Werkzeug wrapped it in `SystemExit`, causing an error at test setup while the sandbox denied loopback. The fixture now skips only if the underlying error is explicitly `EPERM` or `EACCES`. The CSV, timing, and overlap assertions stayed in place. The test agent later tightened the overlap timeline to show the server had paused the first response before the export client observed its first data.

- Sessions `01a278d8-aea3-7800-863b-1dfcce8e4a3d` and `01a278e9-7888-7c02-8a50-e5d4bd328790`
- Commits `a0d94e2` and `1000c23`
- Verification reproduced the setup error, observed the intended skip under restricted access, and then ran the same live test successfully when loopback access became available. The final full run had no skips.

## Keep CSV export in the request path

The Flask response streams batches from a dedicated SQLite read connection. The list and export share predicates and ordering. The React client attaches the selected actor's bearer header and downloads the completed response as a Blob. This keeps the app to one process and one database, with client-side buffering for the assessment-sized file.

- Session `01a278d8-aea3-7800-863b-1dfcce8e4a3d`
- Commits `979661f` and `e8b8480`
- Live A6 compared two 80,000-row filtered CSVs and the 100,000-row unfiltered CSV against independently computed rows. The filtered exports took 0.107 s and 0.097 s, and the unfiltered export took 0.098 s. The first data reached the client at 0.002633 s. The separate list request finished at 0.014054 s, before the server released the export at 0.014069 s. Chromium verified the bearer header, filters, download name, and West-only CSV content.

## Final verification record

- The initial scaffold run had four passes, 22 expected failures at stubbed routes, and one live test unavailable under sandbox restrictions. The read increment passed its 12 targeted tests. The mutation increment passed all 17 targeted tests.
- The final live suite ran with `.venv/bin/python -m pytest -q -s -rs` and passed all 27 tests.
- `sh start.sh` resolved declared dependencies, built Vite assets, initialized an isolated SQLite demo database, and served the UI and API over loopback. The Chromium smoke script verified list states, actor changes, search, sorting, pagination, issuance outcomes and duplicate-submit protection, revocation confirmation, and CSV download. The smoke script was run from a temporary directory and did not alter the acceptance suite.
