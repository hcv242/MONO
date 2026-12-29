#!/usr/bin/env python3
"""Checks that the MOD MATRIX, FILTER, UNISON and LANES menus in the device list the same entries, in the same order, as the plugin (the device
sends the position in the list), and that defaults agree. Usage: python3 tools/check_mod_menus.py   (from the repository root)"""
import json, re, sys
src = open("plugins/MONO/MonoDSP.hpp").read()
def names(array):
    body = re.search(r"%s\[\w+\] = \{(.*?)\};" % array, src, re.S).group(1)
    return re.findall(r'"([^"]+)"', body)
raw = open("m4l/MONO.amxd", "rb").read()
boxes = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])["patcher"]["boxes"]
ctl = {b["box"]["varname"]: b["box"]["saved_attribute_attributes"]["valueof"] for b in boxes
       if b["box"].get("varname") and "saved_attribute_attributes" in b["box"]}
want = {"Mod %d Source" % k: "kModSrcNames" for k in range(1, 7)}
want.update({"Mod %d Dest" % k: "kModDstNames" for k in range(1, 7)})
want.update({"Lane %d Dest" % k: "kModDstNames" for k in (1, 2, 3)})
want.update({"Lane %d Mode" % k: "kLaneModeNames" for k in (1, 2, 3)})
for k in (1, 2): want.update({"LFO %d Shape" % k: "kLfoShapeNames", "LFO %d Rate" % k: "kLfoRateNames"})
P = re.findall(r'"(P [^"]+)"', open("plugins/MONO/MonoPlaits.hpp").read())
want.update({"Filter Mode": "kFilterModeNames", "Unison": "kUniModeNames", "Play Mode": "kPlayModeNames", "Mod Env Dest": "kModDstNames"})
bad = [c for c, a in want.items() if ctl[c]["parameter_enum"] != names(a)]
own = [n.replace("Square", "Sqr") for n in names("kWaveNames")]
if ctl["Wave"]["parameter_enum"] != own + P or len(P) != 24: bad.append("Wave")
if ctl["Osc 2 Wave"]["parameter_enum"] != ["As Osc 1"] + own + P: bad.append("Osc 2 Wave")
for k in (1, 2):
    d = int(re.search(r'"LFO%d Rate", "", 0, kLfoRateCount - 1, (\d+)' % k, src).group(1))
    if ctl["LFO %d Rate" % k]["parameter_initial"][0] != d: bad.append("LFO %d Rate default" % k)
if ctl["Unison Rate"]["parameter_enum"] != names("kDetuneNames")[1:]: bad.append("Unison Rate")
if ctl["Poly Voices"]["parameter_enum"] != ["%d Voices" % n for n in range(2, 9)] or "static constexpr int kMaxPoly = 8;" not in src: bad.append("Poly Voices")
for c, sym in (("Voices", "voices"), ("Phase", "phase"), ("Detune", "detune"), ("Rate", "rate"), ("Blend", "blend")):
    lo, d = re.search(r'"uni_%s",\s*"[^"]+",\s*"\w*%%?",\s*(\d+), \w+, (\d+)' % sym, src).groups()
    if ctl["Unison " + c]["parameter_initial"][0] != int(d) - (int(lo) if c == "Voices" else 0): bad.append("Unison %s default" % c)
if any(ctl["Lane %d Length" % k]["parameter_enum"] != names("kLfoRateNames") + ["Seq"] for k in (1, 2, 3)): bad.append("Lane Length")
for b in bad: print("FAIL:", b, "differs between the device and the plugin")
print("menus against the plugin:", "FAIL" if bad else "ok"); sys.exit(1 if bad else 0)
