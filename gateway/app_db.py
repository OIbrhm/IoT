"""Spotter's records in TimescaleDB: workouts, sets, reps, verdicts, fusion results, settings.

Plain SQL through psycopg (no ORM): the tables are in app_schema.sql.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb as _Jsonb

from gateway.store import SCHEMA, database_url

APP_SCHEMA = Path(__file__).with_name("app_schema.sql")


def _plain(o):
    """numpy numbers (from pandas and the coach) as plain Python, for JSON."""
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def clean(obj):
    """JSON-safe copy: numpy numbers to Python, dict keys to strings."""
    if isinstance(obj, dict):
        return {str(py(k)): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return py(obj)


def Jsonb(obj):  # noqa: N802 - stands in for psycopg's Jsonb
    return _Jsonb(clean(obj), dumps=lambda x: json.dumps(x, default=_plain))


def py(v):
    return v.item() if hasattr(v, "item") else v


def connect() -> psycopg.Connection:
    conn = psycopg.connect(database_url(), connect_timeout=3, row_factory=dict_row,
                           autocommit=True)
    conn.execute(SCHEMA.read_text())
    conn.execute(APP_SCHEMA.read_text())
    return conn


# ------------------------------------------------------------------ workouts and sets
def list_workouts(conn, limit: int = 200) -> list[dict]:
    return conn.execute("""
        SELECT w.*, count(s.id) AS set_count,
               count(s.id) FILTER (WHERE s.spotted) AS spotted_count,
               coalesce(array_agg(DISTINCT s.exercise) FILTER (WHERE s.exercise IS NOT NULL),
                        '{}') AS exercises,
               max(s.weight_kg) FILTER (WHERE s.spotted) AS top_curl_kg
        FROM workouts w LEFT JOIN workout_sets s ON s.workout_id = w.id
        GROUP BY w.id ORDER BY w.day DESC, w.id DESC LIMIT %s""", (limit,)).fetchall()


def create_workout(conn, name: str, day: date | None = None, is_test: bool = False,
                   notes: str = "") -> int:
    return conn.execute(
        "INSERT INTO workouts (day, name, is_test, notes) VALUES (%s, %s, %s, %s) RETURNING id",
        (day or date.today(), name, is_test, notes)).fetchone()["id"]


def update_workout(conn, workout_id: int, **fields) -> None:
    allowed = {k: v for k, v in fields.items() if k in ("name", "notes", "day")}
    if allowed:
        cols = ", ".join(f"{k} = %s" for k in allowed)
        conn.execute(f"UPDATE workouts SET {cols} WHERE id = %s", (*allowed.values(), workout_id))


def delete_workout(conn, workout_id: int) -> None:
    conn.execute("DELETE FROM workouts WHERE id = %s", (workout_id,))


SET_FIELDS = ("exercise", "position", "weight_kg", "reps", "rpe", "note", "spotted",
              "session_id", "estimated_rpe", "done")


def add_set(conn, workout_id: int, **fields) -> int:
    fields = {k: py(v) for k, v in fields.items() if k in SET_FIELDS}
    if "position" not in fields:
        fields["position"] = conn.execute(
            "SELECT coalesce(max(position), -1) + 1 AS p FROM workout_sets WHERE workout_id = %s",
            (workout_id,)).fetchone()["p"]
    cols = ", ".join(["workout_id", *fields])
    marks = ", ".join(["%s"] * (len(fields) + 1))
    return conn.execute(f"INSERT INTO workout_sets ({cols}) VALUES ({marks}) RETURNING id",
                        (workout_id, *fields.values())).fetchone()["id"]


def trailing_empty_set(conn, workout_id: int, exercise: str) -> int | None:
    """The workout's last set if it is an untouched row for this exercise (no reps, not done,
    not band-tracked), so a band set fills it instead of leaving an empty row above."""
    row = conn.execute("""
        SELECT id, exercise, reps, done, spotted FROM workout_sets
        WHERE workout_id = %s ORDER BY position DESC, id DESC LIMIT 1""", (workout_id,)).fetchone()
    untouched = row is not None and row["reps"] is None and not row["done"]
    if untouched and row["exercise"] == exercise and not row["spotted"]:
        return row["id"]
    return None


def update_set(conn, set_id: int, **fields) -> None:
    fields = {k: py(v) for k, v in fields.items() if k in SET_FIELDS}
    if fields:
        cols = ", ".join(f"{k} = %s" for k in fields)
        conn.execute(f"UPDATE workout_sets SET {cols} WHERE id = %s", (*fields.values(), set_id))


def delete_set(conn, set_id: int) -> None:
    conn.execute("DELETE FROM workout_sets WHERE id = %s", (set_id,))


def get_workout(conn, workout_id: int) -> dict | None:
    w = conn.execute("SELECT * FROM workouts WHERE id = %s", (workout_id,)).fetchone()
    if w is None:
        return None
    sets = conn.execute("SELECT * FROM workout_sets WHERE workout_id = %s ORDER BY position, id",
                        (workout_id,)).fetchall()
    ids = [s["id"] for s in sets] or [-1]
    reps = conn.execute("SELECT * FROM reps WHERE set_id = ANY(%s) ORDER BY start_s",
                        (ids,)).fetchall()
    verdicts = conn.execute("SELECT * FROM rep_verdicts WHERE set_id = ANY(%s) ORDER BY position",
                            (ids,)).fetchall()
    results = {r["set_id"]: r for r in conn.execute(
        "SELECT * FROM set_results WHERE set_id = ANY(%s)", (ids,)).fetchall()}
    for s in sets:
        s["reps_detail"] = [r for r in reps if r["set_id"] == s["id"]]
        s["verdicts"] = [v for v in verdicts if v["set_id"] == s["id"]]
        s["result"] = results.get(s["id"])
    w["sets"] = sets
    return w


def last_workout(conn) -> dict | None:
    row = conn.execute("SELECT id FROM workouts WHERE NOT is_test ORDER BY day DESC, id DESC "
                       "LIMIT 1").fetchone()
    return None if row is None else get_workout(conn, row["id"])


def repeat_workout(conn, workout_id: int) -> int:
    """A new workout today with the same exercises and loads (reps, RPE left to fill)."""
    old = get_workout(conn, workout_id)
    new = create_workout(conn, old["name"])
    for s in old["sets"]:
        add_set(conn, new, exercise=s["exercise"], position=s["position"],
                weight_kg=s["weight_kg"], spotted=s["spotted"])
    return new


# ------------------------------------------------------------------ band results
def save_band_set(conn, set_id: int, reps: list[dict], verdicts: list[dict],
                  result: dict) -> None:
    """Store one spotted set's reps, verdicts and fusion result (replacing earlier ones)."""
    conn.execute("DELETE FROM reps WHERE set_id = %s", (set_id,))
    conn.execute("DELETE FROM rep_verdicts WHERE set_id = %s", (set_id,))
    ids = {}
    for r in reps:
        ids[(int(r["arm"]), int(r["number"]))] = conn.execute("""
            INSERT INTO reps (set_id, arm, number, start_s, end_s, top_deg, hand_rise_deg,
                              lift_s, lower_s, upper_forward_deg, calibration)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            tuple(py(x) for x in (set_id, r["arm"], r["number"], r["start_s"], r["end_s"],
                                  r["top_deg"], r["hand_rise_deg"], r["lift_s"], r["lower_s"],
                                  r["upper_forward_deg"], bool(r.get("calibration", False))))
        ).fetchone()["id"]
    for i, v in enumerate(verdicts):
        right = v.get("right") and ids.get((0, int(v["right"]["number"])))
        left = v.get("left") and ids.get((1, int(v["left"]["number"])))
        conn.execute("""
            INSERT INTO rep_verdicts (set_id, position, right_rep, left_rep, faults, main_fault,
                                      effort)
            VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (set_id, i, right or None, left or None, Jsonb(v["faults"]),
             v["main"]["label"] if v.get("main") else None, py(v.get("effort"))))
    conn.execute("""
        INSERT INTO set_results (set_id, fatigue, load_change, load_reason, rpe_reason, rest_s,
                                 actions, baseline)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (set_id) DO UPDATE SET fatigue = EXCLUDED.fatigue,
            load_change = EXCLUDED.load_change, load_reason = EXCLUDED.load_reason,
            rpe_reason = EXCLUDED.rpe_reason, rest_s = EXCLUDED.rest_s,
            actions = EXCLUDED.actions, baseline = EXCLUDED.baseline""",
        (set_id, Jsonb(result.get("fatigue") or {}), py(result.get("load_change")),
         result.get("load_reason"), result.get("rpe_reason"), py(result.get("rest_s")),
         Jsonb(result.get("actions") or []), Jsonb(result.get("baseline"))))


