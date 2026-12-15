from flask import Blueprint, g, request

from .db import get_db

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


@api.get("/courses")
def list_courses():
    return not_implemented()


@api.get("/certificates")
def list_certificates():
    return not_implemented()


@api.get("/certificates/<int(min=1):certificate_id>")
def certificate_detail(certificate_id):
    return not_implemented()


@api.post("/certificates/bulk-issue")
def bulk_issue():
    return not_implemented()


@api.post("/certificates/<int(min=1):certificate_id>/revoke")
def revoke_certificate(certificate_id):
    return not_implemented()


@api.get("/certificates/export.csv")
def export_certificates():
    return not_implemented()
