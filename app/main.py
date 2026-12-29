"""HTTP application: receives iPhone data, serves the iPad page."""
import hashlib
import hmac
import threading
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, jsonify, render_template, request, session

from . import agenda, config as configuration
from .sources import Weather
from .store import Store

MAX_FAILURES = 10
FAILURE_WINDOW = 15 * 60


class Throttle:
    """Limit failed logins globally, so spoofed addresses do not help."""

    def __init__(self):
        self._failures = []
        self._lock = threading.Lock()

    def blocked(self):
        with self._lock:
            limit = time.monotonic() - FAILURE_WINDOW
            self._failures = [stamp for stamp in self._failures if stamp > limit]
            return len(self._failures) >= MAX_FAILURES

    def fail(self):
        with self._lock:
            self._failures.append(time.monotonic())


def _same(left, right):
    return hmac.compare_digest(left.encode(), right.encode())


def create_app(config=None):
    config = config or configuration.load()
    app = Flask(__name__)
    # Changing the password also invalidates every existing session.
    app.secret_key = hashlib.sha256(
        f"{config.secret_key}\0{config.password}".encode()).digest()
    app.config.update(
        MAX_CONTENT_LENGTH=256 * 1024,
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.cookie_secure,
    )
    store = Store(config.data_dir)
    weather = Weather(config.latitude, config.longitude, config.timezone,
                      config.weather_label)
    throttle = Throttle()

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not session.get("ok"):
                return jsonify(error="login required"), 401
            return view(*args, **kwargs)
        return wrapper

    @app.after_request
    def secure(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; connect-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def healthz():
        return "ok"

    @app.get("/")
    def index():
        page = "dashboard.html" if session.get("ok") else "login.html"
        return render_template(page)

    @app.post("/api/login")
    def login():
        if throttle.blocked():
            return jsonify(error="too many attempts"), 429
        body = request.get_json(silent=True)
        password = body.get("password") if isinstance(body, dict) else None
        if not isinstance(password, str) or not _same(password, config.password):
            throttle.fail()
            return jsonify(error="wrong password"), 403
        session.permanent = True
        session["ok"] = True
        return jsonify(ok=True)

    @app.post("/api/push")
    def push():
        header = request.headers.get("Authorization", "")
        if not _same(header, f"Bearer {config.push_token}"):
            return jsonify(error="invalid token"), 401
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="JSON object expected"), 400

        update, result = {}, {}
        for key, parse in (("events", agenda.parse_events),
                           ("reminders", agenda.parse_reminders)):
            if key not in body:
                continue
            if not isinstance(body[key], str):
                return jsonify(error=f"{key} must be text"), 400
            items, rejected = parse(body[key], config.timezone)
            if rejected and not items:
                # Keep the previous data rather than blanking the screen.
                return jsonify(error=f"no readable line in {key}"), 400
            update[key] = items
            result[key] = {"accepted": len(items), "rejected": rejected}
        if not update:
            return jsonify(error="send events and/or reminders"), 400
        update["received"] = datetime.now(config.timezone).isoformat()
        store.update(update)
        return jsonify(result)

    @app.get("/api/state")
    @login_required
    def state():
        now = datetime.now(config.timezone)
        saved = store.read()
        reminders = agenda.visible_reminders(saved.get("reminders", []))
        received, stale = None, True
        if saved.get("received"):
            stamp = datetime.fromisoformat(saved["received"]).astimezone(config.timezone)
            stale = now - stamp > timedelta(hours=config.stale_hours)
            received = (agenda.day_label(stamp.date(), now.date())
                        if stamp.date() == now.date()
                        else agenda.long_date(stamp.date())) + stamp.strftime(" %H:%M")
        return jsonify(
            time=now.strftime("%H:%M"),
            date=agenda.long_date(now.date()),
            night=now.hour >= 22 or now.hour < 7,
            received=received,
            stale=stale,
            calendar=agenda.build_calendar(
                saved.get("events", []), reminders, now),
            reminders=agenda.build_reminders(reminders, now),
            weather=weather.get(),
        )

    return app
