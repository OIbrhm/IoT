"""The web server's guard rails: passphrase sign-in, signed cookies, laptop-only access and
share links. The database is swapped for a small in-memory stand-in, so these run without
TimescaleDB and never touch real data."""

import time
import warnings

import pytest

warnings.filterwarnings("ignore", message=".*httpx.*")
from fastapi.testclient import TestClient  # noqa: E402

from gateway import server  # noqa: E402

PASS = "correct horse battery"


class FakeStore:
    """Just the app_db calls the guarded routes make."""

    def __init__(self):
        self.settings: dict = {}
        self.shares: dict[str, tuple[int, float]] = {}  # token -> (workout id, expires)

    def get_setting(self, _conn, key):
        return self.settings.get(key)

    def set_setting(self, _conn, key, value):
        self.settings[key] = value

    def any_share_active(self, _conn):
        return any(exp > time.time() for _, exp in self.shares.values())

    def shared_workout(self, _conn, token):
        hit = self.shares.get(token)
        return hit[0] if hit and hit[1] > time.time() else None

    def get_workout(self, _conn, workout_id):
        return {"id": workout_id, "name": "Arms", "sets": []}


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(server, "db", lambda: object())
    for name in ("get_setting", "set_setting", "any_share_active", "shared_workout", "get_workout"):
        monkeypatch.setattr(server.app_db, name, getattr(fake, name))
    return fake


def laptop():
    return TestClient(server.app)


def phone():
    return TestClient(server.app, client=("192.168.1.23", 50000))


def test_first_run_sets_a_passphrase_and_signs_in(store):
    c = laptop()
    assert c.get("/api/auth").json() == {"has_passphrase": False, "signed_in": False}
    assert c.post("/api/auth/setup", json={"passphrase": "short"}).status_code == 422
    r = c.post("/api/auth/setup", json={"passphrase": PASS})
    assert r.status_code == 200 and server.COOKIE in r.cookies
    assert c.get("/api/auth").json()["signed_in"]
    assert PASS not in str(store.settings["passphrase"])  # only salt + scrypt hash kept
    # a second setup can't overwrite the passphrase
    assert laptop().post("/api/auth/setup", json={"passphrase": "another one"}).status_code == 409


def test_wrong_passphrase_is_refused(store):
    laptop().post("/api/auth/setup", json={"passphrase": PASS})
    c = laptop()
    assert c.post("/api/auth/login", json={"passphrase": "wrong guess"}).status_code == 401
    assert c.post("/api/auth/login", json={"passphrase": PASS}).status_code == 200


def test_protected_routes_need_a_valid_cookie(store):
    c = laptop()
    assert c.get("/api/settings").status_code == 401
    c.cookies.set(server.COOKIE, f"{int(time.time()) + 999}.forged")
    assert c.get("/api/settings").status_code == 401
    expired = server._sign(None, int(time.time()) - 1)
    c.cookies.set(server.COOKIE, expired)
    assert c.get("/api/settings").status_code == 401


def test_other_devices_are_refused(store):
    laptop().post("/api/auth/setup", json={"passphrase": PASS})
    p = phone()
    assert p.get("/api/auth").status_code == 403
    assert p.post("/api/auth/login", json={"passphrase": PASS}).status_code == 403
    # with no share active, even share paths are refused
    assert p.get("/api/share/anything").status_code == 403


def test_share_links_open_read_only_until_they_expire(store):
    store.shares["good"] = (7, time.time() + 3600)
    store.shares["old"] = (8, time.time() - 1)
    p = phone()
    assert p.get("/api/share/good").json()["id"] == 7
    assert p.get("/api/share/old").status_code == 404
    assert p.get("/api/share/made-up").status_code == 404
    # an active share opens the share route only, nothing else
    assert p.get("/api/workouts").status_code == 403
    assert p.get("/api/settings").status_code == 403
