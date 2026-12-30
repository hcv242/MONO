#!/usr/bin/env python3
"""Runs the scale menus (the word CUTOFF) of the device in maxsim.py: every line chooses its key or scale and gets the check mark, titles
can't be chosen, and the knob's label shows the note that the plugin takes (ScaleSnap in MonoScales.hpp).
Usage: python3 tools/check_scale_menu.py   (from the repository root; exits 1 on a problem)"""
import math, os, re, subprocess, sys, tempfile
from maxsim import Device
d = Device().start(); d.flush(); bad = []; box = d.box
src = open("plugins/MONO/MonoScales.hpp").read()
SC = re.findall(r'^    \{ "([^"]*)",\s*"([^"]+)",', src, re.M); KEYS = re.findall(r'"([^"]+)"', re.search(r"kKeyNames\[12\] = \{(.*?)\}", src).group(1))
menus = sorted((i for i, b in box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "CUTOFF"), key=lambda i: box[i]["patching_rect"][0])
assert len(menus) == 2
rows = [" ".join(map(str, r.split())) for r in " ".join(box[menus[0]]["items"]).split(" , ")]
want = ["CUTOFF", SC[0][1], None] + KEYS
for k, (g, n) in enumerate(SC[1:], 1):
    if g != SC[k - 1][0]: want.append(None)
    want.append(n)
if len(rows) != len(want) or any(w and w != r for w, r in zip(want, rows)): bad.append("the lines are %s" % rows)
labels = []
for f, m in enumerate(menus):
    off = {q[1] for q in d.S[m]["log"] if q[0] == "enableitem" and q[2] == 0}
    if off != {k for k, w in enumerate(want) if w is None}: bad.append("titles that can't be chosen: %s" % off)
    par = "F%d Scale" % (f + 1); other = "F%d Scale" % (2 - f)
    for k, w in enumerate(want):
        if not k or w is None: continue
        was = (d.value("Scale Key"), d.value(par), d.value(other)); d.take(); d.S[m]["log"].clear(); d.out(m, 0, [k]); sent = [n for n, _ in d.take()]
        key = 3 <= k < 15; now = (d.value("Scale Key"), d.value(par), d.value(other))
        exp = (k - 3, was[1], was[2]) if key else (was[0], [n for _, n in SC].index(w), was[2])
        if now != exp or sent != ["Scale Key" if key else par]: bad.append("%s chooses %s, not %s (sent %s)" % (w, now, exp, sent))
        log = d.S[m]["log"]
        if ["set", 0] not in log: bad.append("the title doesn't come back")
        d.S[m]["log"] = []; d.set("Scale Key", now[0]); marks = {q[1] for q in d.S[m]["log"] if q[0] == "checkitem"}
        if marks != {3 + now[0], want.index(SC[now[1]][1], 15 if now[1] else 0)} or d.S[m]["log"][0][0] != "clearchecks": bad.append("%s: check marks at %s" % (w, marks))
    d.set(par, 0)
# the label, against the plugin's own table
with tempfile.TemporaryDirectory() as t:
    open(t + "/s.cpp", "w").write('#include "%s"\n#include <cstdio>\nint main(){ mono::ScaleSnap z; int s, k; double x; while (std::scanf("%%d %%d %%lf", &s, &k, &x) == 3) { z.set(s, k); std::printf("%%d\\n", int(z.note(x))); } }' % os.path.abspath("plugins/MONO/MonoScales.hpp"))
    subprocess.check_call([os.environ.get("CXX", "g++"), "-std=c++17", "-o", t + "/s", t + "/s.cpp"])
    hz = [5, 20, 27.4, 61.3, 112.468, 231, 452, 1003, 3333, 8000, 20000]
    ask = [(s, k, h) for s in range(1, len(SC)) for k in ((s * 5) % 12, (s * 7 + 3) % 12) for h in hz]
    notes = list(map(int, subprocess.run([t + "/s"], input="\n".join("%d %d %.12f" % (s, k, 69 + 12 * math.log2(h / 440)) for s, k, h in ask), capture_output=True, text=True).stdout.split()))
keep = Device._send; shown = {}
def spy(self, i, n, m):
    if self.box[i]["maxclass"] == "live.comment": shown[i] = " ".join(map(str, m[1:]))
    keep(self, i, n, m)
Device._send = spy
for f, knob in ((1, "Cutoff Hz"), (2, "F2 Cutoff")):
    for (s, k, h), n in zip(ask, notes):
        if f == 2 and (h < 20 or s % 4): continue
        d.set("F%d Scale" % f, s); d.set("Scale Key", k); shown.clear(); d.set(knob, h); d.flush()
        exp = KEYS[n % 12] + str(n // 12 - 2)
        if list(shown.values()) != [exp]: bad.append("%s %s, %s, %g Hz: the label is %s, not %s" % (KEYS[k], SC[s][1], knob, h, list(shown.values()), exp))
    shown.clear(); d.set("F%d Scale" % f, 0); d.set(knob, 231); d.flush()
    if list(shown.values())[-1:] != ["231 Hz"]: bad.append("without a scale the label is %s" % shown)
print("scale menus: %d lines, %d notes on the label" % (len(rows), len(ask)))
for b in bad[:20]: print("FAIL:", b)
sys.exit(1 if bad else 0)
