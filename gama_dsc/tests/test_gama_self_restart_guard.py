"""Extracted SELF_RESTART_GUARD_V1 (gama_self_restart_guard)."""
import gama_harness as g
import gama_self_restart_guard as sg


def test_reexports_identity():
    assert g._self_restart_block is sg._self_restart_block
    assert g._SELF_UNIT_RE is sg._SELF_UNIT_RE
    assert g._SELF_VERBS is sg._SELF_VERBS


def test_blocks_self_service_restart_kill():
    msg = "zabranjeno: restart sopstvenog servisa"
    blocked = [
        "systemctl restart gama-harness",
        "systemctl stop gama_harness.service",
        "service gama-harness restart",
        "supervisorctl restart gama-harness",
        "docker restart gama-harness",
        "pkill -f gama_harness.py",
        "kill -9 $(pgrep gama-harness)",
    ]
    for c in blocked:
        assert sg._self_restart_block(c) == msg, c


def test_allows_other_commands_and_paths():
    allowed = [
        "", None,
        "sh workspace/out/dev/app/start.sh",
        "systemctl restart nginx",
        "pkill -f my_other_service",
        "echo gama-harness",
    ]
    for c in allowed:
        assert sg._self_restart_block(c) == "", c
