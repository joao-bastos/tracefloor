import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from ai.llm import LLMError, LLMRateLimited, LLMTimeout, ToolResults
from ai.tools import TOOLS, mes_reader, run_tool
from ai.triage import TriageFailed, triage
from api.main import create_app
from sim.engine import run_shift
from tests.fake_llm import CAUSE, FakeLLM, dossier, investigation, submit, turn, use

INCIDENT = "INC-0001"


@pytest.fixture
def game_id(store):
    return play(store, shifts=4)


def play(store, shifts):
    """The planted film reaches the lines in shift 4, which opens INC-0001."""
    game_id = store.create("film_lot_defect")
    for _ in range(shifts):
        run_shift(store, game_id)
    return game_id


def post(database_url, tmp_path, game_id, llm, incident_id=INCIDENT):
    client = TestClient(create_app(database_url, tmp_path, llm), raise_server_exceptions=False)
    return client.post(f"/api/games/{game_id}/incidents/{incident_id}/triage")


def runs(store, game_id):
    with store.connect() as conn:
        return conn.execute(
            "SELECT * FROM ai.triage_runs WHERE game_id = %s ORDER BY run_id", (game_id,)
        ).fetchall()


def test_a_triage_delivers_a_dossier(database_url, tmp_path, store, game_id):  # criteria 1, 2
    response = post(database_url, tmp_path, game_id, FakeLLM(*investigation()))

    assert response.status_code == 201
    body = response.json()
    assert body["run_id"] == "TR-0001"
    assert body["incident_id"] == INCIDENT
    assert {key: body[key] for key in dossier()} == dossier()
    meta = body["meta"]
    assert (meta["model"], meta["input_tokens"], meta["output_tokens"]) == ("fake", 500, 100)
    calls = [(call["name"], call["arguments"]) for call in meta["tool_calls"]]
    assert calls[0] == ("get_incident", {"incident_id": INCIDENT})
    assert [name for name, _ in calls].count("get_line_downtime") == 2
    assert len(calls) == 5
    assert all(call["row_count"] > 0 for call in meta["tool_calls"])

    [saved] = runs(store, game_id)
    assert (saved["status"], saved["error_code"]) == ("completed", None)
    assert saved["dossier"] == dossier()
    assert saved["tool_calls"] == meta["tool_calls"]


def test_the_model_reads_what_the_tools_found(store, game_id):  # criterion 1
    llm = FakeLLM(*investigation())
    triage(store, llm, game_id, INCIDENT)

    _, last, _, _ = llm.calls[-1]
    results = [r for message in last if isinstance(message, ToolResults) for r in message.results]
    assert [r.call_id for r in results][:2] == ["call-get_incident", "call-get_line_downtime"]
    found = {result.name: result.content["rows"] for result in results}
    assert found["get_incident"][0]["station_ids"] == ["L1-FLOW", "L2-FLOW"]
    assert "jam_seal" in {row["symptom"] for row in found["get_line_downtime"]}
    film = {r["lot_id"] for r in found["get_material_consumption"] if r["material"] == "FILM"}
    assert film == {"LOT-FILM-0042"}
    assert {row["line_id"] for row in found["trace_material_lot"]} == {"L1", "L2"}


def test_two_triages_at_the_same_time(store, game_id):  # criterion 2
    both_ran = threading.Barrier(2)

    def together(_):
        both_ran.wait(timeout=10)
        return submit()

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(triage, store, FakeLLM(together), game_id, INCIDENT) for _ in "12"]
        assert sorted(job.result()["run_id"] for job in jobs) == ["TR-0001", "TR-0002"]


def test_unknown_game_or_incident(database_url, tmp_path, store, game_id):  # criterion 3
    llm = FakeLLM()
    calm_game = play(store, shifts=1)
    for game, incident, code in (
        ("0" * 12, INCIDENT, "game_not_found"),
        (game_id, "INC-0099", "incident_not_found"),
        # It exists, but in the other game.
        (calm_game, INCIDENT, "incident_not_found"),
    ):
        response = post(database_url, tmp_path, game, llm, incident)
        assert (response.status_code, response.json()["error"]["code"]) == (404, code)
    assert llm.calls == []


