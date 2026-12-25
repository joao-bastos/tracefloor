-- S3: Daily MES line operations — lot segregation & allocation (AD-028), station maintenance
-- and operator downtime classification separate from raw telemetry (AD-029).

ALTER TABLE mes.material_lots
    DROP CONSTRAINT IF EXISTS material_lots_status_check;

ALTER TABLE mes.material_lots
    ADD CONSTRAINT material_lots_status_check
    CHECK (status IN ('released', 'in_use', 'consumed', 'segregated'));

CREATE TABLE mes.line_lot_allocations (
    game_id  text NOT NULL,
    line_id  text NOT NULL,
    material text NOT NULL CHECK (material IN ('DOUGH', 'FILL', 'FILM', 'BOX')),
    lot_id   text NOT NULL,
    PRIMARY KEY (game_id, line_id, material),
    FOREIGN KEY (game_id, line_id) REFERENCES mes.lines (game_id, line_id) ON DELETE CASCADE,
    FOREIGN KEY (game_id, lot_id) REFERENCES mes.material_lots (game_id, lot_id) ON DELETE CASCADE
);

GRANT SELECT ON mes.line_lot_allocations TO mes_reader;

ALTER TABLE mes.stations
    ADD COLUMN maintenance_remaining_min integer NOT NULL DEFAULT 0
        CHECK (maintenance_remaining_min >= 0),
    ADD COLUMN tuned_until_shift integer NOT NULL DEFAULT 0
        CHECK (tuned_until_shift >= 0);

ALTER TABLE mes.downtime_events
    ADD COLUMN operator_reason text
        CHECK (
            operator_reason IS NULL
            OR operator_reason IN (
                'mechanical_failure',
                'material_defect',
                'changeover_setup',
                'electrical_fault',
                'sensor_drift',
                'operator_pause',
                'material_shortage',
                'planned_maintenance',
                'other'
            )
        ),
    ADD COLUMN operator_note text
        CHECK (operator_note IS NULL OR length(operator_note) <= 200),
    ADD COLUMN classified_at_shift text;
