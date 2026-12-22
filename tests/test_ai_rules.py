"""The AI rules that need neither a database nor a model."""

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai.dossier import Dossier
from ai.ids import IN_TEXT
from tests.fake_llm import CAUSE, dossier

ROOT = Path(__file__).parent.parent
PROVIDER_SDKS = {
    "anthropic",
    "cohere",
    "google",
    "groq",
    "litellm",
    "mistralai",
    "ollama",
    "openai",
}


@pytest.mark.parametrize(
    "changes",
    [
        {"causes": []},
        {"status": "insufficient_evidence", "causes": [], "missing_evidence": []},
        {"causes": [CAUSE | {"confidence": 1.2}]},
        {"causes": [CAUSE | {"evidence_ids": []}]},
        {"causes": [CAUSE] * 4},
        {"causes": [CAUSE | {"category": "bad_luck"}]},
        {"causes": [CAUSE | {"summary": "a NUL \x00 inside"}]},
        {"verdict": "guilty"},
    ],
)
def test_a_dossier_outside_the_contract(changes):  # criterion 12
    with pytest.raises(ValidationError):
        Dossier.model_validate(dossier(**changes))


def test_a_dossier_inside_the_contract():  # criterion 12
    Dossier.model_validate(dossier())
    unsure = {"status": "insufficient_evidence", "causes": [], "missing_evidence": ["Seal photos"]}
    Dossier.model_validate(dossier(**unsure))


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("LOT-FILM-0099 jammed L1-FLOW, then L2.", ["LOT-FILM-0099", "L1-FLOW", "L2"]),
        (
            "From D002-T1 (SM-D002-T1-L1) to PO-0004/DT-0007",
            ["D002-T1", "SM-D002-T1-L1", "PO-0004", "DT-0007"],
        ),
        ("SKU-CHOC in INC-0001's shift", ["SKU-CHOC", "INC-0001"]),
        ("lot-film-0099 failed, not d002-t1", ["lot-film-0099", "d002-t1"]),
        ("The LOT-FILM family, SKU-level data and the L1-side seal", ["L1"]),
        ("OEE fell to 0.6 on a FIELD-CHECK, HTML5 and XL1", []),
    ],
)
def test_ids_inside_a_sentence(text, ids):  # criterion 9
    assert IN_TEXT.findall(text) == ids


def provider_imports(source: str) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module)
    return {name.split(".")[0] for name in names} & PROVIDER_SDKS


def test_only_the_adapters_know_a_provider():  # criterion 13
    assert provider_imports("from google import genai") == {"google"}
    assert provider_imports("def f():\n    import openai.types") == {"openai"}
    files = [
        path for folder in ("ai", "api", "sim", "tests") for path in (ROOT / folder).rglob("*.py")
    ]
    outside = [path for path in files if ROOT / "ai" / "llm" not in path.parents]
    assert len(outside) > 10
    assert {
        str(path): found for path in outside if (found := provider_imports(path.read_text()))
    } == {}
