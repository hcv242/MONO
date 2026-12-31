#!/usr/bin/env python3
"""Plays POLY in the real Max and writes down what Max says about it.
python3 tools/probe_poly.py OUT_DIR [POLY.amxd]; then, on a Mac: open -n -a ".../Max.app" OUT_DIR/probe.maxpat
It writes OUT_DIR/probe.txt (Max's errors and how loud the voice alone and the whole device are) and quits. Nothing is sent to the speakers.
Max can open the last session's windows again, and the old probe would then run and quit it: use a new OUT_DIR each time and rename it after use."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "m4l"))
import poly_spec as S
out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
def files(path):
    """the files inside a frozen device"""
    d = Path(path).read_bytes(); d = d[d.index(b"mx@c"):]; end = int.from_bytes(d[12:16], "big"); pos = end + 8; r = {}
    while pos < len(d):
        n = int.from_bytes(d[pos + 4:pos + 8], "big"); e = d[pos + 8:pos + n]; f = {}; pos += n
        while e:
            m = int.from_bytes(e[4:8], "big"); f[e[:4]] = e[8:m]; e = e[m:]
        a, z = (int.from_bytes(f[k], "big") for k in (b"of32", b"sz32")); r[f[b"fnam"].rstrip(b"\0").decode()] = d[a:a + z].rstrip(b"\0")
    return r
fs = files(sys.argv[2] if len(sys.argv) > 2 else ROOT / "m4l/POLY.amxd")
voice = [n for n in fs if n != "POLY.amxd"][0]
(out / voice).write_bytes(fs[voice])
dev = json.loads(fs["POLY.amxd"]); P = dev["patcher"]
def add(P, i, text, ins=1, outs=1, cls="newobj", **kw): P["boxes"].append({"box": dict({"id": i, "maxclass": cls, "text": text, "numinlets": ins, "numoutlets": outs, "outlettype": [""] * outs, "patching_rect": [20 + 90 * (len(P["boxes"]) % 9), 20, 80, 22]}, **kw)})
def cord(P, a, o, b, i): P["lines"].append({"patchline": {"source": [a, o], "destination": [b, i]}})
def find(P, start): return [b["box"]["id"] for b in P["boxes"] if b["box"].get("text", "").startswith(start)][0]
def meter(P, src, o, name):
    add(P, "pk" + name, "peakamp~ 100", 2, 1); add(P, "pp" + name, "prepend level " + name); add(P, "ps" + name, "s probe_in", 1, 0)
    cord(P, src, o, "pk" + name, 0); cord(P, "pk" + name, 0, "pp" + name, 0); cord(P, "pp" + name, 0, "ps" + name, 0)
# the whole device, with notes that come in where the MIDI does
poly, parse = find(P, "poly~ "), find(P, "midiparse")
meter(P, poly, 0, "device_left"); meter(P, poly, 1, "device_right")
add(P, "nr", "r probe_note", 0, 1); add(P, "ni", "zl iter 1", 2, 2); cord(P, "nr", 0, "ni", 0); cord(P, "ni", 0, parse, 0)
P["openinpresentation"] = 0
for k in ("openrect", "devicewidth"): P.pop(k, None)
(out / "device.maxpat").write_text(json.dumps(dev))
# one voice's gen~ alone
V = json.loads(fs[voice])["patcher"]; g = [b for b in V["boxes"] if b["box"].get("text", "").startswith("gen~")][0]
g["box"]["text"] = "gen~"
Q = {"fileversion": 1, "appversion": V["appversion"], "classnamespace": "box", "rect": [80, 80, 500, 300], "boxes": [g], "lines": []}
add(Q, "vr", "r probe_voice", 0, 1); cord(Q, "vr", 0, g["box"]["id"], 0)
add(Q, "b", "buffer~ probe_none @samps 640", 1, 2)
for k, n in enumerate(("voice_sounding", "voice_left", "voice_right")): meter(Q, g["box"]["id"], k, n)
(out / "voice.maxpat").write_text(json.dumps({"patcher": Q}))
R = {"fileversion": 1, "rect": [80, 80, 500, 300], "boxes": [], "lines": []}
add(R, "js", 'js probe.js "%s"' % out); add(R, "lb", "loadbang", 1, 1); add(R, "in", "r probe_in", 0, 1); add(R, "er", "error", 1, 1); add(R, "ep", "prepend said")
cord(R, "lb", 0, "js", 0); cord(R, "in", 0, "js", 0); cord(R, "er", 0, "ep", 0); cord(R, "ep", 0, "js", 0); add(R, "on", "1", 2, 1, "message"); add(R, "lb2", "loadbang", 1, 1); cord(R, "lb2", 0, "on", 0); cord(R, "on", 0, "er", 0)
(out / "probe.maxpat").write_text(json.dumps({"patcher": R}))
# every filter model, and every LFO: depth 100 % to Volume as a gate, so that a note starts at nothing and gets loud in the middle of the cycle
more = ""
for k in range(1, len(S.FILTERS)): more += """    [500, function () { messnamed("---poly", "ftype", %d); messnamed("probe_note", 144, 60, 100); }],
    [600, function () { levels("filter %s, one note"); messnamed("probe_note", 128, 60, 0); }],
    [100, function () { peaks = {}; }],
