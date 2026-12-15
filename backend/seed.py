def seed_demo(connection):
    connection.execute(
        """INSERT INTO tenants (id, name, timezone) VALUES
           (1, 'East', 'Australia/Sydney'), (2, 'West', 'Australia/Perth')"""
    )
    connection.execute(
        """INSERT INTO admins (id, tenant_id, email, demo_token) VALUES
           (1, 1, 'alice@east.test', 'demo-east'), (2, 2, 'bob@west.test', 'demo-west')"""
    )
    connection.execute(
        """INSERT INTO courses (id, tenant_id, title) VALUES
           (1, 1, 'Safety 101'), (2, 2, 'Safety 101')"""
    )
    connection.execute(
        """INSERT INTO learners (id, tenant_id, name) VALUES
           (1, 1, 'Alex Lee'), (2, 1, 'Jamie Chen'), (3, 1, 'Sam Rivera'),
           (4, 2, 'Alex Lee'), (5, 2, 'Jamie Chen'), (6, 2, 'Sam Rivera')"""
    )
    connection.execute(
        """INSERT INTO enrollments (id, tenant_id, course_id, learner_id, status) VALUES
           (1, 1, 1, 1, 'COMPLETED'), (2, 1, 1, 2, 'COMPLETED'), (3, 1, 1, 3, 'INCOMPLETE'),
           (4, 2, 2, 4, 'COMPLETED'), (5, 2, 2, 5, 'COMPLETED'), (6, 2, 2, 6, 'INCOMPLETE')"""
    )
    connection.execute(
        """INSERT INTO certificates
           (id, tenant_id, enrollment_id, serial_number, issued_at_utc, issued_local_date, status)
           VALUES
           (1, 1, 1, 'EAST-DEMO-001', '2026-01-10T13:30:00Z', '2026-01-11', 'ACTIVE'),
           (2, 2, 4, 'WEST-DEMO-001', '2026-01-10T13:30:00Z', '2026-01-10', 'ACTIVE')"""
    )
    connection.execute(
        """INSERT INTO certificate_audit
           (id, tenant_id, certificate_id, admin_id, event_type, occurred_at_utc) VALUES
           (1, 1, 1, 1, 'ISSUED', '2026-01-10T13:30:00Z'),
           (2, 2, 2, 2, 'ISSUED', '2026-01-10T13:30:00Z')"""
    )
