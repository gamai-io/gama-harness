"""Extracted from gama_harness (_sk) into gama_core.runtime.sk; live harness context resolved at call time."""


def _sk(harness, combo):
    h = harness
    combo = (combo or "").lower().replace(" ", "")
    mods = ""
    if "ctrl" in combo or "control" in combo:
        mods += "^"
    if "alt" in combo:
        mods += "%"
    if "shift" in combo:
        mods += "+"
    if "win" in combo or "meta" in combo:
        mods += "#"
    key = combo.split("+")[-1]
    sp = {"enter": "{ENTER}", "tab": "{TAB}", "esc": "{ESC}", "escape": "{ESC}", "space": " ",
          "del": "{DEL}", "delete": "{DEL}", "backspace": "{BACKSPACE}", "bs": "{BACKSPACE}",
          "up": "{UP}", "down": "{DOWN}", "left": "{LEFT}", "right": "{RIGHT}",
          "home": "{HOME}", "end": "{END}", "pgup": "{PGUP}", "pgdn": "{PGDN}", "insert": "{INS}",
          "f1": "{F1}", "f2": "{F2}", "f3": "{F3}", "f4": "{F4}", "f5": "{F5}", "f6": "{F6}",
          "f7": "{F7}", "f8": "{F8}", "f9": "{F9}", "f10": "{F10}", "f11": "{F11}", "f12": "{F12}"}
    return mods + sp.get(key, key)