""" % (3 * k, S.FILTERS[k])
more += """    [100, function () { messnamed("---poly", "ftype", 0); var b = new Buffer("---polydata"), t = []; for (var l = 0; l < 8; l++) t.push(b.peek(1, %d + l * 8 + 7)); say("the LFOs go to " + t.join(" ")); }],
""" % S.SETTINGS
for l in range(S.LFOS):
    at = S.SETTINGS + l * 8
    more += """    [400, function () { var b = new Buffer("---polydata"); b.poke(1, %d, [20, 1, 0, 0, 0, 0, 100, 12]); messnamed("probe_note", 144, 60, 100); }],
    [250, function () { peaks = {}; }],
    [310, function () { levels("LFO %d on Volume, the middle of the cycle"); }],
    [110, function () { peaks = {}; }],
    [400, function () { levels("LFO %d on Volume, the end of the cycle"); messnamed("probe_note", 128, 60, 0); new Buffer("---polydata").poke(1, %d, [0, 0]); }],
""" % (at, l + 1, l + 1, at + 6)
(out / "probe.js").write_text("""outlets = 0;
var dir = jsarguments[1], log = [], peaks = {}, step = 0, task = new Task(run, this);
function say(t) { log.push(t); var f = new File(dir + "/probe.txt", "write", "TEXT"); f.eof = 0; for (var i = 0; i < log.length; i++) f.writeline(log[i]); f.close(); }
function bang() { say("Max " + max.version + " " + max.os + " " + max.arch); task.schedule(1000); }
function said() { say("  max: " + arrayfromargs(arguments).join(" ")); }
function level(n, v) { peaks[n] = Math.max(peaks[n] || 0, v); }
function levels(t) { var s = []; for (var n in peaks) s.push(n + " " + peaks[n].toFixed(4)); say(t + ": " + (s.join(", ") || "no signal")); peaks = {}; }
var steps = [
    [1500, function () { say("-- voice.maxpat"); messnamed("max", "openfile", "v", dir + "/voice.maxpat"); }],
    [1500, function () { messnamed("dsp", "start"); }],
    [1000, function () { levels("voice, before the note"); messnamed("probe_voice", "p_note", 60); messnamed("probe_voice", "p_gate", 1); messnamed("probe_voice", "p_trig", 1); }],
    [500, function () { levels("voice, note on"); messnamed("probe_voice", "p_gate", 0); }],
    [4000, function () { levels("voice, let go"); say("-- device.maxpat"); messnamed("max", "openfile", "d", dir + "/device.maxpat"); }],
    [2000, function () { messnamed("dsp", "start"); }],
    [1500, function () { levels("device, before the note"); messnamed("probe_note", 144, 60, 100); }],
    [700, function () { levels("device, one note"); messnamed("probe_note", 144, 64, 100, 144, 67, 100); }],
    [700, function () { levels("device, three notes"); messnamed("probe_note", 128, 60, 0, 128, 64, 0, 128, 67, 0); }],
    [1500, function () { peaks = {}; }],
    [500, function () { levels("device, after the notes"); }],
MORE    [300, function () { messnamed("dsp", "stop"); say("done"); messnamed("max", "quit"); }]];
function run() { steps[step][1](); if (++step < steps.length) task.schedule(steps[step - 1][0]); }
""".replace("MORE", more))
print("wrote", out / "probe.maxpat")
