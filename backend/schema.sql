CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    timezone TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    email TEXT NOT NULL,
    demo_token TEXT NOT NULL UNIQUE,
    UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    title TEXT NOT NULL,
    UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS learners (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    name TEXT NOT NULL,
    UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    learner_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('INCOMPLETE', 'COMPLETED')),
    UNIQUE (tenant_id, id),
    UNIQUE (course_id, learner_id),
    FOREIGN KEY (tenant_id, course_id) REFERENCES courses(tenant_id, id),
    FOREIGN KEY (tenant_id, learner_id) REFERENCES learners(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS certificates (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    enrollment_id INTEGER NOT NULL UNIQUE,
    serial_number TEXT NOT NULL UNIQUE,
    issued_at_utc TEXT NOT NULL,
    issued_local_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'REVOKED')),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, enrollment_id) REFERENCES enrollments(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS certificate_audit (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    certificate_id INTEGER NOT NULL,
    admin_id INTEGER NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('ISSUED', 'REVOKED')),
    occurred_at_utc TEXT NOT NULL,
    UNIQUE (certificate_id, event_type),
    FOREIGN KEY (tenant_id, certificate_id) REFERENCES certificates(tenant_id, id),
    FOREIGN KEY (tenant_id, admin_id) REFERENCES admins(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS bulk_issue_requests (
    admin_id INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
    tenant_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    PRIMARY KEY (admin_id, idempotency_key),
    FOREIGN KEY (tenant_id, admin_id) REFERENCES admins(tenant_id, id),
    FOREIGN KEY (tenant_id, course_id) REFERENCES courses(tenant_id, id)
);

CREATE INDEX IF NOT EXISTS certificates_tenant_issue_date_id
    ON certificates (tenant_id, issued_local_date, id);
