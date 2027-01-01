"""Extracted from gama_harness (_num) into gama_core.text.num; live harness context resolved at call time."""


def _num(harness, x):
    h = harness
    x=str(x).strip()
    if "," in x and "." in x:
        x=x.replace(".","").replace(",",".")
    elif x.count(".")>=1 and len(x.split(".")[-1])==3 and len(x.split(".")[0])<=3:
        x=x.replace(".","")
    else:
        x=x.replace(".","") if x.count(".")>=1 and x.replace(".","").isdigit() and len(x.split(".")[-1])==3 else x.replace(",",".")
    return float(x)

