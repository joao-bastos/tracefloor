-- S1: Continuous 15-minute tick engine, persistent inter-tick line state, live station status,
-- and 24h sandbox mode (AD-026). Strictly additive so saved games are preserved.

ALTER TABLE app.games
    ADD COLUMN mode text NOT NULL DEFAULT 'level' CHECK (mode IN ('level', 'sandbox')),
    ADD COLUMN auto_replenish boolean NOT NULL DEFAULT false;

ALTER TABLE app.games
    ALTER COLUMN shift_count DROP NOT NULL;

ALTER TABLE app.games
    DROP CONSTRAINT IF EXISTS games_shifts_run_check;

ALTER TABLE app.games
    ADD CONSTRAINT games_shifts_run_check
    CHECK (shifts_run >= 0 AND (shift_count IS NULL OR shifts_run <= shift_count));

ALTER TABLE mes.shifts
    ADD COLUMN elapsed_minutes integer NOT NULL DEFAULT 480
        CHECK (elapsed_minutes BETWEEN 0 AND 480),
    ADD COLUMN status text NOT NULL DEFAULT 'completed'
        CHECK (status IN ('in_progress', 'completed'));

ALTER TABLE mes.lines
    ADD COLUMN paused boolean NOT NULL DEFAULT false,
    ADD COLUMN active_stop_station_id text,
    ADD COLUMN active_stop_event_id text,
    ADD COLUMN active_stop_class text,
    ADD COLUMN active_stop_symptom text,
    ADD COLUMN active_stop_remaining_min integer NOT NULL DEFAULT 0
        CHECK (active_stop_remaining_min >= 0),
    ADD COLUMN mounted_film_lot_id text,
    ADD COLUMN mounted_film_shift_id text;

ALTER TABLE mes.shift_metrics
    ADD COLUMN ideal_run_time double precision NOT NULL DEFAULT 0;

UPDATE mes.shift_metrics
   SET ideal_run_time = total_count / 100.0
 WHERE ideal_run_time = 0 AND total_count > 0;

ALTER TABLE mes.station_metrics
    ADD COLUMN live_status text NOT NULL DEFAULT 'running'
        CHECK (live_status IN ('running', 'stopped', 'setup', 'paused', 'starved', 'maintenance', 'idle'));

UPDATE mes.station_metrics
   SET live_status = CASE
       WHEN status = 'idle' THEN 'idle'
       WHEN status = 'stopped' THEN 'stopped'
       ELSE 'running'
   END;
