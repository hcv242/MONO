#!/usr/bin/env python3
"""Checks that the MOD MATRIX menus in the device list the same entries, in the same order, as the plugin (the device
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
for k in (1, 2): want.update({"LFO %d Shape" % k: "kLfoShapeNames", "LFO %d Rate" % k: "kLfoRateNames"})
bad = [c for c, a in want.items() if ctl[c]["parameter_enum"] != names(a)]
for k in (1, 2):
    d = int(re.search(r'"LFO%d Rate", "", 0, kLfoRateCount - 1, (\d+)' % k, src).group(1))
    if ctl["LFO %d Rate" % k]["parameter_initial"][0] != d: bad.append("LFO %d Rate default" % k)
for b in bad: print("FAIL:", b, "differs between the device and the plugin")
print("mod matrix menus:", "FAIL" if bad else "ok"); sys.exit(1 if bad else 0)
