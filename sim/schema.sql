-- MES schema. One SQLite file holds exactly one game (AD-008).
-- The MES tables never name the planted cause: it has to be found from the evidence.
-- The game table is not MES data and its level_id gives the cause away, so the AI agent must
-- never read it (AD-012).

CREATE TABLE game (
    game_id     TEXT PRIMARY KEY,
    level_id    TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    shift_count INTEGER NOT NULL,
    shifts_run  INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'finished'))
);

CREATE TABLE lines (line_id TEXT PRIMARY KEY);

CREATE TABLE stations (
    station_id TEXT PRIMARY KEY,
    line_id    TEXT NOT NULL REFERENCES lines,
    kind       TEXT NOT NULL CHECK (kind IN ('forming', 'flowpack', 'inspection')),
    position   INTEGER NOT NULL,
    UNIQUE (line_id, position)
);

CREATE TABLE skus (sku_id TEXT PRIMARY KEY);

CREATE TABLE shifts (
    shift_id TEXT PRIMARY KEY,
    number   INTEGER NOT NULL UNIQUE,
    day      INTEGER NOT NULL,
    shift    TEXT NOT NULL CHECK (shift IN ('T1', 'T2', 'T3'))
);

CREATE TABLE production_orders (
    order_id TEXT PRIMARY KEY,
    line_id  TEXT NOT NULL REFERENCES lines,
    sku_id   TEXT NOT NULL REFERENCES skus,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    produced INTEGER NOT NULL DEFAULT 0,
    status   TEXT NOT NULL DEFAULT 'planned'
             CHECK (status IN ('planned', 'running', 'completed', 'cancelled')),
    position INTEGER NOT NULL,
    origin   TEXT NOT NULL CHECK (origin IN ('level', 'player')),
    UNIQUE (line_id, position)
);

CREATE TABLE material_lots (
    lot_id         TEXT PRIMARY KEY,
    material       TEXT NOT NULL CHECK (material IN ('DOUGH', 'FILL', 'FILM', 'BOX')),
    quantity       REAL NOT NULL,
    remaining      REAL NOT NULL CHECK (remaining >= 0),
    unit           TEXT NOT NULL,
    received_order INTEGER NOT NULL,
    status         TEXT NOT NULL DEFAULT 'released'
                   CHECK (status IN ('released', 'in_use', 'consumed')),
    UNIQUE (material, received_order)
);

CREATE TABLE material_consumption (
    consumption_id INTEGER PRIMARY KEY,
    shift_id       TEXT NOT NULL REFERENCES shifts,
    line_id        TEXT NOT NULL REFERENCES lines,
    order_id       TEXT NOT NULL REFERENCES production_orders,
    lot_id         TEXT NOT NULL REFERENCES material_lots,
    quantity       REAL NOT NULL
);

CREATE TABLE downtime_events (
    event_id     TEXT PRIMARY KEY,
    shift_id     TEXT NOT NULL REFERENCES shifts,
    station_id   TEXT NOT NULL REFERENCES stations,
    class        TEXT NOT NULL CHECK (class IN ('unplanned', 'planned')),
    symptom      TEXT NOT NULL,
    start_minute INTEGER NOT NULL,
    minutes      INTEGER NOT NULL CHECK (minutes > 0)
);

CREATE TABLE shift_metrics (
    metric_id    TEXT PRIMARY KEY,
    shift_id     TEXT NOT NULL REFERENCES shifts,
    line_id      TEXT NOT NULL REFERENCES lines,
    planned_time REAL NOT NULL,
    run_time     REAL NOT NULL,
    total_count  INTEGER NOT NULL,
    good_count   INTEGER NOT NULL,
    availability REAL,
    performance  REAL,
    quality      REAL,
    oee          REAL,
    scrap_rate   REAL,
    UNIQUE (shift_id, line_id)
);

CREATE TABLE station_metrics (
    shift_id     TEXT NOT NULL REFERENCES shifts,
    station_id   TEXT NOT NULL REFERENCES stations,
    status       TEXT NOT NULL CHECK (status IN ('ok', 'alert', 'stopped', 'idle')),
    downtime_min INTEGER NOT NULL,
    scrap_count  INTEGER NOT NULL,
    scrap_rate   REAL NOT NULL,
    symptom      TEXT,
    PRIMARY KEY (shift_id, station_id)
);

CREATE TABLE incidents (
    incident_id TEXT PRIMARY KEY,
    shift_id    TEXT NOT NULL UNIQUE REFERENCES shifts,
    symptom     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed'))
);

CREATE TABLE incident_stations (
    incident_id TEXT NOT NULL REFERENCES incidents,
    station_id  TEXT NOT NULL REFERENCES stations,
    PRIMARY KEY (incident_id, station_id)
);
