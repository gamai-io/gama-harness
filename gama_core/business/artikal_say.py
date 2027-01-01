"""Extracted from gama_harness (_artikal_say) into gama_core.business.artikal_say; live harness context resolved at call time."""


def _artikal_say(harness, rows, terms=None, naslov="Cijena"):
    """ARTIKAL_SAY_V1: tabela naziv + VPC + MPC (PDV 17%) + stanje."""
    h = harness
    _h = "**%s: %s**" % (naslov, ", ".join(terms or [])) if terms else "**%s**" % naslov
    _h += "\n\n| sifra | naziv | VPC | MPC (PDV 17%) | JM | stanje |\n|---|---|---|---|---|---|\n"
    for _s, _n, _vpc, _mpc, _jm, _kol in rows:
        _h += "| %s | %s | %.2f | %.2f | %s | %s |\n" % (_s, _n, float(_vpc), float(_mpc), _jm or "", _kol)
    return _h

