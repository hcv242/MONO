#!/usr/bin/env python3
"""Checks what the Max for Live device sends to vst~ against the plugin's parameters.
vst~ sets plug-in parameters by name and ignores names it can't match (no error), which left the
filter Env knob dead with the 17-character "Filter Env Amount". So every plugin parameter name must
be 12 characters or less and unique, every name in m4l/MONO.amxd must be one of them, and every parameter must have its control.
Then every control's lowest, highest and default value must arrive as that same value, and be the plugin's own range and default.
Usage: python3 tools/check_param_names.py   (from the repository root; exits 1 on a problem)"""
import re, sys
from maxsim import Device, LIVE, normal, plain, plugin_params

params = plugin_params(); info = dict(params); bad = []
for n, _ in params:
    if len(n) > 12: bad.append("plugin name longer than 12 characters: %r" % n)
if len(info) != len(params): bad.append("duplicate plugin parameter names")
d = Device()
d.start(); d.dialog = "/a.sfz"; d.out(d.name["SFZ Load"], 0, "bang"); d.flush()                       # some names are only made when their value is sent
sent = {n for n, _ in d.take()} | {t[1] for t in d.T.values() if t[0] == "prepend" and len(t) == 2 and t[1] not in ("set", "get", "0", "xyc", "midievent", "clickadd", "setwidth", "snap2grid", "latency", "lineto", "rawfloat")}
for n in sorted(sent - set(info)): bad.append("device sends a name the plugin doesn't have: %r" % n)
for n in sorted(set(info) - sent - {"Save Slot", "Save Preset", "Cutoff", "Bell Freq", "Bell Q", "SFZ State"} - {q for q in info if q.startswith(("MONO ", "Meter"))}): bad.append("the device has no control for %r" % n)
print("%d plugin parameters, %d sent by the device" % (len(params), len(sent)))

d = Device().start(); start = {}
for n, v in d.take(): start[n] = v
for n in sent & set(info):
    if n in ("Song Delay", "Preset Load"): continue             # as long as the device holds the notes back; a program change
    if n not in start: n.startswith("SFZ ") or bad.append("%s isn't sent on load" % n)
    elif n.startswith("SFZ "): bad.append("a path is sent, but no file was chosen")
    elif n == "Cutoff Hz": pass                # the lowest value in the plugin means "use Cutoff" (sets from before 1.0.8)
    elif abs(start[n] - normal(info[n], info[n][2])) > 1e-5: bad.append("%s starts at %g, in the plugin at %g" % (n, start[n], normal(info[n], info[n][2])))
seen = set()
for i, b in d.box.items():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {}); ln = v.get("parameter_longname")
    # (the Note Delay control is hidden; the plugin's Song Delay has to follow it)
    if b["maxclass"] not in LIVE or not ln or v.get("parameter_invisible"): continue
    was = d.S[i]["v"]
    lo, hi = (0, len(v["parameter_enum"]) - 1) if "parameter_enum" in v else (v["parameter_mmin"], v["parameter_mmax"])
    for x in (lo, hi, was):
        d.take(); d.send(i, 0, [x]); got = [q for q in d.take() if q[0] in info]; d.flush(); d.take()
        if ln == "Preset Slot": continue
        if len(got) != 1: bad.append("%s sends %s" % (ln, got)); break
        n, y = got[0]; seen.add(n)
        if not -1e-6 <= y <= 1 + 1e-6: bad.append("%s = %g sends %g" % (ln, x, y)); break
        p = plain(info[n], min(1, max(0, y)))
        want = x + (info[n][0] if "parameter_enum" in v else 0)
        # a menu may leave out the plugin's first entries
        if abs(p - want) > 2e-3 * max(1, abs(want)) and not (n in ("Uni Rate",) and p == want + 1): bad.append("%s = %g arrives as %g" % (ln, x, p)); break
missing = [n for n in sent & set(info) - seen if not re.match(r"L\d P\d\d$|SFZ \d+$|Preset (Write|Load)$", n)]
if missing: bad.append("sent, but not by a control: %s" % missing[:5])
print("%d controls: ranges and defaults compared" % len(seen))
for b in bad[:40]: print("FAIL:", b)
sys.exit(1 if bad else 0)
