#!/usr/bin/env python3
"""Checks the parameter names the Max for Live device sends to vst~ against the plugin.
vst~ sets plug-in parameters by name and ignores names it can't match (no error), which left the
filter Env knob dead with the 17-character "Filter Env Amount". So every plugin parameter name must
be 12 characters or less and unique, and every name in m4l/MONO.amxd must be one of them.
Usage: python3 tools/check_param_names.py   (from the repository root; exits 1 on a problem)"""
import json, re, sys

src = open("plugins/MONO/MonoDSP.hpp").read()
table = src[src.index("kParamInfo[kParamCount]"):]
names = [n for _, n in re.findall(r'\{ "(\w+)",\s*"([^"]+)"', table[:table.index("};")])]
bad = []
for n in names:
    if len(n) > 12: bad.append("plugin name longer than 12 characters: %r" % n)
if len(set(names)) != len(names): bad.append("duplicate plugin parameter names")

raw = open("m4l/MONO.amxd", "rb").read()
dev = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1].decode("utf-8", "replace"))
sent = set()
for b in dev["patcher"]["boxes"]:
    m = re.match(r'prepend "(.+)"$', b["box"].get("text", ""))
    if m: sent.add(m.group(1))
for n in sorted(sent - set(names)): bad.append("device sends a name the plugin doesn't have: %r" % n)

print("%d plugin parameters, %d sent by the device" % (len(names), len(sent)))
for b in bad: print("FAIL:", b)
sys.exit(1 if bad else 0)
