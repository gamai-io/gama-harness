"""Extracted from gama_harness (_lean_prompt_block) into gama_core.agent.lean_prompt_block; live harness context resolved at call time."""


def _lean_prompt_block(harness):
    h = harness
    return (
        "\n\nSMALL_MODEL_LEAN_V1 (obavezno za mali lokalni model): "
        "1) Ako možeš odgovoriti iz znanja ili datog konteksta, odgovori direktno BEZ ijednog alata. "
        "2) NIKAD ne pozivaj run/shell za echo, date, whoami, pwd, ls, cat, print ili 'provjeru' ako to nije stvarno potrebno za zadatak. "
        "3) Za fajlove koristi fs_read/fs_edit/fs_write/fs_glob/fs_grep; `run` samo za stvarne komande (build, test, git, skripta). "
        "4) Radi minimalno: pročitaj šta treba, izmijeni, uradi najviše jedan test/verifikaciju i odmah odgovori rezultatom. "
        "5) Ne ponavljaj isti alat/komandu i ne pozivaj alate da bi pokazao da rade. "
        "6) Ako alat nije u listi, pozovi tool_search; nikad ne izmišljaj ime alata, putanju ni komandu."
    )

