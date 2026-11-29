#!/usr/bin/env python3
"""Checks that the device's notes reach the plugin: there must be a path of patch cords from midiin to
the vst~ object, and the note-delay pipe must have a delay. Usage: python3 tools/check_midi_path.py"""
import json, re, sys
d = open("m4l/MONO.amxd", "rb").read()
p = json.loads(d[d.find(b"{"):d.rfind(b"}") + 1])["patcher"]
box = {b["box"]["id"]: b["box"] for b in p["boxes"]}
out = {}
for l in p["lines"]:
    s, t = l["patchline"]["source"][0], l["patchline"]["destination"][0]
    out.setdefault(s, []).append(t)
start = [i for i, b in box.items() if b.get("text", "") == "midiin"]
vst = [i for i, b in box.items() if b.get("text", "").startswith("vst~")]
if len(start) != 1 or len(vst) != 1:
    sys.exit("expected one midiin and one vst~, found %d and %d" % (len(start), len(vst)))
seen, todo = set(), list(start)
while todo:
    i = todo.pop()
    if i in seen: continue
    seen.add(i); todo += out.get(i, [])
if vst[0] not in seen:
    sys.exit("FAIL: no patch-cord path from midiin to vst~")
pipes = [b["text"] for i, b in box.items() if i in seen and b.get("text", "").startswith("pipe")]
for t in pipes:
    m = re.match(r"pipe 0 0 0 (\d+(\.\d+)?)$", t)
    if not m or float(m.group(1)) <= 0:
        sys.exit("FAIL: note pipe '%s' must delay notes by more than 0 ms" % t)
if p.get("is_mpe") != 1:
    sys.exit("FAIL: the device must be MPE-enabled (is_mpe 1) so Live sends per-note pitch bend")
print("midiin -> vst~ path ok (%d objects on the way, note pipe: %s)" % (len(seen), ", ".join(pipes) or "none"))
