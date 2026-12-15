import pytest

from .support import CERTIFICATES, EAST, EXPORT, WEST, add_certificate, bearer, export_rows


@pytest.mark.parametrize(
    ("token", "certificate", "serial", "date", "local_time"),
    [
        (EAST, 1, "EAST-DEMO-001", "2026-01-11", "2026-01-11T00:30:00+11:00"),
        (WEST, 2, "WEST-DEMO-001", "2026-01-10", "2026-01-10T21:30:00+08:00"),
    ],
)
def test_a5_same_utc_instant_displays_each_tenants_local_date(client, token, certificate, serial, date, local_time):
    headers = bearer(token)
    detail = client.get(f"{CERTIFICATES}/{certificate}", headers=headers)
    assert detail.status_code == 200, detail.json
    assert detail.json == {
        "id": certificate, "serialNumber": serial, "courseTitle": "Safety 101",
        "learnerName": "Alex Lee", "issuedLocalDate": date, "issuedLocalDateTime": local_time,
        "status": "ACTIVE",
    }

    assert export_rows(client.get(EXPORT, headers=headers)) == [["Alex Lee", "Safety 101", serial, date]]


@pytest.mark.parametrize(
    ("direction", "ids", "dates"),
    [
        ("asc", [11, 1, 10], ["2026-01-10", "2026-01-11", "2026-01-11"]),
        ("desc", [10, 1, 11], ["2026-01-11", "2026-01-11", "2026-01-10"]),
    ],
)
def test_a5_list_and_csv_sort_by_local_calendar_date_then_id(client, db, direction, ids, dates):
    # Same UTC date for all three, crossing Sydney midnight. Within Jan 11,
    # ID order and UTC time order disagree.
    add_certificate(db, 10, "2026-01-10T13:00:00Z", "2026-01-11")
    add_certificate(db, 11, "2026-01-10T12:59:59Z", "2026-01-10")
    query = {"sort": "issueDate", "direction": direction}
    headers = bearer(EAST)
    listing = client.get(CERTIFICATES, headers=headers, query_string=query)
    assert listing.status_code == 200, listing.json
    assert [row["id"] for row in listing.json["items"]] == ids
    assert [row["issuedLocalDate"] for row in listing.json["items"]] == dates

    exported = export_rows(client.get(EXPORT, headers=headers, query_string=query))
    expected_serials = {1: "EAST-DEMO-001", 10: "FIXTURE-10", 11: "FIXTURE-11"}
    assert [(row[2], row[3]) for row in exported] == list(zip([expected_serials[item] for item in ids], dates))


def test_a5_sydney_fall_back_distinguishes_two_repeated_local_times(client, db):
    add_certificate(db, 10, "2026-04-04T15:30:00Z", "2026-04-05")
    add_certificate(db, 11, "2026-04-04T16:30:00Z", "2026-04-05")
    for certificate, offset in [(10, "+11:00"), (11, "+10:00")]:
        response = client.get(f"{CERTIFICATES}/{certificate}", headers=bearer(EAST))
        assert response.status_code == 200, response.json
        assert response.json["issuedLocalDateTime"] == f"2026-04-05T02:30:00{offset}"
        assert response.json["issuedLocalDate"] == "2026-04-05"
