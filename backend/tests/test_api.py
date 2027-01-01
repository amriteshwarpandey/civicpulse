import random
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select
from starlette.websockets import WebSocketDisconnect

from app.core.db import SessionLocal, utcnow
from app.incidents import file_report
from app.models import Department, Incident, IncidentEvent, Place, Report
from app.seed import draw
from app.tasks import process_report, refresh_priorities

V1 = "/api/v1"
SPOT = {"lat": 18.5204, "lon": 73.8567}
PHOTO = draw("pothole", random.Random(5))


@pytest.fixture
def city(db, make_user):
    roads, water = (
        Department(name="Roads", categories=["pothole", "manhole"]),
        Department(name="Water", categories=["water_leak"]),
    )
    db.add_all([roads, water])
    db.commit()
    people = {
        "asha": make_user("asha@example.com"),
        "ravi": make_user("ravi@example.com"),
        "roads": make_user("roads@example.com", "staff", department_id=roads.id),
        "water": make_user("water@example.com", "staff", department_id=water.id),
        "admin": make_user("admin@example.com", "admin"),
    }
    return {name: auth for name, (_, auth) in people.items()} | {
        "ids": {n: u.id for n, (u, _) in people.items()}
    }


def send(client, auth, photo=PHOTO, category="pothole", **form):
    data = SPOT | form | ({"category": category} if category else {})
    return client.post(f"{V1}/reports", files={"photo": ("p.jpg", photo)}, data=data, headers=auth)


def test_second_report_joins_the_first(client, city):
    first = send(client, city["asha"]).json()
    second = send(client, city["ravi"], lat=18.52043).json()
    assert first["status"] == second["status"] == "linked"
    assert first["incident_id"] == second["incident_id"]
    assert second["match"]["merged"] and second["match"]["metres"] < 5

    detail = client.get(f"{V1}/incidents/{first['incident_id']}").json()
    assert (detail["report_count"], detail["reporter_count"]) == (2, 2)
    assert detail["work_order"]["department"] == "Roads"
    assert [e["kind"] for e in detail["events"]] == ["created", "report"]


def test_far_or_different_faults_stay_apart(client, city):
    ids = {
        send(client, city["asha"]).json()["incident_id"],
        send(client, city["asha"], lat=18.5214).json()["incident_id"],  # 110 m away
        send(client, city["asha"], category="garbage").json()["incident_id"],
    }
    assert len(ids) == 3


def test_same_person_twice_counts_once(client, city):
    incident = send(client, city["asha"]).json()["incident_id"]
    send(client, city["asha"])
    detail = client.get(f"{V1}/incidents/{incident}").json()
    assert (detail["report_count"], detail["reporter_count"]) == (2, 1)


def test_simultaneous_reports_open_one_incident(client, city, db):
    user = city["ids"]["asha"]
    for i in range(12):
        db.add(Report(user_id=user, image_key=f"{i}", lat=18.5204 + i * 1e-6, lon=73.8567,
                      embedding=[1.0, 0.0], embedding_model="basic-v1"))  # fmt: skip
    db.commit()
    ids = db.scalars(select(Report.id)).all()
    db.rollback()

    def work(report_id):
        with SessionLocal() as session:
            return file_report(session, session.get(Report, report_id), "pothole").id

    with ThreadPoolExecutor(6) as pool:  # every report twice, as a queue may deliver it
        incidents = set(pool.map(work, [*ids, *ids]))
    assert len(incidents) == 1
    incident = db.scalars(select(Incident)).one()
    assert incident.report_count == 12
    assert db.scalar(select(func.count(IncidentEvent.id))) == 12


def test_report_processing_is_idempotent(client, city, db):
    report = send(client, city["asha"]).json()
    process_report.run(report["id"])
    assert db.scalars(select(Incident)).one().report_count == 1


def test_location_and_category_are_needed(client, city):
    files = {"photo": ("p.jpg", PHOTO)}
    no_place = client.post(f"{V1}/reports", files=files, data={"category": "pothole"}, headers=city["asha"])
    assert no_place.json()["error"]["code"] == "no_location"
    if not client.get(f"{V1}/categories").json()["automatic"]:
        assert send(client, city["asha"], category=None).json()["error"]["code"] == "category_needed"
    assert send(client, city["asha"], lat=95).status_code == 422
    assert send(client, city["asha"], photo=b"nope").status_code == 422
    assert send(client, {}).status_code == 401


def test_status_flow_and_permissions(client, city):
    incident = send(client, city["asha"]).json()["incident_id"]
    url = f"{V1}/incidents/{incident}/status"

    def move(who, expected, new):
        return client.post(url, json={"expected": expected, "status": new}, headers=city[who])

    assert move("asha", "open", "acknowledged").status_code == 403
    assert move("water", "open", "acknowledged").status_code == 403  # another department
    assert move("roads", "open", "resolved").status_code == 409  # skips the work
    assert move("roads", "open", "in_progress").status_code == 200
    assert move("admin", "open", "acknowledged").status_code == 409  # out of date
    assert move("roads", "in_progress", "resolved").json()["resolved_at"]

    assert [n["message"] for n in client.get(f"{V1}/notifications", headers=city["asha"]).json()] == [
        "Damaged road was repaired.", "Damaged road is being repaired.",
    ]  # fmt: skip
    client.post(f"{V1}/notifications/read", headers=city["asha"])
    assert all(n["read_at"] for n in client.get(f"{V1}/notifications", headers=city["asha"]).json())

    assert move("ravi", "resolved", "open").status_code == 403  # did not report it
    assert client.get(f"{V1}/incidents/{incident}", headers=city["asha"]).json()["can_reopen"]
    assert move("asha", "resolved", "open").json()["status"] == "open"


