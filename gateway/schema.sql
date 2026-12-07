-- Tables for recorded sessions (ADR-010). Safe to run again: nothing is dropped.
--
-- Readings are kept in raw sensor units (as the board sent them), so nothing is lost
-- by rounding. The imu_si view converts them to g and degrees per second.

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- One row per recording
CREATE TABLE IF NOT EXISTS sessions (
    session_id     text PRIMARY KEY,
    started_at     timestamptz NOT NULL,
    source         text NOT NULL,          -- e.g. 'ble arm-0' or 'usb COM5'
    format_version int NOT NULL,           -- frame format (ADR-014)
    meta           jsonb NOT NULL          -- everything in meta.json, including the summary
);

-- Motion: one row per reading, 100 per second per arm
CREATE TABLE IF NOT EXISTS imu (
    time       timestamptz NOT NULL,       -- wall-clock time (board clock, anchored to the laptop)
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,          -- 0 = right, 1 = left
    t_us       bigint NOT NULL,            -- board clock, microseconds (what analysis should use)
    seq        integer NOT NULL,           -- frame number (gaps = lost frames)
    upper_ok   boolean NOT NULL,
    wrist_ok   boolean NOT NULL,
    upper_ax smallint, upper_ay smallint, upper_az smallint,
    upper_gx smallint, upper_gy smallint, upper_gz smallint,
    wrist_ax smallint, wrist_ay smallint, wrist_az smallint,
    wrist_gx smallint, wrist_gy smallint, wrist_gz smallint,
    host_t     double precision            -- laptop arrival time (perf_counter, seconds)
);
SELECT create_hypertable('imu', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS imu_session_time ON imu (session_id, time);

-- Pulse sensor: one row per sample, about 200 per second per arm
CREATE TABLE IF NOT EXISTS ppg (
    time       timestamptz NOT NULL,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,
    t_us       bigint NOT NULL,            -- estimated sample time on the board clock
    seq        integer NOT NULL,
    red        integer NOT NULL,           -- 18-bit light readings
    ir         integer NOT NULL,
    host_t     double precision
);
SELECT create_hypertable('ppg', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS ppg_session_time ON ppg (session_id, time);

-- Board health: one row per second per arm
CREATE TABLE IF NOT EXISTS status (
    time       timestamptz NOT NULL,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,
    t_us       bigint NOT NULL,
    seq        integer NOT NULL,
    bad_reads  bigint NOT NULL,
    dropped    bigint NOT NULL,
    resets     bigint NOT NULL,
    host_t     double precision
);
SELECT create_hypertable('status', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);

-- Muscle activity (MyoWare 2.0 EMG): RAW at 1 kHz, ENV (envelope) at 200 Hz, 12-bit ADC counts
CREATE TABLE IF NOT EXISTS emg_raw (
    time       timestamptz NOT NULL,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,
    t_us       bigint NOT NULL,            -- estimated sample time on the board clock
    seq        integer NOT NULL,
    adc        smallint NOT NULL,          -- 0-4095; RAW is centred near half the supply
    host_t     double precision
);
SELECT create_hypertable('emg_raw', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS emg_raw_session_time ON emg_raw (session_id, time);

CREATE TABLE IF NOT EXISTS emg_env (
    time       timestamptz NOT NULL,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,
    t_us       bigint NOT NULL,
    seq        integer NOT NULL,
    adc        smallint NOT NULL,          -- 0-4095; low = relaxed
    host_t     double precision
);
SELECT create_hypertable('emg_env', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS emg_env_session_time ON emg_env (session_id, time);

-- Clock sync (ADR-016): when each status frame from arm 1 reached arm 0. Pairs of
-- (arm 0 clock, arm 1 clock) for the same moment, used to put arm 1 on arm 0's clock.
CREATE TABLE IF NOT EXISTS sync (
    time       timestamptz NOT NULL,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    arm        smallint NOT NULL,          -- the arm that measured the arrival (0)
    t_us       bigint NOT NULL,            -- arrival, on this arm's clock
    seq        integer NOT NULL,
    peer_t_us  bigint NOT NULL,            -- when the other arm sent it, on its own clock
    host_t     double precision
);
SELECT create_hypertable('sync', by_range('time', INTERVAL '1 day'), if_not_exists => TRUE);

-- Motion in physical units: g and degrees per second (must match frames.py)
CREATE OR REPLACE VIEW imu_si AS
SELECT time, session_id, arm, t_us, upper_ok, wrist_ok,
       upper_ax / 8192.0 AS upper_ax_g,   upper_ay / 8192.0 AS upper_ay_g,
       upper_az / 8192.0 AS upper_az_g,
       upper_gx / 32.8   AS upper_gx_dps, upper_gy / 32.8   AS upper_gy_dps,
       upper_gz / 32.8   AS upper_gz_dps,
       wrist_ax / 8192.0 AS wrist_ax_g,   wrist_ay / 8192.0 AS wrist_ay_g,
       wrist_az / 8192.0 AS wrist_az_g,
       wrist_gx / 32.8   AS wrist_gx_dps, wrist_gy / 32.8   AS wrist_gy_dps,
       wrist_gz / 32.8   AS wrist_gz_dps
FROM imu;
