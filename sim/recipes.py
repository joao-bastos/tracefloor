"""Products & Recipes (SKUs and BOM) in Postgres (AD-027)."""

import math
import re
from decimal import Decimal
from typing import Any

from sim.store import Connection, GameFinished, GameStore, Row, insert

SKU_ID_RE = re.compile(r"^SKU-[A-Z0-9]{2,12}$")

MATERIAL_RULES: dict[str, tuple[str, str]] = {
    "DOUGH": ("kg", "per_pack"),
    "FILL": ("kg", "per_pack"),
    "BOX": ("unit", "per_pack"),
    "FILM": ("roll", "per_shift_roll"),
}
MATERIAL_ORDER = ("DOUGH", "FILL", "FILM", "BOX")

BUILTIN_SKUS: tuple[dict[str, Any], ...] = (
    {
        "sku_id": "SKU-CHOC",
        "name": "Chocolate Sandwich",
        "origin": "builtin",
        "ideal_rate_ppm": 100,
        "setup_minutes": 10,
        "bom": (
            ("DOUGH", Decimal("0.060000"), "kg", "per_pack"),
            ("FILL", Decimal("0.030000"), "kg", "per_pack"),
            ("BOX", Decimal("0.041667"), "unit", "per_pack"),
            ("FILM", Decimal("1.000000"), "roll", "per_shift_roll"),
        ),
    },
    {
        "sku_id": "SKU-MOR",
        "name": "Strawberry Sandwich",
        "origin": "builtin",
        "ideal_rate_ppm": 100,
        "setup_minutes": 10,
        "bom": (
            ("DOUGH", Decimal("0.060000"), "kg", "per_pack"),
            ("FILL", Decimal("0.032000"), "kg", "per_pack"),
            ("BOX", Decimal("0.041667"), "unit", "per_pack"),
            ("FILM", Decimal("1.000000"), "roll", "per_shift_roll"),
        ),
    },
    {
        "sku_id": "SKU-BAUN",
        "name": "Vanilla Sandwich",
        "origin": "builtin",
        "ideal_rate_ppm": 100,
        "setup_minutes": 10,
        "bom": (
            ("DOUGH", Decimal("0.058000"), "kg", "per_pack"),
            ("FILL", Decimal("0.028000"), "kg", "per_pack"),
            ("BOX", Decimal("0.041667"), "unit", "per_pack"),
            ("FILM", Decimal("1.000000"), "roll", "per_shift_roll"),
        ),
    },
)


class InvalidSku(Exception):
    pass


class InvalidBom(Exception):
    pass


class SkuAlreadyExists(Exception):
    pass


class RecipeNotFound(Exception):
    pass


def seed_builtin_skus(conn: Connection, game_id: str) -> None:
    sku_rows = []
    bom_rows = []
    for spec in BUILTIN_SKUS:
        sku_rows.append(
            {
                "game_id": game_id,
                "sku_id": spec["sku_id"],
                "name": spec["name"],
                "origin": spec["origin"],
                "ideal_rate_ppm": spec["ideal_rate_ppm"],
                "setup_minutes": spec["setup_minutes"],
            }
        )
        for material, qty, unit, basis in spec["bom"]:
            bom_rows.append(
                {
                    "game_id": game_id,
                    "sku_id": spec["sku_id"],
                    "material": material,
                    "quantity": qty,
                    "unit": unit,
                    "basis": basis,
                }
            )
    insert(conn, "mes.skus", sku_rows)
    insert(conn, "mes.sku_bom", bom_rows)


def list_skus(store: GameStore, game_id: str) -> list[Row]:
    with store.read(game_id) as conn:
        return _read_skus(conn, game_id)


def create_sku(
    store: GameStore,
    game_id: str,
    sku_id: str,
    name: str,
    ideal_rate_ppm: int,
    setup_minutes: int,
    bom: list[dict[str, Any]],
) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        clean_id = _validate_sku_id(sku_id)
        clean_name = _validate_name(name)
        _validate_rate_and_setup(ideal_rate_ppm, setup_minutes)
        clean_bom = _validate_bom(bom)

        exists = conn.execute(
            "SELECT 1 FROM mes.skus WHERE game_id = %s AND sku_id = %s", (game_id, clean_id)
        ).fetchone()
        if exists:
            raise SkuAlreadyExists(clean_id)

        insert(
            conn,
            "mes.skus",
            [
                {
                    "game_id": game_id,
                    "sku_id": clean_id,
                    "name": clean_name,
                    "origin": "player",
                    "ideal_rate_ppm": ideal_rate_ppm,
                    "setup_minutes": setup_minutes,
                }
            ],
        )
        insert(
            conn,
            "mes.sku_bom",
            [{"game_id": game_id, "sku_id": clean_id} | item for item in clean_bom],
        )
        return _read_one_sku(conn, game_id, clean_id)


