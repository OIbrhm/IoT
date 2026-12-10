-- Spotter app tables (docs/prd-spotter.md section 7), next to the raw readings in schema.sql.
-- Safe to run again: nothing is dropped.

CREATE TABLE IF NOT EXISTS workouts (
    id          bigserial PRIMARY KEY,
    day         date NOT NULL,
    name        text NOT NULL,
    notes       text NOT NULL DEFAULT '',
    is_test     boolean NOT NULL DEFAULT false,   -- scripted-fault recording sessions
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS workout_sets (
    id            bigserial PRIMARY KEY,
    workout_id    bigint NOT NULL REFERENCES workouts ON DELETE CASCADE,
    exercise      text NOT NULL,
    position      int NOT NULL,                  -- order within the workout
    weight_kg     real,
    reps          int,
    rpe           real,                          -- logged by the athlete
    note          text NOT NULL DEFAULT '',
    spotted       boolean NOT NULL DEFAULT false, -- "Spot this set": band tracking
    session_id    text,                          -- the recording (sessions.session_id)
    estimated_rpe real,                          -- from rep speed loss + heart rate
    done          boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS workout_sets_workout ON workout_sets (workout_id, position);

-- One row per rep per arm, from the coach
CREATE TABLE IF NOT EXISTS reps (
    id                bigserial PRIMARY KEY,
    set_id            bigint NOT NULL REFERENCES workout_sets ON DELETE CASCADE,
    arm               smallint NOT NULL,          -- 0 = right, 1 = left
    number            int NOT NULL,
    start_s           double precision NOT NULL,  -- on the right band's clock
    end_s             double precision NOT NULL,
    top_deg           real NOT NULL,
    hand_rise_deg     real NOT NULL,
    lift_s            real NOT NULL,
    lower_s           real NOT NULL,
    upper_forward_deg real NOT NULL,
    calibration       boolean NOT NULL DEFAULT false
);

-- One row per checked rep (a right/left pair, or one arm alone)
CREATE TABLE IF NOT EXISTS rep_verdicts (
    id           bigserial PRIMARY KEY,
    set_id       bigint NOT NULL REFERENCES workout_sets ON DELETE CASCADE,
    position     int NOT NULL,
    right_rep    bigint REFERENCES reps ON DELETE SET NULL,
    left_rep     bigint REFERENCES reps ON DELETE SET NULL,
    faults       jsonb NOT NULL,                  -- [{name, arm, label}]
    main_fault   text,                            -- label of the cued fault, NULL = clean
    athlete_label text,                           -- relabelled in the debrief; NULL = agrees
    effort       real                             -- activation estimate (beta)
);

-- One row per band set: what the fusion decided
CREATE TABLE IF NOT EXISTS set_results (
    set_id        bigint PRIMARY KEY REFERENCES workout_sets ON DELETE CASCADE,
    fatigue       jsonb NOT NULL,                 -- votes, heart rate, reason
    load_change   real,                           -- suggested change for the next set, kg
    load_reason   text,
    rpe_reason    text,
    rest_s        real,                           -- rest taken before the next set
    actions       jsonb NOT NULL DEFAULT '[]',    -- every fusion action fired, with reasons
    baseline      jsonb                           -- calibration baselines per arm
);

CREATE TABLE IF NOT EXISTS app_settings (
    key    text PRIMARY KEY,
    value  jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS share_links (
    token_hash  text PRIMARY KEY,                 -- sha256 of the token; the token itself isn't stored
    workout_id  bigint NOT NULL REFERENCES workouts ON DELETE CASCADE,
    expires_at  timestamptz NOT NULL,
    revoked     boolean NOT NULL DEFAULT false,
    created_at  timestamptz NOT NULL DEFAULT now()
);
