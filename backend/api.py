import json
import sqlite3
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, g, request

from .certificates import (
    CERTIFICATE_FIELDS,
    MAX_ID,
    SORT_COLUMNS,
    certificate_json,
    find_certificate,
    list_query,
    open_export,
    tenant_zone,
)
from .db import get_db, transaction
from .issuance import audit, issue_course, utc_text

api = Blueprint("api", __name__, url_prefix="/api")


def error_response(code, message, status):
    return {"error": {"code": code, "message": message}}, status


@api.before_request
def resolve_actor():
    authorization = request.authorization
    if authorization and authorization.type == "bearer" and authorization.token:
        g.actor = get_db().execute(
            "SELECT id, tenant_id FROM admins WHERE demo_token = ?",
            (authorization.token,),
        ).fetchone()
        if g.actor is not None:
            return

    return error_response("invalid_actor", "A valid demo bearer token is required.", 401)


@api.errorhandler(sqlite3.Error)
def database_error(error):
    if (getattr(error, "sqlite_errorcode", 0) & 0xFF) == sqlite3.SQLITE_BUSY:
        return error_response("database_busy", "The database is busy. Try again.", 503)
    current_app.logger.exception("Database operation failed")
    return error_response("internal_error", "The request could not be completed.", 500)


def invalid_request(message):
    return error_response("invalid_request", message, 400)


def not_found():
    return error_response("not_found", "Resource not found.", 404)


def search_query():
    sort = request.args.get("sort", "issueDate")
    direction = request.args.get("direction", "desc")
    if sort not in SORT_COLUMNS or direction not in ("asc", "desc"):
        raise ValueError("Invalid sort field or direction.")
    return list_query(g.actor["tenant_id"], request.args.get("q", "").strip(), sort, direction)


def positive_integer(name, default):
    value = request.args.get(name, default)
    if not value.isascii() or not value.isdecimal() or (number := int(value)) < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return number


@api.get("/courses")
def list_courses():
    courses = get_db().execute(
        "SELECT id, title FROM courses WHERE tenant_id = ? ORDER BY title, id", (g.actor["tenant_id"],),
    )
    return {"items": [dict(course) for course in courses]}


@api.get("/certificates")
def list_certificates():
    try:
        fields, params, ordering = search_query()
        page = positive_integer("page", "1")
        page_size = positive_integer("pageSize", "25")
    except ValueError as error:
        return invalid_request(str(error))
    if page_size > 100:
        return invalid_request("pageSize must be between 1 and 100.")

    offset = (page - 1) * page_size
    db = get_db()
    items = []
    with transaction(db):
        total = db.execute("SELECT count(*)" + fields, params).fetchone()[0]
        if offset < total:
            zone = tenant_zone(db, g.actor["tenant_id"])
            rows = db.execute(
                "SELECT " + CERTIFICATE_FIELDS + fields + ordering + " LIMIT ? OFFSET ?",
                (*params, page_size, offset),
            )
            items = [certificate_json(row, zone) for row in rows]
    return {"items": items, "page": page, "pageSize": page_size, "total": total}


@api.get("/certificates/<int(min=1):certificate_id>")
def certificate_detail(certificate_id):
    db = get_db()
    tenant_id = g.actor["tenant_id"]
    row = find_certificate(db, tenant_id, certificate_id)
    if row is None:
        return not_found()
    return certificate_json(row, tenant_zone(db, tenant_id))


@api.post("/certificates/bulk-issue")
def bulk_issue():
    key = request.headers.get("Idempotency-Key", "")
    if not key.strip() or len(key) > 128:
        return invalid_request("Idempotency-Key must contain 1 to 128 characters.")
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"courseId"}:
        return invalid_request("Provide a JSON object containing only courseId.")
    course_id = body["courseId"]
    if type(course_id) is not int or course_id < 1:
        return invalid_request("courseId must be a positive integer.")

    db = get_db()
    actor = g.actor
    if course_id > MAX_ID or db.execute(
        "SELECT 1 FROM courses WHERE tenant_id = ? AND id = ?", (actor["tenant_id"], course_id),
    ).fetchone() is None:
        return not_found()

    with transaction(db, write=True):
        previous = db.execute(
            """SELECT course_id, result_json FROM bulk_issue_requests
               WHERE tenant_id = ? AND admin_id = ? AND idempotency_key = ?""",
            (actor["tenant_id"], actor["id"], key),
        ).fetchone()
        if previous is not None:
            if previous["course_id"] != course_id:
                return error_response("idempotency_conflict", "This key already belongs to another request.", 409)
            return json.loads(previous["result_json"])
        return issue_course(db, actor, course_id, key, current_app.config["CERTIFICATE_SERIAL_FACTORY"])


@api.post("/certificates/<int(min=1):certificate_id>/revoke")
def revoke_certificate(certificate_id):
    if request.get_data():
        return invalid_request("Revocation requires an empty request body.")
    db = get_db()
    actor = g.actor
    tenant_id = actor["tenant_id"]
    with transaction(db, write=True):
        row = find_certificate(db, tenant_id, certificate_id)
        if row is None:
            return not_found()
        updated = db.execute(
            "UPDATE certificates SET status = 'REVOKED' WHERE tenant_id = ? AND id = ? AND status = 'ACTIVE'",
            (tenant_id, certificate_id),
        )
        result = certificate_json(row, tenant_zone(db, tenant_id))
        if updated.rowcount:
            audit(db, actor, certificate_id, "REVOKED", utc_text(datetime.now(timezone.utc)))
            result["status"] = "REVOKED"
    return result


@api.get("/certificates/export.csv")
def export_certificates():
    try:
        fields, params, ordering = search_query()
    except ValueError as error:
        return invalid_request(str(error))
    stream, close = open_export(current_app.config["DATABASE"], fields, params, ordering, current_app.logger)
    response = Response(stream, content_type="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = 'attachment; filename="certificates.csv"'
    response.call_on_close(close)
    return response