def update_sku(
    store: GameStore,
    game_id: str,
    sku_id: str,
    *,
    name: str | None = None,
    ideal_rate_ppm: int | None = None,
    setup_minutes: int | None = None,
    bom: list[dict[str, Any]] | None = None,
) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        existing = conn.execute(
            "SELECT * FROM mes.skus WHERE game_id = %s AND sku_id = %s", (game_id, sku_id)
        ).fetchone()
        if existing is None:
            raise RecipeNotFound(sku_id)

        next_name = _validate_name(name) if name is not None else existing["name"]
        next_rate = ideal_rate_ppm if ideal_rate_ppm is not None else existing["ideal_rate_ppm"]
        next_setup = setup_minutes if setup_minutes is not None else existing["setup_minutes"]
        _validate_rate_and_setup(next_rate, next_setup)
        clean_bom = _validate_bom(bom) if bom is not None else None

        conn.execute(
            """UPDATE mes.skus
                  SET name = %s, ideal_rate_ppm = %s, setup_minutes = %s
                WHERE game_id = %s AND sku_id = %s""",
            (next_name, next_rate, next_setup, game_id, sku_id),
        )
        if clean_bom is not None:
            for item in clean_bom:
                conn.execute(
                    """UPDATE mes.sku_bom SET quantity = %s, unit = %s, basis = %s
                       WHERE game_id = %s AND sku_id = %s AND material = %s""",
                    (
                        item["quantity"],
                        item["unit"],
                        item["basis"],
                        game_id,
                        sku_id,
                        item["material"],
                    ),
                )
        return _read_one_sku(conn, game_id, sku_id)


def load_recipes(conn: Connection, game_id: str) -> dict[str, Row]:
    """Load SKU recipes indexed by sku_id for the tick engine."""
    return {sku["sku_id"]: sku for sku in _read_skus(conn, game_id)}


def _read_skus(conn: Connection, game_id: str) -> list[Row]:
    skus = conn.execute(
        """SELECT sku_id, name, origin, ideal_rate_ppm, setup_minutes
           FROM mes.skus WHERE game_id = %s ORDER BY sku_id""",
        (game_id,),
    ).fetchall()
    boms = conn.execute(
        """SELECT sku_id, material, quantity, unit, basis
           FROM mes.sku_bom WHERE game_id = %s ORDER BY sku_id, material""",
        (game_id,),
    ).fetchall()
    by_sku: dict[str, list[Row]] = {s["sku_id"]: [] for s in skus}
    order_index = {m: idx for idx, m in enumerate(MATERIAL_ORDER)}
    for row in boms:
        by_sku[row["sku_id"]].append(
            {
                "material": row["material"],
                "quantity": float(row["quantity"]),
                "unit": row["unit"],
                "basis": row["basis"],
            }
        )
    result = []
    for sku in skus:
        items = sorted(by_sku[sku["sku_id"]], key=lambda item: order_index[item["material"]])
        result.append(dict(sku) | {"bom": items})
    return result


def _read_one_sku(conn: Connection, game_id: str, sku_id: str) -> Row:
    for sku in _read_skus(conn, game_id):
        if sku["sku_id"] == sku_id:
            return sku
    raise RecipeNotFound(sku_id)


def _validate_sku_id(sku_id: object) -> str:
    if not isinstance(sku_id, str) or not SKU_ID_RE.fullmatch(sku_id):
        raise InvalidSku(sku_id)
    return sku_id


def _validate_name(name: object) -> str:
    if not isinstance(name, str):
        raise InvalidSku(name)
    trimmed = name.strip()
    if not (1 <= len(trimmed) <= 60):
        raise InvalidSku(name)
    return trimmed


def _validate_rate_and_setup(ideal_rate_ppm: object, setup_minutes: object) -> None:
    if type(ideal_rate_ppm) is not int or not (10 <= ideal_rate_ppm <= 500):
        raise InvalidSku(ideal_rate_ppm)
    if type(setup_minutes) is not int or not (0 <= setup_minutes <= 120):
        raise InvalidSku(setup_minutes)


def _validate_bom(bom: object) -> list[dict[str, Any]]:
    if not isinstance(bom, list) or len(bom) != len(MATERIAL_RULES):
        raise InvalidBom("bom must contain all 4 materials")
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for item in bom:
        if not isinstance(item, dict):
            raise InvalidBom("invalid item")
        material = item.get("material")
        if material not in MATERIAL_RULES or material in seen:
            raise InvalidBom(material)
        seen.add(material)
        expected_unit, expected_basis = MATERIAL_RULES[material]
        if item.get("unit") != expected_unit or item.get("basis") != expected_basis:
            raise InvalidBom(material)
        qty = item.get("quantity")
        if isinstance(qty, bool) or not isinstance(qty, (int, float)):
            raise InvalidBom(qty)
        if not math.isfinite(qty) or qty <= 0 or qty >= 1_000_000:
            raise InvalidBom(qty)
        if material == "FILM":
            if float(qty) != int(qty) or int(qty) < 1:
                raise InvalidBom(qty)
            dec_qty = Decimal(int(qty))
        else:
            dec_qty = Decimal(str(round(float(qty), 6)))
            if dec_qty <= 0 or dec_qty >= Decimal("1000000"):
                raise InvalidBom(qty)
        cleaned.append(
            {
                "material": material,
                "quantity": dec_qty,
                "unit": expected_unit,
                "basis": expected_basis,
            }
        )
    if seen != set(MATERIAL_RULES):
        raise InvalidBom("missing materials")
    return cleaned
