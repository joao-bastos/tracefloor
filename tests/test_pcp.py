"""The PCP: planning orders, cancelling them, and the lots they draw from (criteria 27-36)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from sim.engine import run_shift
from sim.pcp import OrderNotCancellable, cancel_order, create_order, list_lots, list_orders
from tests.test_engine import mes_digest, play


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def new_game(client):
    return client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]


def plan(client, game_id, **body):
    order = {"sku_id": "SKU-CHOC", "line_id": "L1", "quantity": 20_000} | body
    return client.post(f"/api/games/{game_id}/orders", json=order)


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def orders_of(store, game_id):
    return {order["order_id"]: order for order in list_orders(store, game_id)}


def test_a_new_order_goes_to_the_end_of_its_line(client):  # criterion 27
    game_id = new_game(client)
    response = plan(client, game_id, line_id="L2", sku_id="SKU-MOR", quantity=1500)
    assert response.status_code == 201
    assert response.json() == {
        "order_id": "PO-0009",
        "sku_id": "SKU-MOR",
        "line_id": "L2",
        "quantity": 1500,
        "produced": 0,
        "status": "planned",
        "position": 5,
        "cancellable": True,
        "reorderable": True,
    }
    queue = client.get(f"/api/games/{game_id}/orders").json()
    assert [order["order_id"] for order in queue if order["line_id"] == "L2"][-1] == "PO-0009"
    assert [order["position"] for order in queue if order["line_id"] == "L1"] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"quantity": 0}, "invalid_quantity"),
        ({"quantity": -5}, "invalid_quantity"),
        ({"quantity": 1.5}, "invalid_quantity"),
        ({"quantity": 2.0}, "invalid_quantity"),
        ({"quantity": 2**31}, "invalid_quantity"),
        ({"sku_id": "SKU-XYZ"}, "sku_not_found"),
        ({"line_id": "L9"}, "line_not_found"),
        ({"quantity": "10"}, "invalid_request"),
        ({"quantity": True}, "invalid_request"),
    ],
)
def test_an_invalid_order_is_refused(client, store, body, code):  # criteria 27, 13
    game_id = new_game(client)
    client.post(f"/api/games/{game_id}/shifts")
    before = mes_digest(store, game_id)
    assert_error(plan(client, game_id, **body), 422, code)
    assert mes_digest(store, game_id) == before


def test_no_order_once_the_game_is_finished(client):  # criterion 27
    game_id = new_game(client)
    for _ in range(6):
        client.post(f"/api/games/{game_id}/shifts")
    assert_error(plan(client, game_id), 409, "game_finished")


def test_order_routes_of_an_unknown_game(client):  # criterion 10
    game_id = "0123456789ab"
    assert_error(client.get(f"/api/games/{game_id}/orders"), 404, "game_not_found")
    assert_error(client.get(f"/api/games/{game_id}/lots"), 404, "game_not_found")
    assert_error(plan(client, game_id), 404, "game_not_found")
    assert_error(client.post(f"/api/games/{game_id}/orders/PO-0001/cancel"), 404, "game_not_found")


def test_the_line_makes_its_queue_in_order(store):  # criterion 28
    game_id, _ = play(store, 4)
    first = create_order(store, game_id, "SKU-CHOC", "L1", 20_000)["order_id"]
    big = create_order(store, game_id, "SKU-MOR", "L1", 100_000)["order_id"]
    last = create_order(store, game_id, "SKU-BAUN", "L1", 5_000)["order_id"]

    made = run_shift(store, game_id)["lines"][0]["produced"]
    orders = orders_of(store, game_id)
    assert made > 20_000
    assert (orders[first]["status"], orders[first]["produced"]) == ("completed", 20_000)
    assert (orders[big]["status"], orders[big]["produced"]) == ("running", made - 20_000)
    assert (orders[last]["status"], orders[last]["produced"]) == ("planned", 0)

    run_shift(store, game_id)
    orders = orders_of(store, game_id)
    assert orders[big]["status"] == "running"
    assert 2 * (made - 20_000) < orders[big]["produced"] < 100_000
    assert orders[last]["produced"] == 0


def test_a_new_order_does_not_change_the_past(store):  # criterion 29
    game_id, states = play(store, 2)
    tables = ("shifts", "shift_metrics", "station_metrics", "downtime_events")
    before = _rows(store, game_id, tables)
    order = create_order(store, game_id, "SKU-CHOC", "L2", 1_000)
    assert (order["status"], order["produced"]) == ("planned", 0)
    assert _rows(store, game_id, tables) == before
    assert store.state(game_id) == states[-1]


def test_same_orders_at_the_same_moments_same_game(store):  # criterion 30
    games = []
    for _ in range(2):
        game_id, _ = play(store, 3, seed=5)
        create_order(store, game_id, "SKU-MOR", "L2", 30_000)
        run_shift(store, game_id)
        create_order(store, game_id, "SKU-CHOC", "L1", 70_000)
        run_shift(store, game_id)
        run_shift(store, game_id)
        games.append(game_id)
    assert mes_digest(store, games[0]) == mes_digest(store, games[1])


def test_simultaneous_orders_get_their_own_id_and_place(client):  # criterion 31
    game_id = new_game(client)
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: plan(client, game_id), range(8)))
    assert [response.status_code for response in responses] == [201] * 8
    orders = [response.json() for response in responses]
    assert sorted(order["order_id"] for order in orders) == [f"PO-{n:04d}" for n in range(9, 17)]
    assert sorted(order["position"] for order in orders) == list(range(5, 13))


def test_the_lots_follow_fifo(client):  # criterion 33
    game_id = new_game(client)
    lots = client.get(f"/api/games/{game_id}/lots").json()
    assert {lot["status"] for lot in lots} == {"released"}
    assert lots[0] == {
        "lot_id": "LOT-DOUGH-0011",
        "material": "DOUGH",
        "status": "released",
        "quantity": 6000,
        "remaining": 6000,
        "unit": "kg",
        "segregable": True,
        "allocatable": True,
        "allocated_lines": [],
    }

    for _ in range(4):
        client.post(f"/api/games/{game_id}/shifts")
    lots = {lot["lot_id"]: lot for lot in client.get(f"/api/games/{game_id}/lots").json()}
    for number in (39, 40, 41, 42):
        assert (
            lots[f"LOT-FILM-00{number}"]["status"],
            lots[f"LOT-FILM-00{number}"]["remaining"],
        ) == (
            "consumed",
            0,
        )
    assert (lots["LOT-FILM-0043"]["status"], lots["LOT-FILM-0043"]["remaining"]) == ("released", 2)
    # FIFO: of each material, only the newest lot touched may be part used, and all before it are
    # used up.
    for material in ("DOUGH", "FILL", "BOX"):
        statuses = [lot["status"] for lot in lots.values() if lot["material"] == material]
        touched = [status for status in statuses if status != "released"]
        assert touched == ["consumed"] * (len(touched) - 1) + ["in_use"]
        assert statuses == touched + ["released"] * (len(statuses) - len(touched))


def test_cancel_a_planned_order(client):  # criterion 36
    game_id = new_game(client)
    order_id = plan(client, game_id, line_id="L2").json()["order_id"]
    response = client.post(f"/api/games/{game_id}/orders/{order_id}/cancel")
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["cancellable"]) == ("cancelled", False)
    queue = client.get(f"/api/games/{game_id}/orders").json()
    assert order_id not in [order["order_id"] for order in queue]
    assert_error(
        client.post(f"/api/games/{game_id}/orders/{order_id}/cancel"), 409, "order_not_cancellable"
    )
    # A cancelled order keeps its place: the next order goes after it.
    assert plan(client, game_id, line_id="L2").json()["position"] == 6


def test_what_cannot_be_cancelled(client, store):  # criteria 32, 36
    game_id = new_game(client)
    completed = plan(client, game_id, line_id="L1", quantity=1).json()["order_id"]
    running = plan(client, game_id, line_id="L2", quantity=200_000).json()["order_id"]
    for _ in range(4):
        client.post(f"/api/games/{game_id}/shifts")
    queue = {
        order["order_id"]: order for order in client.get(f"/api/games/{game_id}/orders").json()
    }
    assert queue[completed]["status"] == "completed"
    assert queue[running]["status"] == "running"
    level_orders = [f"PO-{n:04d}" for n in range(1, 9)]
    for order_id in [*level_orders, completed, running]:
        assert queue[order_id]["cancellable"] is False
        before = mes_digest(store, game_id)
        response = client.post(f"/api/games/{game_id}/orders/{order_id}/cancel")
        assert_error(response, 409, "order_not_cancellable")
        assert mes_digest(store, game_id) == before
    assert_error(client.post(f"/api/games/{game_id}/orders/PO-0099/cancel"), 404, "order_not_found")
    with pytest.raises(OrderNotCancellable):
        cancel_order(store, game_id, "PO-0001")


@pytest.mark.parametrize("attempt", range(6))
def test_cancel_and_shift_at_the_same_time(client, store, attempt):  # criterion 36
    game_id = new_game(client)
    for _ in range(4):
        client.post(f"/api/games/{game_id}/shifts")
    order_id = plan(client, game_id, line_id="L1").json()["order_id"]

    def cancel():
        return client.post(f"/api/games/{game_id}/orders/{order_id}/cancel")

    def shift():
        return client.post(f"/api/games/{game_id}/shifts")

    with ThreadPoolExecutor(2) as pool:
        calls = [shift, cancel] if attempt % 2 else [cancel, shift]
        futures = {call.__name__: pool.submit(call) for call in calls}
        responses = {name: future.result() for name, future in futures.items()}

    assert responses["shift"].status_code == 200
    order = client.get(f"/api/games/{game_id}/orders").json()
    order = next((o for o in order if o["order_id"] == order_id), None)
    if responses["cancel"].status_code == 200:
        assert order is None
        assert responses["shift"].json()["lines"][0]["produced"] == 0
    else:
        assert_error(responses["cancel"], 409, "order_not_cancellable")
        assert order["produced"] == 20_000


def test_lists_of_the_pcp(store):  # criteria 33, 34
    game_id, _ = play(store, 0)
    orders = list_orders(store, game_id)
    assert [(order["line_id"], order["position"]) for order in orders] == [
        (line, position) for line in ("L1", "L2") for position in (1, 2, 3, 4)
    ]
    assert len(list_lots(store, game_id)) == 30


def _rows(store, game_id, tables):
    with store.connect() as conn:
        return [
            sorted(
                map(repr, conn.execute(f"SELECT * FROM mes.{table} WHERE game_id = %s", (game_id,)))
            )
            for table in tables
        ]