def test_no_model_configured(database_url, tmp_path, store, game_id):  # criterion 4
    response = post(database_url, tmp_path, game_id, None)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "llm_not_configured")
    assert runs(store, game_id) == []


@pytest.mark.parametrize("table", ["app.games", "ai.triage_runs"])
def test_the_tools_role_cannot_read_the_answer(store, table):  # criterion 5
    with pytest.raises(psycopg.errors.InsufficientPrivilege), mes_reader(store) as conn:
        conn.execute(f"SELECT * FROM {table}")


def test_the_tools_role_cannot_write(store, game_id):  # criterion 5
    delete = "DELETE FROM mes.incident_stations"
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction), mes_reader(store) as conn:
        conn.execute(delete)
    # Without the read-only transaction, the role alone still refuses.
    with pytest.raises(psycopg.errors.InsufficientPrivilege), store.connect() as conn:
        conn.execute("SET LOCAL ROLE mes_reader")
        conn.execute(delete)


def test_the_role_ends_with_the_transaction(store, game_id):  # criterion 5
    with mes_reader(store) as conn:
        assert conn.execute("SELECT 1 FROM mes.lines LIMIT 1").fetchone()
        conn.commit()
        assert conn.execute("SELECT current_user AS name").fetchone()["name"] != "mes_reader"


def test_the_model_never_sees_the_answer(store, game_id):  # criterion 6
    every_tool = [
        turn(
            use("get_incident", incident_id=INCIDENT), use("get_shift_metrics", shift_id="D002-T1")
        ),
        turn(
            use("get_production_orders", line_id="L1"), use("get_production_orders", line_id="L2")
        ),
    ]
    llm = FakeLLM(*every_tool, *investigation())
    triage(store, llm, game_id, INCIDENT)
    seen = repr(llm.calls)
    assert "LOT-FILM-0042" in seen
    for secret in ("film_lot_defect", "level_id", "defect", "seed", game_id, "game_id"):
        assert secret not in seen
    # Nor does the job description hint at it.
    system = llm.calls[0][0].lower()
    assert "film" not in system and "lot" not in system


def test_tools_stay_inside_the_game(store, game_id):  # criterion 7
    calm_game = play(store, shifts=1)
    calls = [
        use("get_incident", incident_id=INCIDENT),
        use("get_shift_metrics", shift_id="D002-T1"),
        use("get_line_downtime", line_id="L1", shift_id="D002-T1"),
        use("get_material_consumption", shift_id="D002-T1"),
        use("trace_material_lot", lot_id="LOT-FILM-0042"),
    ]
    for call in calls:
        assert run_tool(store, game_id, call)["rows"], call.name
        assert run_tool(store, calm_game, call)["rows"] == [], call.name
    orders = use("get_production_orders", line_id="L1")
    assert len(run_tool(store, game_id, orders)["rows"]) == 4
    assert {call.name for call in [*calls, orders]} == set(TOOLS)


def test_a_wrong_call_goes_back_to_the_model(store, game_id):  # criterion 8
    llm = FakeLLM(
        turn(
            use("drop_tables"),
            use("get_incident", incident="INC-0001"),
            use("get_incident", incident_id="x' OR 1=1 \x00\ud800"),
            use("get_incident", incident_id="INC-0099"),
        ),
        submit(),
    )
    result = triage(store, llm, game_id, INCIDENT)
    unknown, missing, hostile, absent = llm.calls[1][1][-1].results
    assert "drop_tables" in unknown.content["error"]
    assert "incident_id" in missing.content["error"]
    assert "Invalid arguments" in hostile.content["error"]
    assert absent.content["rows"] == [] and "note" in absent.content
    assert [call["row_count"] for call in result["meta"]["tool_calls"]] == [0, 0, 0, 0]


