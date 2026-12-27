from gama_persistent import normalize_budget, reminders_due, should_continue


def test_reminders_at_time_thresholds():
    assert len(reminders_due(450, 600)) == 2
    assert len(reminders_due(570, 600, sent_count=2)) == 1


def test_reminders_interval():
    assert len(reminders_due(25, 600, every_s=10)) == 2
    assert reminders_due(9, 600, every_s=10) == []


def test_should_continue_and_budget():
    assert should_continue("unverified", remaining_s=10, continued=1)
    assert not should_continue("verified", remaining_s=10)
    assert not should_continue("unverified", remaining_s=10, continued=2)
    assert normalize_budget(30, 600) == {"max_steps": 40, "wall_s": 900.0}


def test_persistent_opt_out(monkeypatch):
    monkeypatch.setenv("GAMA_PERSISTENT", "0")
    assert reminders_due(600, 600) == []
    assert should_continue("unverified", remaining_s=10) is False
    assert normalize_budget(30, 600) == {"max_steps": 30, "wall_s": 600.0}