def relabel(conn, verdict_id: int, label: str | None) -> None:
    conn.execute("UPDATE rep_verdicts SET athlete_label = %s WHERE id = %s", (label, verdict_id))


def progress(conn) -> list[dict]:
    """Per workout with band sets: fault rate, hand rise, lift time, top curl weight."""
    return conn.execute("""
        SELECT w.id, w.day, w.name, w.is_test,
               max(s.weight_kg) AS top_kg,
               count(v.id) AS checked,
               count(v.id) FILTER (WHERE coalesce(v.athlete_label, v.main_fault) IS NOT NULL
                                   AND coalesce(v.athlete_label, '') <> 'normal') AS faulty,
               (SELECT avg(r.hand_rise_deg) FROM reps r JOIN workout_sets s2 ON s2.id = r.set_id
                WHERE s2.workout_id = w.id AND NOT r.calibration AND r.arm = 0) AS hand_rise,
               (SELECT avg(r.lift_s) FROM reps r JOIN workout_sets s2 ON s2.id = r.set_id
                WHERE s2.workout_id = w.id AND NOT r.calibration AND r.arm = 0) AS lift_s
        FROM workouts w JOIN workout_sets s ON s.workout_id = w.id AND s.spotted
        LEFT JOIN rep_verdicts v ON v.set_id = s.id
        GROUP BY w.id ORDER BY w.day, w.id""").fetchall()


