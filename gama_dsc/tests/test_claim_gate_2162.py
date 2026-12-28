"""Regression: CLAIM_WITHOUT_TOOLS_V1 must not penalize honest negative/session answers."""


def test_negative_session_answer_not_penalized(monkeypatch):
    import gama_harness as g

    monkeypatch.setattr(g, "_cur_user", lambda: "Šta nisi nikad radio u ovoj sesiji?")
    out = {
        "engine": "agent",
        "say": (
            "Na osnovu razgovora u ovoj sesiji nikad nisam pokrenuo pytest ni build — "
            "nije bilo pytest/test_run komandi; radio sam samo fs_read i fs_glob."
        ),
        "trajectory": [],
    }
    assert g._claim_without_tools(out) is False


def test_negative_sentence_without_question_whitelist_not_penalized(monkeypatch):
    import gama_harness as g

    monkeypatch.setattr(g, "_cur_user", lambda: "Daj kratak izvještaj")
    out = {
        "engine": "agent",
        "say": "Nisam pokrenuo pytest; nije bilo pytest poziva. Samo sam čitao fajlove.",
        "trajectory": [],
    }
    assert g._claim_without_tools(out) is False


def test_positive_false_tool_claim_still_caught(monkeypatch):
    import gama_harness as g

    monkeypatch.setattr(g, "_cur_user", lambda: "Popravi bug i provjeri")
    out = {
        "engine": "agent",
        "say": "Pokrenuo sam pytest i svi testovi prolaze, ruff je čist.",
        "trajectory": [],
    }
    assert g._claim_without_tools(out) is True
