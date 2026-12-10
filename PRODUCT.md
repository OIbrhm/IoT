# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Delegated (the author left the build to Claude after the grilling session on 10 Dec 2026): a Vite + React + TypeScript single-page app in `app/`, served by a FastAPI server inside the Python gateway (`gateway/server.py`), data in the existing TimescaleDB. Free and open-licence tools only; nothing paid.

## Users

- **Athlete** (primary): one lifter training alone, wearing the two curl bands, with the laptop on a bench nearby. Logs their workout and, for curls, wants form feedback they can't see in themselves.
- **Coach** (secondary): opens one session through a read-only share link from the athlete.

## Product Purpose

Spotter turns the bands' live coaching into an app: log a workout, switch on band tracking for a curl set, get fault cues as they happen, see what the fused sensors decide (end the set, rest longer, change the load), and review and track form over time.

## Positioning

The decisions come from fusing the bands' own sensors (two IMUs per arm, a pulse sensor on the biceps) on the laptop gateway, and every action shows the inputs and the reason it fired.

## Operating Context

- Used mid-workout: hands busy, glances at the screen between reps, cues heard rather than read.
- The laptop runs the gateway (Bluetooth to the bands) and the app in its browser; it works on any Wi-Fi or none.
- After the workout: debrief, relabelling, progress.

## Capabilities and Constraints

- Full spec: `docs/prd-spotter.md`.
- Band tracking is only validated for the standing dumbbell curl.
- The activation (muscle effort) model is weak and is shown as beta; it never triggers an action on its own.
- The phone app is a looks-like prototype only (Next steps); the laptop web app is the working product.
- kg only; dark and light themes.

## Brand Commitments

- Name: **Spotter**. Band option: **Spot this set**.
- Visual reference the author made binding: the workout tracking app in `docs/Workout tracking app design/`.
- Main titles in an elegant, regal serif; never a smaller subtitle above or below a title.

## Evidence on Hand

- Recorded sessions in `data/raw/` (s13–s16) with labels in `data/labels/`; fault-rule results in `data/processed/fault_eval.csv`.
- No users, testimonials or benchmarks beyond the author's own sessions. Single participant, the author, own consent.

## Product Principles

1. The bands do the watching; the screen is for glances.
2. Every automatic decision shows its inputs and its reason.
3. Be honest about accuracy: weak signals are labelled, never hidden or overstated.
4. Logging stays as fast as a paper notebook; band tracking is an option, not a gate.

## Accessibility & Inclusion

- Cues are both heard and shown; nothing relies on colour alone (faults carry names, arms carry R/L).
- WCAG AA contrast in both themes.
