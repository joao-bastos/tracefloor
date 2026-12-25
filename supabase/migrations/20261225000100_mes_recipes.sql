-- S2: Products & Recipes (mes.skus metadata + mes.sku_bom) and line setup tracking (AD-027).

ALTER TABLE mes.skus
    ADD COLUMN name text NOT NULL DEFAULT '',
    ADD COLUMN origin text NOT NULL DEFAULT 'builtin' CHECK (origin IN ('builtin', 'player')),
    ADD COLUMN ideal_rate_ppm integer NOT NULL DEFAULT 100
        CHECK (ideal_rate_ppm BETWEEN 10 AND 500),
    ADD COLUMN setup_minutes integer NOT NULL DEFAULT 10
        CHECK (setup_minutes BETWEEN 0 AND 120);

UPDATE mes.skus
   SET name = CASE sku_id
       WHEN 'SKU-CHOC' THEN 'Chocolate Sandwich'
       WHEN 'SKU-MOR' THEN 'Strawberry Sandwich'
       WHEN 'SKU-BAUN' THEN 'Vanilla Sandwich'
       ELSE sku_id
   END
 WHERE name = '';

ALTER TABLE mes.lines
    ADD COLUMN last_sku_id text,
    ADD COLUMN setup_remaining_min integer NOT NULL DEFAULT 0
        CHECK (setup_remaining_min >= 0),
    ADD COLUMN setup_target_sku_id text;

CREATE TABLE mes.sku_bom (
    game_id  text NOT NULL,
    sku_id   text NOT NULL,
    material text NOT NULL CHECK (material IN ('DOUGH', 'FILL', 'FILM', 'BOX')),
    quantity numeric(12, 6) NOT NULL CHECK (quantity > 0),
    unit     text NOT NULL,
    basis    text NOT NULL,
    PRIMARY KEY (game_id, sku_id, material),
    FOREIGN KEY (game_id, sku_id) REFERENCES mes.skus (game_id, sku_id) ON DELETE CASCADE,
    CHECK (
        (material IN ('DOUGH', 'FILL') AND unit = 'kg' AND basis = 'per_pack')
        OR (material = 'BOX' AND unit = 'unit' AND basis = 'per_pack')
        OR (
            material = 'FILM'
            AND unit = 'roll'
            AND basis = 'per_shift_roll'
            AND quantity = trunc(quantity)
            AND quantity >= 1
        )
    )
);

-- Backfill BOM for any games created before this migration.
INSERT INTO mes.sku_bom (game_id, sku_id, material, quantity, unit, basis)
SELECT s.game_id, s.sku_id, b.material, b.quantity, b.unit, b.basis
  FROM mes.skus s
  JOIN (
      VALUES
          ('SKU-CHOC', 'DOUGH', 0.060000::numeric, 'kg',   'per_pack'),
          ('SKU-CHOC', 'FILL',  0.030000::numeric, 'kg',   'per_pack'),
          ('SKU-CHOC', 'BOX',   0.041667::numeric, 'unit', 'per_pack'),
          ('SKU-CHOC', 'FILM',  1.000000::numeric, 'roll', 'per_shift_roll'),
          ('SKU-MOR',  'DOUGH', 0.060000::numeric, 'kg',   'per_pack'),
          ('SKU-MOR',  'FILL',  0.032000::numeric, 'kg',   'per_pack'),
          ('SKU-MOR',  'BOX',   0.041667::numeric, 'unit', 'per_pack'),
          ('SKU-MOR',  'FILM',  1.000000::numeric, 'roll', 'per_shift_roll'),
          ('SKU-BAUN', 'DOUGH', 0.058000::numeric, 'kg',   'per_pack'),
          ('SKU-BAUN', 'FILL',  0.028000::numeric, 'kg',   'per_pack'),
          ('SKU-BAUN', 'BOX',   0.041667::numeric, 'unit', 'per_pack'),
          ('SKU-BAUN', 'FILM',  1.000000::numeric, 'roll', 'per_shift_roll')
  ) AS b(sku_id, material, quantity, unit, basis)
    ON b.sku_id = s.sku_id
ON CONFLICT (game_id, sku_id, material) DO NOTHING;

GRANT SELECT ON mes.sku_bom TO mes_reader;
