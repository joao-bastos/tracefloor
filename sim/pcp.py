"""PCP: plan production orders, cancel them, and list the queue and the material lots.

Every change locks the game first, like a shift does, so orders and shifts go one at a time.
"""

from sim.store import Connection, GameFinished, GameStore, Row, insert

# The quantity column is a Postgres integer.
MAX_QUANTITY = 2**31 - 1

# The queue a player sees. Cancelled orders leave it; finished ones stay, to show what was made.
QUEUE_STATUSES = ("planned", "running", "completed")


class SkuNotFound(Exception):
    pass


class LineNotFound(Exception):
    pass


class InvalidQuantity(Exception):
    pass


class OrderNotFound(Exception):
    pass


class OrderNotCancellable(Exception):
    pass


def valid_quantity(quantity: object) -> bool:
    """A whole number of packs above zero. 1.5, 0, -3 and True are not; 2.0 is not either."""
    return type(quantity) is int and 0 < quantity <= MAX_QUANTITY


def create_order(
    store: GameStore, game_id: str, sku_id: str, line_id: str, quantity: object
) -> Row:
    """Put a new order at the end of its line's queue. Only shifts still to run will make it."""
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        if not _exists(conn, "mes.skus", "sku_id", game_id, sku_id):
            raise SkuNotFound(sku_id)
        if not _exists(conn, "mes.lines", "line_id", game_id, line_id):
            raise LineNotFound(line_id)
        if not valid_quantity(quantity):
            raise InvalidQuantity(quantity)

        number = conn.execute(
            "SELECT COUNT(*) + 1 AS next FROM mes.production_orders WHERE game_id = %s",
            (game_id,),
        ).fetchone()["next"]
        # Cancelled orders keep their place, so the next position is past every order ever made.
        position = conn.execute(
            """SELECT COALESCE(MAX(position), 0) + 1 AS next FROM mes.production_orders
               WHERE game_id = %s AND line_id = %s""",
            (game_id, line_id),
        ).fetchone()["next"]
        order_id = f"PO-{number:04d}"
        insert(
            conn,
            "mes.production_orders",
            [
                {
                    "game_id": game_id,
                    "order_id": order_id,
                    "line_id": line_id,
                    "sku_id": sku_id,
                    "quantity": quantity,
                    "position": position,
                    "origin": "player",
                }
            ],
        )
        return _order(conn, game_id, order_id)


def cancel_order(store: GameStore, game_id: str, order_id: str) -> Row:
    """Cancel an order the player planned and no shift has started yet."""
    with store.write(game_id) as (conn, _):
        order = _find_order(conn, game_id, order_id)
        if not order["cancellable"]:
            raise OrderNotCancellable(order_id)
        conn.execute(
            """UPDATE mes.production_orders SET status = 'cancelled'
               WHERE game_id = %s AND order_id = %s""",
            (game_id, order_id),
        )
        return _order(conn, game_id, order_id)


def list_orders(store: GameStore, game_id: str) -> list[Row]:
    """The queue of each line, L1 first, in the order the line will make them."""
    with store.read(game_id) as conn:
        return conn.execute(
            f"""SELECT {_ORDER_COLUMNS} FROM mes.production_orders
                WHERE game_id = %s AND status = ANY(%s) ORDER BY line_id, position""",
            (game_id, list(QUEUE_STATUSES)),
        ).fetchall()


def list_lots(store: GameStore, game_id: str) -> list[Row]:
    """Every material lot, in the order it arrived, which is the order FIFO uses it."""
    with store.read(game_id) as conn:
        return conn.execute(
            """SELECT lot_id, material, status, quantity, remaining, unit FROM mes.material_lots
               WHERE game_id = %s ORDER BY received_order""",
            (game_id,),
        ).fetchall()


# Only an order the player planned, before any shift makes it. The level's orders set up the
# planted problem, so they stay.
_ORDER_COLUMNS = """order_id, sku_id, line_id, quantity, produced, status, position,
    (origin = 'player' AND status = 'planned') AS cancellable"""


def _order(conn: Connection, game_id: str, order_id: str) -> Row:
    return conn.execute(
        f"SELECT {_ORDER_COLUMNS} FROM mes.production_orders WHERE game_id = %s AND order_id = %s",
        (game_id, order_id),
    ).fetchone()


def _find_order(conn: Connection, game_id: str, order_id: str) -> Row:
    order = _order(conn, game_id, order_id)
    if order is None:
        raise OrderNotFound(order_id)
    return order


def _exists(conn: Connection, table: str, column: str, game_id: str, value: str) -> bool:
    query = f"SELECT 1 FROM {table} WHERE game_id = %s AND {column} = %s"
    return conn.execute(query, (game_id, value)).fetchone() is not None
