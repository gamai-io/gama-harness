"""Extracted from gama_harness (is_machine_goal) into gama_core.agent.is_machine_goal; live harness context resolved at call time."""


def is_machine_goal(harness, goal):
    h = harness
    node_hits = h.node_hits
    t = (goal or "").lower()
    if node_hits(goal):
        return True
    return any(k in t for k in ("otvori", "pokreni", "zatvori", "screenshot", "ekran", "prebaci", "inventory",
                                "inventar", "instalira", "shell", "klikni", "ukucaj", "restart", "winamp",
                                "notepad", "kalkulator", "paint", "minimiz", "maksimiz", "prevuci",
                                "skroluj", "ugasi", "ukljuci", "iskljuci"))

