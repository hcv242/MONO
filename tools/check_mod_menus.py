#!/usr/bin/env python3
"""Checks that the OSC, UNISON, FILTER, MOD MATRIX and LFO menus in the device list the same entries, in the same order, as the plugin (the device
sends the position in the list), and that defaults agree. Usage: python3 tools/check_mod_menus.py   (from the repository root)"""
import json, re, sys
src = open("plugins/MONO/MonoDSP.hpp").read()
def names(array):
    body = re.search(r"%s\[[\w +]+\] = \{(.*?)\};" % array, src, re.S).group(1)
    return re.findall(r'"([^"]+)"', body)
raw = open("m4l/MONO.amxd", "rb").read()
boxes = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])["patcher"]["boxes"]
ctl = {b["box"]["varname"]: b["box"]["saved_attribute_attributes"]["valueof"] for b in boxes
       if b["box"].get("varname") and "saved_attribute_attributes" in b["box"]}
want = {"Mod %d From" % k: "kModSrcNames" for k in range(1, 7)}
want.update({"Mod %d Dest" % k: "kModDstNames" for k in range(1, 7)})
for k in range(1, 9): want.update({"L%d Rate" % k: "kLfoRateNames", "L%d Mode" % k: "kLfoModeNames"})
P = re.findall(r'"(P [^"]+)"', open("plugins/MONO/MonoPlaits.hpp").read())
want.update({ "Unison": "kUniModeNames", "Play Mode": "kPlayModeNames", "Mod Env Dest": "kModDstNames"})
bad = [c for c, a in want.items() if ctl[c]["parameter_enum"] != names(a)]
own = [n.replace("Square", "Sqr") for n in names("kWaveNames")]
fx = re.findall(r'"([^"]+)"', re.search(r"kFxNames\[kFxCount\] = \{(.*?)\};", open("plugins/MONO/MonoFx.hpp").read(), re.S).group(1))
for c in ("Filter Mode", "F2 Mode"):
    if ctl[c]["parameter_enum"] != names("kFilterModeNames") + fx: bad.append(c)
for c in ("Wave", "O2 Wave", "O3 Wave"):
    if ctl[c]["parameter_enum"] != own + P or len(P) != 24: bad.append(c)
if ctl["Unison Rate"]["parameter_enum"] != names("kDetuneNames")[1:]: bad.append("Unison Rate")
if ctl["Poly Voices"]["parameter_enum"] != ["%d Voices" % n for n in range(2, 9)] or "static constexpr int kMaxPoly = 8;" not in src: bad.append("Poly Voices")
for c, sym in (("Voices", "voices"), ("Phase", "phase"), ("Detune", "detune"), ("Rate", "rate"), ("Blend", "blend")):
    lo, d = re.search(r'"uni_%s",\s*"[^"]+",\s*"\w*%%?",\s*(\d+), \w+, (\d+)' % sym, src).groups()
    if ctl["Unison " + c]["parameter_initial"][0] != int(d) - (int(lo) if c == "Voices" else 0): bad.append("Unison %s default" % c)
for b in bad: print("FAIL:", b, "differs between the device and the plugin")
print("menus against the plugin:", "FAIL" if bad else "ok"); sys.exit(1 if bad else 0)
