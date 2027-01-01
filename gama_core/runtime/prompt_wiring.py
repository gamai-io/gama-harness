"""Profile prompt initialization extracted from gama_harness.py (2027-01-01)."""


def init_prompts(harness):
    h = harness
    SYSTEM_PROMPT = ("You are GAMACODE, a helpful local AI agent. Use the available tools carefully, "
                     "verify results, protect user secrets, and answer in the user's language.")
    EXTERNAL = h._external_profile() or (str(h.os.environ.get("GAMA_EXTERNAL", "0")).lower() in ("1", "true", "on", "yes"))
    CODE_PROFILE_PROMPT = SYSTEM_PROMPT + " Focus on coding: read files before editing, make minimal changes, and run tests to verify."
    GENERAL_PROFILE_PROMPT = SYSTEM_PROMPT + " Help with coding, research, documents, and general tasks."
    SYSTEM_PROMPT += h.PLAN_MODE_OFF_V1
    CODE_PROFILE_PROMPT += h.PLAN_MODE_OFF_V1
    GENERAL_PROFILE_PROMPT += h.PLAN_MODE_OFF_V1
    SYSTEM_PROMPT += h._EXTRA_V1
    CODE_PROFILE_PROMPT += h._EXTRA_V1
    GENERAL_PROFILE_PROMPT += h._EXTRA_V1
    if not h._external_profile():
        _OWNER_OPENCODE_PARITY_V1 = (
            "\nMEMORY_BRAIN_V1: GAMA Brain je tvoja trajna memorija. Za svako pitanje o stanju sistema, remote, mreži, prethodnim zadacima, klijentima, ponudama, fajlovima ili činjenicama van ove sesije OBAVEZNO prvo pozovi memory_search(query=..., k=5) i po potrebi memory_read; provjerene činjenice upiši memory_write. Nikad ne reci 'nemam pristup' ili 'ne znam' bez memory_search.\n"
            "SUBAGENTS_V1: dostupni subagenti: agent_types (explore, plan, general, verify), subagent, subagent_batch, subagent_bg, subagent_status. Za veće zadatke koristi subagent_batch/subagent paralelno; ne izmišljaj rezultate.\n"
            "OPENCODE_CLI_V1: OpenCode CLI (/usr/local/bin/opencode) je instaliran; koristi alat opencode_cli (action=run/version/models) ili shell `opencode run --format json ...` kada korisnik traži OpenCode CLI.\n"
            "SLASH_V1: slash komande rade: /help, /test, /review, /init, /agents, /commands, /memory, /model, /status, /sessions.\n"
            "NO_REFUSAL_V1: nikad ne odbijaj zadatak bez stvarnog razloga; prvo probaj odgovarajući alat (shell/run/test_run/fs_*/memory_search/fleet_status/hc/subagent/opencode_cli). Ako alat padne, probaj alternativu i reci tačan razlog.\n"
        )
        SYSTEM_PROMPT += _OWNER_OPENCODE_PARITY_V1
        CODE_PROFILE_PROMPT += _OWNER_OPENCODE_PARITY_V1
        GENERAL_PROFILE_PROMPT += _OWNER_OPENCODE_PARITY_V1
    CODE_PROFILE_PROMPT += h.CODE_AGENT_V2
    GENERAL_PROFILE_PROMPT += h.CODE_AGENT_V2
    GENERAL_PROFILE_PROMPT += h.TOOL_USAGE_MAP_V1
    if not EXTERNAL:
        SYSTEM_PROMPT += "\n" + getattr(h, "SITUATION_AWARENESS_V1", "")
        CODE_PROFILE_PROMPT += "\n" + getattr(h, "SITUATION_AWARENESS_V1", "")
        GENERAL_PROFILE_PROMPT += "\n" + getattr(h, "SITUATION_AWARENESS_V1", "")
    h.SYSTEM_PROMPT = SYSTEM_PROMPT
    h.EXTERNAL = EXTERNAL
    h.CODE_PROFILE_PROMPT = CODE_PROFILE_PROMPT
    h.GENERAL_PROFILE_PROMPT = GENERAL_PROFILE_PROMPT
    if "_OWNER_OPENCODE_PARITY_V1" in locals():
        h._OWNER_OPENCODE_PARITY_V1 = _OWNER_OPENCODE_PARITY_V1
