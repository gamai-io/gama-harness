import gama_session_tree as st


def test_codex_and_claude_samples():
    codex = '{"payload":{"type":"session_meta","id":"c1"}}\n{"payload":{"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"hi"}]}}}'
    assert st.parse_codex_session(codex)["messages"] == [{"role": "user", "content": "hi"}]
    claude = [{"type":"user","uuid":"u","sessionId":"s","message":{"role":"user","content":"one"}}, {"type":"assistant","parentUuid":"u","message":{"role":"assistant","content":[{"type":"text","text":"two"}]}}]
    got = st.parse_claude_session(claude)
    assert got["session_id"] == "s" and got["count"] == 2


def test_generic_auto_and_redaction():
    raw = '[{"role":"user","content":"sk-1234567890 password=hunter2"}]'
    got = st.parse_transcript(raw, filename="chat.json")
    assert got["format"] == "generic" and "[REDACTED]" in got["messages"][0]["content"]
    assert st.detect_format('{"payload":{"type":"session_meta"}}') == "codex"


def test_tree_cycle_and_fork():
    got = st.build_tree([{"sid":"a"}, {"sid":"b","parent_sid":"a"}, {"sid":"c","parent_sid":"a"}, {"sid":"d","parent_sid":"e"}, {"sid":"e","parent_sid":"d"}])
    assert got["ok"] and got["count"] == 5 and len(got["edges"]) <= 3 and got["roots"]


def test_invalid_input():
    assert not st.parse_transcript("not json", fmt="bogus")["ok"]
