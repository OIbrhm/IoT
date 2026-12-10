# Spotter: curl-coaching bands

Two wearable bands that watch your arms while you do dumbbell curls. They spot bad form (elbow drifting forward, swinging, half reps, dropping the weight too fast, one arm lagging) and tell you out loud, rep by rep. A pulse sensor and the movement data together estimate effort and fatigue, and the app suggests when to stop a set and how long to rest.

**Contents**
- [Run the app: step-by-step guide](#run-the-app-step-by-step-guide-no-experience-needed)
- [Repository layout](#repository-layout)
- [For developers](#for-developers)

---

## Run the app: step-by-step guide (no experience needed)

This guide is for a **Windows** computer. It assumes the two bands are already built and charged. You only type what is shown in the grey boxes. Copy each one exactly (select it, `Ctrl+C`, then right-click in the window to paste) and press **Enter**.

Expect about 30–45 minutes the first time, mostly waiting for downloads. After that, starting the app takes about 1 minute (see [Every time after the first](#every-time-after-the-first)).

### Step 1: Install three free programs

Install them one at a time. Accept the default options each time.

1. **Docker Desktop** stores your workouts. Download it from <https://www.docker.com/products/docker-desktop/>, run the installer, and **restart the computer** when it asks. Open Docker Desktop once afterwards and accept the terms. There's no need to sign in; you can skip that.
2. **Node.js** builds the app's screens. Go to <https://nodejs.org>, click the big **LTS** button, and run the installer.
3. **uv** runs the Python part. Click the Start button, type `PowerShell`, and open **Windows PowerShell**. Paste this and press Enter:
   ```
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   When it finishes, **close the PowerShell window**.

### Step 2: Download the project

1. On this project's GitHub page, click the green **Code** button, then **Download ZIP**.
2. Open your **Downloads** folder, right-click the ZIP file, and choose **Extract All…** then **Extract**.
3. Move the extracted folder somewhere easy to find, such as **Documents**, and rename it `Spotter`.

### Step 3: Open PowerShell inside the project folder

1. Open the `Spotter` folder in File Explorer. You should see files such as `README.md` and folders such as `app` and `gateway`. If you only see one folder, open that folder first.
2. Click the **address bar** at the top of the window (where the folder path is shown), type `powershell`, and press **Enter**.

A blue or black window opens. **Every command below goes in this window.**

### Step 4: Choose a database password

1. Paste these two lines (press Enter after each):
   ```
   copy .env.example .env
   notepad .env
   ```
2. Notepad opens with a small file. Replace **both** `change-me` words with the **same** new password of your choice (letters and numbers only, no spaces).
3. Save (`Ctrl+S`) and close Notepad.

You won't need this password again; the app reads it from the file.

### Step 5: Start the database

1. Open **Docker Desktop** and wait until it says it's running (a green "Engine running" in the bottom-left corner).
2. In PowerShell, paste:
   ```
   docker compose up -d
   ```
   The first time it downloads the database, which takes a few minutes. It's done when you see `Started` and can type again.

### Step 6: Install the project (first time only)

Paste these one at a time and wait for each to finish (a few minutes each, the first time):
```
uv sync
```
```
cd app
npm install
npm run build
cd ..
```
Yellow "warning" lines are normal. Only red lines that say **error** matter (see [If something goes wrong](#if-something-goes-wrong)).

### Step 7 (optional): Load the recorded sessions

This adds the author's recorded workouts to the app's history, so the History and Progress screens have something to show:
```
uv run python -m gateway.import_history
```

### Step 8: Start the app

```
uv run python -m gateway.server
```
Your web browser opens the app at <http://127.0.0.1:8765>. If it doesn't, copy that address into your browser.

- **First time only:** choose a passphrase of at least 8 characters. This is your login for the app; write it down.
- **Keep the PowerShell window open** while you use the app. Closing it stops the app.

### Step 9: Try it without the bands

On the **Today** screen, click **Run the demo**, then **Play the demo**. A recorded set plays through the live coach, so you can see and hear exactly what happens during a real set.

### Step 10: Use it with the bands

**Pair the right band with your computer (first time only).** The right band is the one with the pulse sensor; it's the only band that talks to the computer.

1. Switch on the right band and plug it into the computer with its USB cable.
2. Find its port name: right-click the Start button, choose **Device Manager**, and open **Ports (COM & LPT)**. Note the name in brackets, such as `COM5`.
3. In PowerShell, paste this, changing `COM5` to your port name. It shows what the band prints for the next 2 minutes:
   ```
   uv run python -m gateway.record_usb --session pairing --port COM5 --seconds 120 --no-db
   ```
4. In Windows, open **Settings → Bluetooth & devices → Add device → Bluetooth** and choose **arm-0**.
5. Windows asks for a PIN. In PowerShell, look for a line containing `PAIRING PASSKEY: 123456`. Type those six digits into Windows and confirm.
6. Press `Ctrl+C` in PowerShell to stop. Delete the folder `data\raw\pairing`, which was only used for pairing. Unplug the cable.

<!-- **Coach a real set:**

1. Start the app (Step 8) and switch on **both** bands. Strap them on: the box goes on the upper arm and the small sensor on the wrist.
2. On **Today**, click **Start a workout**, then **Add exercise**, then **Spot this set**.
3. Enter the weight and click **Connect and start**.
4. Follow the voice: hang your arms still, then do **three slow, full curls** so the bands learn your normal rep. When you hear **"Calibrated. Start your set"**, do your set. The coach calls out faults as they happen.
5. After the set, the **debrief** shows each rep. Tap a rep to correct its label if the coach got it wrong. -->

### Stopping

1. Click into the PowerShell window and press `Ctrl+C`.
2. To stop the database as well, paste:
   ```
   docker compose stop
   ```
   Your workouts are kept.

### Every time after the first

1. Open **Docker Desktop** and wait for "Engine running".
2. Open PowerShell in the `Spotter` folder (Step 3).
3. Paste:
   ```
   docker compose up -d
   uv run python -m gateway.server
   ```

<!-- ### If something goes wrong

| What you see | What to do |
|---|---|
| `docker` or `uv` or `npm` "is not recognized" | Close PowerShell, open it again in the folder (Step 3). If that doesn't fix it, restart the computer. Still failing? Re-run the installer from Step 1. |
| Docker error mentioning "pipe" or "daemon" | Docker Desktop isn't running. Open it, wait for "Engine running", then try again. |
| "set POSTGRES_PASSWORD in .env" | Step 4 was skipped or the file wasn't saved. Do Step 4 again. |
| The app says it can't reach the database | Run `docker compose up -d`, then start the app again. |
| "arm-0 not found" | The right band is off, out of range, or connected to another device. Switch it off and on, then click **Connect and start** again. |
| "The band refused: this laptop is not paired" | Do the pairing in Step 10 (first part). |
| "Could not subscribe" or "MTU is too small" | In Windows **Bluetooth & devices**, remove **arm-0**, switch the band off and on, and pair again. |
| "address already in use" | The app is already running in another PowerShell window. Use that one, or close it first. |
| Forgot the app passphrase | There is no reset button, to keep the data private. To start completely fresh, run `docker compose down -v` (**this deletes all saved workouts**), then repeat Steps 5, 7 and 8. |

**Privacy:** everything stays on your computer. The database and the app only answer this computer. The one exception is a coach share link: it's read-only, shows one workout, and expires.

--- -->

## Repository layout

| Folder | Contents |
|---|---|
| [`firmware/`](firmware/) | ESP-IDF project for the ESP32 bands (drivers, sampling, BLE / ESP-NOW) |
| [`tools/cv/`](tools/cv/) | Computer-vision pipeline: pose → joint angles → synthetic IMU (emulation) → validation |
| [`analysis/`](analysis/) | Signal-processing reference implementations (Python) + notebooks |
| [`gateway/`](gateway/) | Recorders (BLE/USB) → TimescaleDB; live coach; FastAPI + WebSocket server for the app |
| [`app/`](app/) | Spotter web app (React + TypeScript): training log, live coaching, debrief, progress |
| [`data/`](data/) | Session data (Parquet) + [data card](data/DATASET.md). Single participant (the author), own consent. **No video.** |
| [`docs/`](docs/) | Design log (ADRs), app PRD, phone prototype, report notes |

## For developers

```powershell
uv python install 3.12
uv sync
uv run pre-commit install    # git hooks
uv run ruff check .          # lint
uv run pytest                # tests
```

- Run the app's screens with live reloading: `uv run python -m gateway.server --dev`, then `npm run dev` inside `app/`.
- Firmware toolchain and flashing: see [`firmware/README.md`](firmware/README.md).
- Replay or re-score recorded sessions: see [`gateway/README.md`](gateway/README.md) and the scripts in [`analysis/`](analysis/).
