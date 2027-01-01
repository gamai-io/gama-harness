"""Extracted from gama_harness (_iter_json_objs) into gama_core.text.iter_json_objs; live harness context resolved at call time."""


def _iter_json_objs(harness, s):
    h = harness
    depth = 0
    start = -1
    instr = False
    esc = False
    for i, ch in enumerate(s):
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
            continue
        if ch == '"':
            instr = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    yield s[start:i + 1]
                    start = -1

