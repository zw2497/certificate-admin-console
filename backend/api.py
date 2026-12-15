import sqlite3

from flask import Blueprint, Response, current_app, g, request

from .certificates import (
    CERTIFICATE_FIELDS,
    SORT_COLUMNS,
    certificate_json,
    find_certificate,
    list_query,
    open_export,
    tenant_zone,
)
from .db import get_db, transaction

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


def not_implemented():
    return error_response("not_implemented", "This endpoint is scaffolded.", 501)


@api.errorhandler(sqlite3.Error)
def database_error(error):
    if getattr(error, "sqlite_errorcode", 0) & 0xFF == sqlite3.SQLITE_BUSY:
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
    return not_implemented()


@api.post("/certificates/<int(min=1):certificate_id>/revoke")
def revoke_certificate(certificate_id):
    return not_implemented()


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