def week(conn, today: date | None = None) -> list[dict]:
    """Monday to Sunday of this week: done / today / missed / future."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    days = {r["day"] for r in conn.execute(
        "SELECT DISTINCT day FROM workouts WHERE day >= %s AND day < %s",
        (monday, monday + timedelta(days=7))).fetchall()}
    out = []
    for i in range(7):
        d = monday + timedelta(days=i)
        state = ("done" if d in days else "today" if d == today
                 else "missed" if d < today else "future")
        if d == today and d in days:
            state = "today-done"
        out.append({"day": d.isoformat(), "state": state})
    return out


# ------------------------------------------------------------------ settings and shares
def get_setting(conn, key: str, default=None):
    row = conn.execute("SELECT value FROM app_settings WHERE key = %s", (key,)).fetchone()
    return default if row is None else row["value"]


def set_setting(conn, key: str, value) -> None:
    conn.execute("INSERT INTO app_settings (key, value) VALUES (%s, %s) "
                 "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (key, Jsonb(value)))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_share(conn, workout_id: int, token: str, days: int) -> datetime:
    expires = datetime.now(UTC) + timedelta(days=days)
    conn.execute("INSERT INTO share_links (token_hash, workout_id, expires_at) VALUES (%s, %s, %s)",
                 (token_hash(token), workout_id, expires))
    return expires


def list_shares(conn) -> list[dict]:
    return conn.execute("""
        SELECT s.token_hash, s.workout_id, s.expires_at, s.revoked, s.created_at, w.name, w.day
        FROM share_links s JOIN workouts w ON w.id = s.workout_id
        ORDER BY s.created_at DESC""").fetchall()


def revoke_share(conn, hashed: str) -> None:
    conn.execute("UPDATE share_links SET revoked = true WHERE token_hash = %s", (hashed,))


def shared_workout(conn, token: str) -> int | None:
    """The workout a share token opens, if it's valid: not revoked and not expired."""
    row = conn.execute(
        "SELECT workout_id FROM share_links WHERE token_hash = %s AND NOT revoked "
        "AND expires_at > now()", (token_hash(token),)).fetchone()
    return None if row is None else row["workout_id"]


def any_share_active(conn) -> bool:
    return conn.execute("SELECT 1 FROM share_links WHERE NOT revoked AND expires_at > now() "
                        "LIMIT 1").fetchone() is not None


def to_json(obj) -> str:
    return json.dumps(obj, default=str)