@pytest.mark.parametrize(
    "changes",
    [
        {"causes": [CAUSE | {"evidence_ids": ["LOT-FILM-0042", "LOT-FILM-0099"]}]},
        {"causes": [CAUSE | {"cause_id": "LOT-FILM-0099"}]},
        {"causes": [CAUSE | {"summary": "It was LOT-FILM-0099, not LOT-FILM-0042."}]},
        {
            "recommended_actions": [
                {"action": "field_check", "target_id": None, "rationale": "See LOT-FILM-0099"}
            ]
        },
        {"missing_evidence": ["Samples of LOT-FILM-0099"]},
        {"missing_evidence": ["Samples of lot-film-0099"]},
    ],
)
def test_an_invented_id_is_blocked(database_url, tmp_path, store, game_id, changes):  # criterion 9
    response = post(database_url, tmp_path, game_id, FakeLLM(submit(**changes)))
    error = response.json()["error"]
    assert (response.status_code, error["code"]) == (502, "invented_id")
    assert error["details"]["invented_ids"] == ["LOT-FILM-0099"]
    assert error["details"]["run_id"] == "TR-0001"
    [saved] = runs(store, game_id)
    assert (saved["status"], saved["error_code"], saved["dossier"]) == (
        "failed",
        "invented_id",
        None,
    )
    assert saved["input_tokens"] == 100


@pytest.mark.parametrize("fake_id", ["the film", "TR-0001", "L1-FLOW ", "lot-film-0042"])
def test_an_id_with_no_known_shape_is_invented(store, game_id, fake_id):  # criterion 9
    llm = FakeLLM(submit(causes=[CAUSE | {"evidence_ids": [fake_id]}]))
    with pytest.raises(TriageFailed, match="invented_id"):
        triage(store, llm, game_id, INCIDENT)


def test_ten_tool_calls_are_allowed(store, game_id):  # criterion 10
    look = use("get_incident", incident_id=INCIDENT)
    result = triage(store, FakeLLM(turn(*[look] * 10), submit()), game_id, INCIDENT)
    assert len(result["meta"]["tool_calls"]) == 10


@pytest.mark.parametrize("turns", [[11], [1] * 11])
def test_the_eleventh_tool_call_stops_it(store, game_id, turns):  # criterion 10
    look = use("get_incident", incident_id=INCIDENT)
    with pytest.raises(TriageFailed, match="tool_call_limit"):
        triage(store, FakeLLM(*[turn(*[look] * n) for n in turns]), game_id, INCIDENT)
    [saved] = runs(store, game_id)
    assert len(saved["tool_calls"]) == 10


def test_the_time_runs_out(store, game_id):  # criterion 11
    def slow(_):
        time.sleep(0.3)
        return turn(use("get_incident", incident_id=INCIDENT))

    llm = FakeLLM(slow, submit())
    with pytest.raises(TriageFailed, match="triage_timeout"):
        triage(store, llm, game_id, INCIDENT, max_seconds=0.2)
    assert len(llm.calls) == 1

    llm = FakeLLM(slow, submit())
    triage(store, llm, game_id, INCIDENT)
    first, second = (timeout for *_, timeout in llm.calls)
    assert 59 < first <= 60 and second <= first - 0.3


@pytest.mark.parametrize(
    ("step", "status", "code"),
    [
        (turn(text="It was the film."), 502, "dossier_missing"),
        (submit(causes=[]), 502, "dossier_invalid"),
        (LLMTimeout(), 504, "triage_timeout"),
        (LLMRateLimited(), 503, "llm_rate_limited"),
        (LLMError("key=secret"), 502, "llm_unavailable"),
    ],
)
def test_failures_are_named_and_saved(  # criteria 2, 11, 12
    database_url, tmp_path, store, game_id, step, status, code
):
    response = post(database_url, tmp_path, game_id, FakeLLM(step))
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert "secret" not in json.dumps(response.json())
    assert [run["error_code"] for run in runs(store, game_id)] == [code]
