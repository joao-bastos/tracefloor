-- What the AI produces, apart from the factory's records: in `mes`, the AI would read its own old
-- conclusions as facts (AD-024).
CREATE SCHEMA ai;

-- One attempt to explain one incident, kept when it fails too: a failure also spent tokens.
CREATE TABLE ai.triage_runs (
    game_id       text NOT NULL,
    run_id        text NOT NULL,
    incident_id   text NOT NULL,
    status        text NOT NULL CHECK (status IN ('completed', 'failed')),
    error_code    text,
    model         text NOT NULL,
    dossier       jsonb,
    tool_calls    jsonb NOT NULL,
    input_tokens  integer NOT NULL CHECK (input_tokens >= 0),
    output_tokens integer NOT NULL CHECK (output_tokens >= 0),
    latency_ms    integer NOT NULL CHECK (latency_ms >= 0),
    created_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (game_id, run_id),
    FOREIGN KEY (game_id, incident_id) REFERENCES mes.incidents ON DELETE CASCADE,
    CHECK ((status = 'completed') = (dossier IS NOT NULL)),
    CHECK ((status = 'failed') = (error_code IS NOT NULL))
);

-- The role the AI's tools read as: `mes` and nothing else (AD-012). It cannot log in, so it has no
-- password. Roles belong to the whole server, not to one database, so it may already exist.
DO $$
BEGIN
    CREATE ROLE mes_reader NOLOGIN;
EXCEPTION
    WHEN duplicate_object OR unique_violation THEN NULL;
END
$$;

GRANT mes_reader TO CURRENT_USER;
GRANT USAGE ON SCHEMA mes TO mes_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mes TO mes_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA mes GRANT SELECT ON TABLES TO mes_reader;
