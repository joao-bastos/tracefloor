-- Two schemas, both outside `public`:
--   app  what the game needs to run. app.games.level_id gives the planted cause away, so the AI
--        agent must never read this schema (AD-012).
--   mes  the factory's records. They never name the cause: it has to be found from the evidence.
--
-- Every key in mes starts with game_id, so the database itself refuses a row that points to a
-- record of another game (AD-013).

CREATE SCHEMA app;
CREATE SCHEMA mes;

CREATE TABLE app.games (
    game_id     text PRIMARY KEY CHECK (game_id ~ '^[a-f0-9]{12}$'),
    level_id    text NOT NULL,
    seed        integer NOT NULL,
    shift_count integer NOT NULL,
    shifts_run  integer NOT NULL DEFAULT 0 CHECK (shifts_run BETWEEN 0 AND shift_count),
    status      text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'finished')),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE mes.lines (
    game_id text NOT NULL REFERENCES app.games ON DELETE CASCADE,
    line_id text NOT NULL,
    PRIMARY KEY (game_id, line_id)
);

CREATE TABLE mes.stations (
    game_id    text NOT NULL,
    station_id text NOT NULL,
    line_id    text NOT NULL,
    kind       text NOT NULL CHECK (kind IN ('forming', 'flowpack', 'inspection')),
    position   integer NOT NULL,
    PRIMARY KEY (game_id, station_id),
    UNIQUE (game_id, line_id, position),
    FOREIGN KEY (game_id, line_id) REFERENCES mes.lines ON DELETE CASCADE
);

CREATE TABLE mes.skus (
    game_id text NOT NULL REFERENCES app.games ON DELETE CASCADE,
    sku_id  text NOT NULL,
    PRIMARY KEY (game_id, sku_id)
);

CREATE TABLE mes.shifts (
    game_id  text NOT NULL REFERENCES app.games ON DELETE CASCADE,
    shift_id text NOT NULL,
    number   integer NOT NULL,
    day      integer NOT NULL,
    shift    text NOT NULL CHECK (shift IN ('T1', 'T2', 'T3')),
    PRIMARY KEY (game_id, shift_id),
    UNIQUE (game_id, number)
);

CREATE TABLE mes.production_orders (
    game_id  text NOT NULL,
    order_id text NOT NULL,
    line_id  text NOT NULL,
    sku_id   text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    produced integer NOT NULL DEFAULT 0 CHECK (produced BETWEEN 0 AND quantity),
    status   text NOT NULL DEFAULT 'planned'
             CHECK (status IN ('planned', 'running', 'completed', 'cancelled')),
    position integer NOT NULL,
    origin   text NOT NULL CHECK (origin IN ('level', 'player')),
    PRIMARY KEY (game_id, order_id),
    UNIQUE (game_id, line_id, position),
    FOREIGN KEY (game_id, line_id) REFERENCES mes.lines ON DELETE CASCADE,
    FOREIGN KEY (game_id, sku_id) REFERENCES mes.skus ON DELETE CASCADE
);

CREATE TABLE mes.material_lots (
    game_id        text NOT NULL REFERENCES app.games ON DELETE CASCADE,
    lot_id         text NOT NULL,
    material       text NOT NULL CHECK (material IN ('DOUGH', 'FILL', 'FILM', 'BOX')),
    quantity       numeric(12, 4) NOT NULL,
    remaining      numeric(12, 4) NOT NULL CHECK (remaining BETWEEN 0 AND quantity),
    unit           text NOT NULL,
    received_order integer NOT NULL,
    status         text NOT NULL DEFAULT 'released'
                   CHECK (status IN ('released', 'in_use', 'consumed')),
    PRIMARY KEY (game_id, lot_id),
    UNIQUE (game_id, received_order)
);

CREATE TABLE mes.material_consumption (
    game_id  text NOT NULL,
    number   integer NOT NULL,
    shift_id text NOT NULL,
    line_id  text NOT NULL,
    order_id text NOT NULL,
    lot_id   text NOT NULL,
    quantity numeric(12, 4) NOT NULL,
    PRIMARY KEY (game_id, number),
    FOREIGN KEY (game_id, shift_id) REFERENCES mes.shifts ON DELETE CASCADE,
    FOREIGN KEY (game_id, line_id) REFERENCES mes.lines ON DELETE CASCADE,
    FOREIGN KEY (game_id, order_id) REFERENCES mes.production_orders ON DELETE CASCADE,
    FOREIGN KEY (game_id, lot_id) REFERENCES mes.material_lots ON DELETE CASCADE
);

CREATE TABLE mes.downtime_events (
    game_id      text NOT NULL,
    event_id     text NOT NULL,
    shift_id     text NOT NULL,
    station_id   text NOT NULL,
    class        text NOT NULL CHECK (class IN ('unplanned', 'planned')),
    symptom      text NOT NULL,
    start_minute integer NOT NULL,
    minutes      integer NOT NULL CHECK (minutes > 0),
    PRIMARY KEY (game_id, event_id),
    FOREIGN KEY (game_id, shift_id) REFERENCES mes.shifts ON DELETE CASCADE,
    FOREIGN KEY (game_id, station_id) REFERENCES mes.stations ON DELETE CASCADE
);

CREATE TABLE mes.shift_metrics (
    game_id      text NOT NULL,
    metric_id    text NOT NULL,
    shift_id     text NOT NULL,
    line_id      text NOT NULL,
    planned_time double precision NOT NULL,
    run_time     double precision NOT NULL,
    total_count  integer NOT NULL,
    good_count   integer NOT NULL,
    availability double precision,
    performance  double precision,
    quality      double precision,
    oee          double precision,
    scrap_rate   double precision,
    PRIMARY KEY (game_id, metric_id),
    UNIQUE (game_id, shift_id, line_id),
    FOREIGN KEY (game_id, shift_id) REFERENCES mes.shifts ON DELETE CASCADE,
    FOREIGN KEY (game_id, line_id) REFERENCES mes.lines ON DELETE CASCADE
);

CREATE TABLE mes.station_metrics (
    game_id      text NOT NULL,
    shift_id     text NOT NULL,
    station_id   text NOT NULL,
    status       text NOT NULL CHECK (status IN ('ok', 'alert', 'stopped', 'idle')),
    downtime_min integer NOT NULL,
    scrap_count  integer NOT NULL,
    scrap_rate   double precision NOT NULL,
    symptom      text,
    PRIMARY KEY (game_id, shift_id, station_id),
    FOREIGN KEY (game_id, shift_id) REFERENCES mes.shifts ON DELETE CASCADE,
    FOREIGN KEY (game_id, station_id) REFERENCES mes.stations ON DELETE CASCADE
);

CREATE TABLE mes.incidents (
    game_id     text NOT NULL,
    incident_id text NOT NULL,
    shift_id    text NOT NULL,
    symptom     text NOT NULL,
    status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    PRIMARY KEY (game_id, incident_id),
    UNIQUE (game_id, shift_id),
    FOREIGN KEY (game_id, shift_id) REFERENCES mes.shifts ON DELETE CASCADE
);

CREATE TABLE mes.incident_stations (
    game_id     text NOT NULL,
    incident_id text NOT NULL,
    station_id  text NOT NULL,
    PRIMARY KEY (game_id, incident_id, station_id),
    FOREIGN KEY (game_id, incident_id) REFERENCES mes.incidents ON DELETE CASCADE,
    FOREIGN KEY (game_id, station_id) REFERENCES mes.stations ON DELETE CASCADE
);
