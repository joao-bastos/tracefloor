"""Levels: the starting plan of a game and the problem planted in it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LotSpec:
    lot_id: str
    material: str
    quantity: float
    unit: str


@dataclass(frozen=True)
class OrderSpec:
    line_id: str
    sku_id: str
    quantity: int


@dataclass(frozen=True)
class Level:
    level_id: str
    shifts: int
    difficulty: int
    default_seed: int
    orders: tuple[OrderSpec, ...]
    lots: tuple[LotSpec, ...]
    # The planted cause. It stays in code and never reaches the game database.
    defective_film_lot: str


def _lots(material: str, first: int, count: int, quantity: float, unit: str) -> list[LotSpec]:
    return [
        LotSpec(f"LOT-{material}-{number:04d}", material, quantity, unit)
        for number in range(first, first + count)
    ]


# 160 000 packs per line always outlast shift 3 and always finish inside shift 4, whatever the
# seed draws (tests/test_engine.py checks it), so shifts 5 and 6 depend on the player's plan.
FILM_LOT_DEFECT = Level(
    level_id="film_lot_defect",
    shifts=6,
    difficulty=1,
    default_seed=42,
    orders=tuple(
        OrderSpec(line_id, sku_id, 40_000)
        for line_id, skus in (
            ("L1", ("SKU-CHOC", "SKU-MOR", "SKU-CHOC", "SKU-BAUN")),
            ("L2", ("SKU-BAUN", "SKU-CHOC", "SKU-MOR", "SKU-CHOC")),
        )
        for sku_id in skus
    ),
    lots=(
        *_lots("DOUGH", 11, 8, 6_000, "kg"),
        *_lots("FILL", 21, 8, 3_000, "kg"),
        # A film lot is two rolls: one per line and shift. Shift 4 reaches LOT-FILM-0042.
        *_lots("FILM", 39, 6, 2, "roll"),
        *_lots("BOX", 51, 8, 4_000, "unit"),
    ),
    defective_film_lot="LOT-FILM-0042",
)

LEVELS = {level.level_id: level for level in (FILM_LOT_DEFECT,)}

# The five planted scenarios of docs/idea.md, in game order. Those not in LEVELS are locked.
LEVEL_ORDER = (
    "film_lot_defect",
    "changeover_micro_stops",
    "dough_moisture",
    "external_power_outage",
    "inconclusive_data",
)
