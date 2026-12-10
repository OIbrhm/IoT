# ruff: noqa: E501, B008
# (E501: the exported page is one HTML template; B008: Depends() defaults are FastAPI's idiom)
"""Spotter's server: the app's API, the live WebSocket, and the built app itself.

    uv run python -m gateway.server            open http://127.0.0.1:8765 in the browser
    uv run python -m gateway.server --dev      API only (run the app with `npm run dev` in app/)

Security (docs/prd-spotter.md section 6):
- A passphrase set on first run (scrypt-hashed in the database); logging in gives a signed,
  HTTP-only cookie that lasts 30 days.
- Only the laptop itself is answered, except for share links while one is active: the server
  listens on the network so a coach on the same Wi-Fi can open a link, but every other
  request from another device is refused.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import html
import secrets
import time
import webbrowser
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

from gateway import app_db
from gateway.live_service import LiveService

APP_DIST = Path(__file__).resolve().parent.parent / "app" / "dist"
COOKIE = "spotter"
SESSION_DAYS = 30
LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}
CURLS = ("Dumbbell curl", "Hammer curl", "Barbell curl", "Incline curl", "Preacher curl")
EXERCISES = (*CURLS, "Back squat", "Bench press", "Deadlift", "Overhead press", "Barbell row",
             "Pull-up", "Lat pulldown", "Romanian deadlift", "Lateral raise")
DEFAULT_SETTINGS = {"cue_mode": "faults", "cue_device": "browser", "rest_bpm": None,
                    "theme": "dark", "voice": "laptop", "band_name": "arm-0"}

app = FastAPI(title="Spotter", docs_url="/api/docs", openapi_url="/api/openapi.json")
service = LiveService()
_conn = None


def db():
    global _conn
    if _conn is None or _conn.closed:
        _conn = app_db.connect()
    return _conn


# ------------------------------------------------------------------ network and auth
@app.middleware("http")
async def laptop_only(request: Request, call_next):
    host = request.client.host if request.client else ""
    shared = request.url.path.startswith(("/api/share/", "/s/", "/assets/"))
    if host not in LOCAL and not (shared and app_db.any_share_active(db())):
        return JSONResponse({"detail": "Spotter only answers this laptop."}, status_code=403)
    return await call_next(request)


def _secret(conn) -> bytes:
    s = app_db.get_setting(conn, "cookie_secret")
    if s is None:
        s = secrets.token_hex(32)
        app_db.set_setting(conn, "cookie_secret", s)
    return bytes.fromhex(s)


def _sign(conn, expires: int) -> str:
    mac = hmac.new(_secret(conn), str(expires).encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{mac}"


def _valid(conn, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    expires, mac = token.split(".", 1)
    good = hmac.new(_secret(conn), expires.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, good) and expires.isdigit() and int(expires) > time.time()


def signed_in(request: Request):
    conn = db()
    if not _valid(conn, request.cookies.get(COOKIE)):
        raise HTTPException(401, "Sign in first.")
    return conn


def _hash(passphrase: str, salt: bytes) -> str:
    return hashlib.scrypt(passphrase.encode(), salt=salt, n=2**14, r=8, p=1).hex()


class Passphrase(BaseModel):
    passphrase: str


@app.get("/api/auth")
def auth_status(request: Request):
    conn = db()
    return {"has_passphrase": app_db.get_setting(conn, "passphrase") is not None,
            "signed_in": _valid(conn, request.cookies.get(COOKIE))}


def _cookie(response: Response, conn) -> None:
    expires = int(time.time()) + SESSION_DAYS * 86400
    response.set_cookie(COOKIE, _sign(conn, expires), max_age=SESSION_DAYS * 86400,
                        httponly=True, samesite="strict")


@app.post("/api/auth/setup")
def auth_setup(body: Passphrase, response: Response):
    conn = db()
    if app_db.get_setting(conn, "passphrase") is not None:
        raise HTTPException(409, "A passphrase is already set. Sign in instead.")
    if len(body.passphrase) < 8:
        raise HTTPException(422, "Use at least 8 characters.")
    salt = secrets.token_bytes(16)
    app_db.set_setting(conn, "passphrase", {"salt": salt.hex(), "hash": _hash(body.passphrase, salt)})
    _cookie(response, conn)
    return {"ok": True}


@app.post("/api/auth/login")
def auth_login(body: Passphrase, response: Response):
    conn = db()
    saved = app_db.get_setting(conn, "passphrase")
    if saved is None:
        raise HTTPException(409, "No passphrase yet. Set one first.")
    good = _hash(body.passphrase, bytes.fromhex(saved["salt"]))
    if not hmac.compare_digest(good, saved["hash"]):
        time.sleep(0.5)  # slows guessing
        raise HTTPException(401, "That passphrase didn't match.")
    _cookie(response, conn)
    return {"ok": True}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


class NewPassphrase(BaseModel):
    current: str
    new: str


@app.post("/api/auth/change")
def auth_change(body: NewPassphrase, conn=Depends(signed_in)):
    saved = app_db.get_setting(conn, "passphrase")
    if not hmac.compare_digest(_hash(body.current, bytes.fromhex(saved["salt"])), saved["hash"]):
        raise HTTPException(401, "The current passphrase didn't match.")
    if len(body.new) < 8:
        raise HTTPException(422, "Use at least 8 characters.")
    salt = secrets.token_bytes(16)
    app_db.set_setting(conn, "passphrase", {"salt": salt.hex(), "hash": _hash(body.new, salt)})
    return {"ok": True}


# ------------------------------------------------------------------ workouts
@app.get("/api/meta")
def meta(conn=Depends(signed_in)):
    return {"exercises": EXERCISES, "curls": CURLS, "today": date.today().isoformat()}


@app.get("/api/today")
def today(conn=Depends(signed_in)):
    last = app_db.last_workout(conn)
    todays = [w for w in app_db.list_workouts(conn, 20) if w["day"] == date.today()]
    return {"week": app_db.week(conn), "last": last,
            "today": [app_db.get_workout(conn, w["id"]) for w in todays]}


@app.get("/api/workouts")
def workouts(conn=Depends(signed_in)):
    return app_db.list_workouts(conn)


class NewWorkout(BaseModel):
    name: str = "Arms"
    day: date | None = None


@app.post("/api/workouts")
def new_workout(body: NewWorkout, conn=Depends(signed_in)):
    return {"id": app_db.create_workout(conn, body.name, body.day)}


@app.post("/api/workouts/{workout_id}/repeat")
def repeat(workout_id: int, conn=Depends(signed_in)):
    return {"id": app_db.repeat_workout(conn, workout_id)}


@app.get("/api/workouts/{workout_id}")
def workout(workout_id: int, conn=Depends(signed_in)):
    w = app_db.get_workout(conn, workout_id)
    if w is None:
        raise HTTPException(404, "No such workout.")
    return w


class WorkoutEdit(BaseModel):
    name: str | None = None
    notes: str | None = None


@app.patch("/api/workouts/{workout_id}")
def edit_workout(workout_id: int, body: WorkoutEdit, conn=Depends(signed_in)):
    app_db.update_workout(conn, workout_id, **body.model_dump(exclude_none=True))
    return {"ok": True}


@app.delete("/api/workouts/{workout_id}")
def remove_workout(workout_id: int, conn=Depends(signed_in)):
    app_db.delete_workout(conn, workout_id)
    return {"ok": True}


class SetBody(BaseModel):
    exercise: str | None = None
    weight_kg: float | None = None
    reps: int | None = None
    rpe: float | None = None
    note: str | None = None
    done: bool | None = None
    position: int | None = None


@app.post("/api/workouts/{workout_id}/sets")
def new_set(workout_id: int, body: SetBody, conn=Depends(signed_in)):
    fields = body.model_dump(exclude_none=True)
    fields.setdefault("exercise", "Dumbbell curl")
    return {"id": app_db.add_set(conn, workout_id, **fields)}


@app.patch("/api/sets/{set_id}")
def edit_set(set_id: int, body: SetBody, conn=Depends(signed_in)):
    app_db.update_set(conn, set_id, **body.model_dump(exclude_unset=True))
    return {"ok": True}


@app.delete("/api/sets/{set_id}")
def remove_set(set_id: int, conn=Depends(signed_in)):
    app_db.delete_set(conn, set_id)
    return {"ok": True}


class Relabel(BaseModel):
    label: str | None


@app.post("/api/verdicts/{verdict_id}/label")
def relabel(verdict_id: int, body: Relabel, conn=Depends(signed_in)):
    app_db.relabel(conn, verdict_id, body.label)
    return {"ok": True}


@app.get("/api/progress")
def progress(conn=Depends(signed_in)):
    return app_db.progress(conn)


@app.get("/api/settings")
def get_settings(conn=Depends(signed_in)):
    return {**DEFAULT_SETTINGS, **(app_db.get_setting(conn, "app") or {})}


@app.put("/api/settings")
def put_settings(body: dict, conn=Depends(signed_in)):
    current = {**DEFAULT_SETTINGS, **(app_db.get_setting(conn, "app") or {})}
    current.update({k: v for k, v in body.items() if k in DEFAULT_SETTINGS})
    app_db.set_setting(conn, "app", current)
    service.settings.update(current)
    return current


# ------------------------------------------------------------------ live band session
class LiveStart(BaseModel):
    workout_id: int
    exercise: str = "Dumbbell curl"
    weight_kg: float | None = None
    demo: bool = False


@app.post("/api/live/start")
async def live_start(body: LiveStart, conn=Depends(signed_in)):
    if body.exercise not in CURLS:
        raise HTTPException(422, "Band tracking is only validated for curls.")
    settings = get_settings(conn)
    try:
        await service.start(conn, body.workout_id, body.exercise, body.weight_kg, body.demo,
                            settings)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return service.snapshot()


@app.post("/api/live/stop")
async def live_stop(conn=Depends(signed_in)):
    return await service.stop()


@app.post("/api/live/recalibrate")
async def live_recalibrate(conn=Depends(signed_in)):
    await service.redo_calibration()
    return {"ok": True}


class LoadChange(BaseModel):
    change_kg: float


@app.post("/api/live/load")
def live_load(body: LoadChange, conn=Depends(signed_in)):
    service.apply_load(body.change_kg)
    return {"ok": True, "weight": service.weight}


@app.get("/api/live")
def live_state(conn=Depends(signed_in)):
    return {**service.snapshot(), "log": service.log[-20:], "sets": service.sets_done}


@app.websocket("/ws/live")
async def live_ws(ws: WebSocket):
    host = ws.client.host if ws.client else ""
    if host not in LOCAL or not _valid(db(), ws.cookies.get(COOKIE)):
        await ws.close(code=4401)
        return
    await ws.accept()
    q: asyncio.Queue = asyncio.Queue()
    service.clients.add(q)
    try:
        while True:
            await ws.send_text(await q.get())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        service.clients.discard(q)


# ------------------------------------------------------------------ sharing and export
class ShareBody(BaseModel):
    days: int = 7


@app.post("/api/workouts/{workout_id}/share")
def share(workout_id: int, body: ShareBody, request: Request, conn=Depends(signed_in)):
    token = secrets.token_urlsafe(16)  # 128 random bits
    expires = app_db.create_share(conn, workout_id, token, max(1, min(body.days, 30)))
    return {"path": f"/s/{token}", "expires_at": expires}


@app.get("/api/shares")
def shares(conn=Depends(signed_in)):
    return app_db.list_shares(conn)


@app.delete("/api/shares/{token_hash}")
def unshare(token_hash: str, conn=Depends(signed_in)):
    app_db.revoke_share(conn, token_hash)
    return {"ok": True}


@app.get("/api/share/{token}")
def shared(token: str):
    conn = db()
    workout_id = app_db.shared_workout(conn, token)
    if workout_id is None:
        raise HTTPException(404, "This link has expired or was revoked.")
    return app_db.get_workout(conn, workout_id)


@app.get("/api/workouts/{workout_id}/export")
def export(workout_id: int, conn=Depends(signed_in)):
    w = app_db.get_workout(conn, workout_id)
    if w is None:
        raise HTTPException(404, "No such workout.")
    page = export_page(w)
    name = f"spotter-{w['day']}-{w['name']}.html".replace(" ", "-").lower()
    return HTMLResponse(page, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def export_page(w: dict) -> str:
    """One self-contained, read-only HTML debrief (no scripts, no outside requests)."""
    e = html.escape
    rows = []
    for s in w["sets"]:
        verdicts = s["verdicts"]
        faults = [v.get("athlete_label") or v.get("main_fault") for v in verdicts]
        faults = [f for f in faults if f and f != "normal"]
        res = s.get("result") or {}
        fat = (res.get("fatigue") or {}).get("reason", "") if res else ""
        rows.append(
            f"<tr><td>{e(s['exercise'])}</td><td>{s['weight_kg'] or ''}</td>"
            f"<td>{s['reps'] or ''}</td><td>{s['rpe'] or ''}</td>"
            f"<td>{s['estimated_rpe'] or ''}</td><td>{len(verdicts) - len(faults) if verdicts else ''}"
            f"</td><td>{e(', '.join(faults)) or ('none' if verdicts else '')}</td>"
            f"<td>{e(fat)}</td></tr>")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(w['name'])} · Spotter</title>
<style>body{{font:15px/1.5 Georgia,serif;background:#0e1519;color:#f1efeb;margin:0;padding:48px 24px}}
main{{max-width:900px;margin:auto}}h1{{font-size:44px;font-weight:600;margin:0 0 28px}}
table{{border-collapse:collapse;width:100%;font:13px/1.4 ui-monospace,Menlo,monospace}}
th,td{{text-align:left;padding:10px 8px;border-bottom:1px solid rgba(241,239,235,.12)}}
th{{color:#e5b986;font-weight:500;text-transform:uppercase;letter-spacing:.1em;font-size:11px}}
p{{color:rgba(241,239,235,.7)}}</style></head><body><main>
<h1>{e(w['name'])}, {e(str(w['day']))}</h1>
<table><tr><th>Exercise</th><th>kg</th><th>Reps</th><th>RPE</th><th>Est. RPE</th><th>Clean</th>
<th>Faults</th><th>Fatigue</th></tr>{''.join(rows)}</table>
<p>Exported from Spotter. Read-only copy; band-tracked sets show the coach's verdicts.</p>
</main></body></html>"""


# ------------------------------------------------------------------ the app itself
if APP_DIST.exists():
    app.mount("/assets", StaticFiles(directory=APP_DIST / "assets"), name="assets")


@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    target = APP_DIST / path
    if path and target.is_file():
        return FileResponse(target)
    index = APP_DIST / "index.html"
    if not index.exists():
        return HTMLResponse("<p>Build the app first: <code>cd app && npm install && npm run build"
                            "</code></p>", status_code=503)
    return FileResponse(index)


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--dev", action="store_true", help="API only; don't open the browser")
    args = ap.parse_args()
    db()  # fail early if the database isn't running
    service.settings = {**DEFAULT_SETTINGS, **(app_db.get_setting(db(), "app") or {})}
    if not args.dev:
        webbrowser.open(f"http://127.0.0.1:{args.port}")
    # Listens on the network for share links; the middleware answers only this laptop
    # otherwise.
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
