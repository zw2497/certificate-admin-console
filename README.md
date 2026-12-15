# Certificate Admin Console

## Start locally

From the repository root, run `sh start.sh` with Python 3.11+ and either Node.js 20.x from 20.19 onward or Node.js 22.12+. The command installs declared dependencies, builds React, initializes the SQLite demo database, and starts threaded Flask on `http://127.0.0.1:5000`. Reruns preserve the existing database. Set `CERT_PORT` to override the port or `CERT_DATABASE` to use a separate SQLite file. The default is `data/demo.sqlite3`.

## Scaffold API

The API routes in [DESIGN.md](DESIGN.md) accept a demo bearer token and return a JSON `501 not_implemented` response. Missing or invalid tokens return `401 invalid_actor`. The UI currently serves a placeholder page. Workflow input validation, certificate operations, CSV streaming, and the large-data fixture are pending.

| Tenant | Admin | Demo token | Seeded course ID | Seeded certificate ID |
| --- | --- | --- | --- | --- |
| East | `alice@east.test` | `demo-east` | `1` | `1` |
| West | `bob@west.test` | `demo-west` | `2` | `2` |

```sh
curl -i -H 'Authorization: Bearer demo-east' http://127.0.0.1:5000/api/certificates
```

Each tenant has Safety 101 with an already-certified Alex Lee, a completed Jamie Chen enrollment, and an incomplete Sam Rivera enrollment. Both seeded certificates include an issuance audit event.

## Test infrastructure

After creating `.venv` with the startup command, install and run pytest from the repository root.

```sh
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest
```

Place tests in `backend/tests/test_*.py`. The `app` fixture creates a fresh, seeded SQLite file per test. The `client` fixture wraps that app with Flask’s test client. For live HTTP and concurrency checks, launch `python -m backend` with `CERT_DATABASE` pointing to an isolated file and `CERT_PORT` set to the desired local port. This scaffold has no collected tests yet. See [DESIGN.md](DESIGN.md#acceptance-verification) for A1–A7 verification plans.
