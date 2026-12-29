from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app import agenda, config, sources
from app.main import create_app

TZ = ZoneInfo("Europe/Luxembourg")
NOW = datetime(2027, 1, 15, 12, 0, tzinfo=TZ)
TOKEN = "t" * 32
PASSWORD = "a-test-password"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def settings(tmp_path, **extra):
    return config.load({"PUSH_TOKEN": TOKEN, "DASHBOARD_PASSWORD": PASSWORD,
                        "SECRET_KEY": "k" * 32, "DATA_DIR": str(tmp_path),
                        "COOKIE_SECURE": "false", **extra})


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(sources.Weather, "_fetch", lambda self: None)
    return create_app(settings(tmp_path)).test_client()


def calendar(events="", reminders=""):
    parsed, rejected = agenda.parse_events(events, TZ)
    due, _ = agenda.parse_reminders(reminders, TZ)
    assert rejected == 0
    return agenda.build_calendar(parsed, due, NOW)


def titles(result):
    """Day label -> (time, title); NOW is a Friday, so the grid starts on the 11th."""
    return {day["label"]: [(i["time"], i["title"]) for i in day["items"]]
            for week in result["weeks"] for day in week["days"] if day["items"]}


def test_calendar_starts_on_monday():
    result = calendar()
    numbers = [day["number"] for week in result["weeks"] for day in week["days"]]
    assert numbers == [str(n) for n in range(11, 25)]
    assert [d["number"] for d in result["weeks"][0]["days"] if d["today"]] == ["15"]
    assert result["title"] == "Janvier"


def test_title_may_contain_separator():
    assert titles(calendar(
        "2027-01-15T13:00:00+01:00|2027-01-15T14:00:00+01:00|Non|Home|A | B")) == {
        "Aujourd'hui": [("13:00", "A | B")]}


def test_midnight_end_does_not_spill_over():
    result = calendar("2027-01-15T19:00:00+01:00|2027-01-16T00:00:00+01:00|No|Home|Dinner")
    assert list(titles(result)) == ["Aujourd'hui"]
    assert result["weeks"][0]["bars"] == []


def test_utc_is_converted():
    assert titles(calendar("2027-01-15T13:00:00Z|2027-01-15T14:00:00Z|No|Home|Call")) == {
        "Aujourd'hui": [("14:00", "Call")]}


def test_bar_is_cut_at_the_end_of_the_week():
    result = calendar("2027-01-14T00:00:00+01:00|2027-01-19T23:59:59+01:00|Oui|Home|Trip")
    spans = [[(b["start"], b["span"]) for b in week["bars"]] for week in result["weeks"]]
    assert spans == [[(3, 4)], [(0, 2)]]


def test_overlapping_bars_use_separate_lanes():
    bars = calendar(
        "2027-01-11T00:00:00+01:00|2027-01-13T23:59:59+01:00|Oui|Home|A\n"
        "2027-01-12T00:00:00+01:00|2027-01-12T23:59:59+01:00|Oui|Home|B\n"
        "2027-01-14T00:00:00+01:00|2027-01-14T23:59:59+01:00|Oui|Home|C")["weeks"][0]["bars"]
    assert {b["title"]: b["lane"] for b in bars} == {"A": 0, "B": 1, "C": 0}


def test_only_dated_reminders_are_in_the_calendar():
    assert titles(calendar(reminders="2027-01-16T08:00:00+01:00|Home|Bins\n|Home|Someday")) == {
        "Demain": [("08:00", "Bins")]}


def test_reminder_order_and_late_flag():
    items, rejected = agenda.parse_reminders(
        "|Home|Undated\n2027-01-16T08:00:00+01:00|Home|Later\n"
        "2027-01-14T08:00:00+01:00|Home|Overdue\n2027-01-15|Home|Today", TZ)
    rows = agenda.build_reminders(items, NOW)
    assert rejected == 0
    assert [(r["title"], r["late"]) for r in rows] == [
        ("Overdue", True), ("Today", False), ("Later", False), ("Undated", False)]


def test_only_the_todo_list_is_visible():
    items, _ = agenda.parse_reminders("|To Do|A\n|TODO ✅|B\n|Courses|C", TZ)
    assert [item["title"] for item in agenda.visible_reminders(items)] == ["A", "B"]


def test_reminders_keep_their_list():
    items, _ = agenda.parse_reminders("|Courses|Milk\n|To Do|Call", TZ)
    rows = agenda.build_reminders(items, NOW)
    assert {r["title"]: r["list"] for r in rows} == {"Milk": "Courses", "Call": "To Do"}


def test_push_requires_token(client):
    assert client.post("/api/push", json={"events": ""}).status_code == 401
    assert client.post("/api/push", json={"events": ""},
                       headers={"Authorization": "Bearer é"}).status_code == 401


def test_state_requires_login(client):
    assert client.get("/api/state").status_code == 401
    assert b"dashboard.js" not in client.get("/").data


def test_push_then_read(client):
    reply = client.post("/api/push", headers=AUTH, json={"reminders": "|To Do|Milk\nbroken"})
    assert reply.json == {"reminders": {"accepted": 1, "rejected": 1}}
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 200
    state = client.get("/api/state").json
    assert state["reminders"][0]["title"] == "Milk"
    assert state["stale"] is False


def test_unreadable_push_keeps_previous_data(client):
    client.post("/api/push", headers=AUTH, json={"reminders": "|To Do|Milk"})
    assert client.post("/api/push", headers=AUTH, json={"reminders": "broken"}).status_code == 400
    client.post("/api/login", json={"password": PASSWORD})
    assert len(client.get("/api/state").json["reminders"]) == 1


def test_login_is_throttled(client):
    for _ in range(10):
        assert client.post("/api/login", json={"password": "wrong"}).status_code == 403
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_password_change_invalidates_session(client, tmp_path):
    client.post("/api/login", json={"password": PASSWORD})
    cookie = client.get_cookie("session").value
    other = create_app(settings(tmp_path, DASHBOARD_PASSWORD="another-password")).test_client()
    other.set_cookie("session", cookie)
    assert other.get("/api/state").status_code == 401


def test_missing_secret_stops_startup(tmp_path):
    with pytest.raises(RuntimeError):
        settings(tmp_path, PUSH_TOKEN="")


def test_weather_format():
    weather = sources.Weather(49.6, 6.1, TZ, "Home")
    result = weather._format({
        "current": {"temperature_2m": 2.6, "weather_code": 3},
        "daily": {"time": ["2027-01-15", "2027-01-16"], "weather_code": [61, 71],
                  "temperature_2m_max": [4.4, 1.2], "temperature_2m_min": [-0.6, -3.5],
                  "precipitation_probability_max": [80, None]}})
    assert result["temperature"] == 3 and result["text"] == "Couvert"
    assert [(d["label"], d["max"], d["rain"]) for d in result["days"]] == [
        ("Auj.", 4, 80), ("Sam", 1, None)]


def test_weather_covers_a_week():
    assert "forecast_days=7" in sources.Weather(49.6, 6.1, TZ, "Home")._url


def test_login_page_is_english_with_icon(client):
    page = client.get("/").get_data(as_text=True)
    assert '<html lang="en">' in page and "Password" in page
    for name in ("icon-192.png", "apple-touch-icon.png", "favicon-32x32.png"):
        assert name in page
        assert client.get(f"/static/{name}").status_code == 200


def test_state_has_no_server_status(client):
    client.post("/api/login", json={"password": PASSWORD})
    assert "server" not in client.get("/api/state").json
