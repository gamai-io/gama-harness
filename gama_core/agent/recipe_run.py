"""Extracted from gama_harness (_recipe_run) into gama_core.agent.recipe_run; live harness context resolved at call time."""


def _recipe_run(harness, args):
    h = harness
    a = args or {}
    try:
        import gama_recipes as _rc
        return _rc.tool_recipe(a)
    except Exception as e:
        return {"ok": False, "err": "recipe_run: %s" % str(e)[:200]}