def test_a_new_report_after_repair_opens_a_new_incident(client, city):
    first = send(client, city["asha"]).json()["incident_id"]
    for old, new in (("open", "in_progress"), ("in_progress", "resolved")):
        client.post(
            f"{V1}/incidents/{first}/status", json={"expected": old, "status": new}, headers=city["roads"]
        )
    second = send(client, city["ravi"]).json()["incident_id"]
    assert second != first
    factors = client.get(f"{V1}/incidents/{second}").json()["priority_factors"]
    assert "Keeps coming back" in {f["name"] for f in factors}


def test_assignment_stays_in_the_department(client, city):
    incident = send(client, city["asha"]).json()["incident_id"]
    url = f"{V1}/incidents/{incident}/assignee"
    assert (
        client.post(url, json={"assignee_id": city["ids"]["water"]}, headers=city["roads"]).status_code == 409
    )
    done = client.post(url, json={"assignee_id": city["ids"]["roads"]}, headers=city["roads"]).json()
    assert done["work_order"]["assignee"] == "roads"
    public = client.get(f"{V1}/incidents/{incident}").json()
    assert public["work_order"]["assignee"] is None
    assert "roads" not in str(public["events"]) and public["can_manage"] is False


def test_review_queue(client, city, db):
    db.add(
        Report(
            user_id=city["ids"]["asha"],
            image_key="x",
            status="review",
            embedding=[1.0],
            embedding_model="basic-v1",
            **SPOT,
        )
    )
    db.commit()
    assert client.get(f"{V1}/reports/review", headers=city["asha"]).status_code == 403
    item = client.get(f"{V1}/reports/review", headers=city["water"]).json()[0]
    url = f"{V1}/reports/{item['id']}/review"
    assert client.post(url, json={"category": "manhole"}, headers=city["water"]).json()["status"] == "linked"
    assert client.post(url, json={"category": None}, headers=city["water"]).status_code == 409


def test_priority_rises_while_waiting_and_near_a_school(client, city, db):
    db.add(Place(name="School", kind="school", lat=18.5205, lon=73.8567))
    db.commit()
    incident_id = send(client, city["asha"]).json()["incident_id"]
    incident = db.get(Incident, incident_id)
    before = incident.priority
    assert any(f["detail"].startswith("School") for f in incident.priority_factors)
    incident.created_at = incident.created_at.replace(year=incident.created_at.year - 1)
    db.commit()
    assert refresh_priorities.run() == 1
    db.refresh(incident)
    assert incident.priority > before
    assert incident.work_order.due_at < utcnow()
    assert client.get(f"{V1}/analytics/summary").json()["overdue"] == 1


def test_list_filters(client, city):
    send(client, city["asha"])
    send(client, city["asha"], category="garbage", lat=18.6)
    assert len(client.get(f"{V1}/incidents").json()) == 2
    assert len(client.get(f"{V1}/incidents?bbox=73.8,18.5,73.9,18.55").json()) == 1
    assert len(client.get(f"{V1}/incidents?category=garbage").json()) == 1
    assert client.get(f"{V1}/incidents?bbox=1,2").status_code == 422


def test_photos_are_served(client, city):
    key = send(client, city["asha"]).json()["image_key"]
    response = client.get(f"{V1}/media/{key}")
    assert response.headers["content-type"] == "image/jpeg" and response.content[:2] == b"\xff\xd8"
    assert client.get(f"{V1}/media/{'0' * 36}.jpg").status_code == 404


def test_live_updates(client, city):
    with client.websocket_connect(f"{V1}/ws") as ws:
        send(client, city["asha"])
        assert ws.receive_json()["type"] == "incident"
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{V1}/ws", headers={"origin": "https://evil.example"}),
    ):
        pass


def test_seeded_city_has_a_hotspot(client):
    from app.seed import seed

    seed()
    spots = client.get(f"{V1}/analytics/hotspots?radius_m=60&min_incidents=4").json()
    assert spots and spots[0]["main_category"] == "water_leak"
    assert client.get(f"{V1}/analytics/summary").json()["active"] > 5


def test_admin_appoints_staff(client, city, db):
    department = db.scalars(select(Department.id)).first()
    url = f"{V1}/users/{city['ids']['ravi']}/role"
    assert client.put(url, json={"role": "admin"}, headers=city["roads"]).status_code == 403
    assert client.put(url, json={"role": "staff"}, headers=city["admin"]).status_code == 422
    done = client.put(url, json={"role": "staff", "department_id": department}, headers=city["admin"])
    assert done.json()["role"] == "staff"
    assert client.get(f"{V1}/reports/review", headers=city["ravi"]).status_code == 200
    assert (
        client.put(
            f"{V1}/users/{city['ids']['admin']}/role", json={"role": "citizen"}, headers=city["admin"]
        ).status_code
        == 409
    )
