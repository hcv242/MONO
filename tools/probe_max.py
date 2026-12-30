#!/usr/bin/env python3
"""Checks in the real Max that the objects do what tools/maxsim.py says they do, where the device relies on it.
python3 tools/probe_max.py OUT_DIR; then, on a Mac: open -n -a ".../Max.app" OUT_DIR/probe.maxpat
It writes OUT_DIR/probe.txt (one line per test: what came out, "ok" or "WRONG") and quits. Max can open the last session's patches again: move this one away after use."""
import json, sys
from pathlib import Path
out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
# name, objects (text), cords (from, outlet, to, inlet), messages in order (object, inlet, atoms), what the last object's outlets give
T = []
def test(name, objs, cords, sends, want): T.append((name, objs, cords, sends, want))
S = [(1, 1, 3, 1), (1, 0, 2, 0), (2, 0, 3, 0), (0, 0, 1, 0)]
test("points", ["listfunnel 1", "unpack 0 0.", "sprintf symout L1 P%02d", "pack s 0."], S, [(0, 0, [0.5, 0.25])], [[0, "L1 P01", 0.5], [0, "L1 P02", 0.25]])
test("sfz", ["listfunnel 0", "unpack 0 0.", "sprintf symout SFZ %03d", "pack s 0."], S, [(0, 0, [0.5, 1])], [[0, "SFZ 000", 0.5], [0, "SFZ 001", 1]])
test("prepend", ['prepend "L1 P01"'], [], [(0, 0, [0.5])], [[0, "L1 P01", 0.5]])
test("lookup", ["zl lookup", "tosymbol", "pack s 0."], [(0, 0, 1, 0), (1, 0, 2, 0)], [(0, 1, ["Filter Env", "Amp A Curve", "Drive"]), (2, 1, [0.5]), (0, 0, [0]), (0, 0, [2])], [[0, "Filter Env", 0.5], [0, "Drive", 0.5]])
test("lookup number", ["zl lookup"], [], [(0, 1, [7, 8.5, 9]), (0, 0, [1])], [[0, 8.5]])
test("names", ["i", "sprintf symout L%d %s"], [(0, 0, 1, 0)], [(1, 1, ["O1 Level"]), (0, 0, [3])], [[0, "L3 O1 Level"]])
test("append", ["append 3", "unpack 0. 0", "pack 0 0."], [(0, 0, 1, 0), (1, 1, 2, 0), (1, 0, 2, 1)], [(0, 0, [2.5]), (0, 0, [4])], [[0, 3, 0], [0, 3, 2.5]])
test("append 2", ["append 3 1", "unpack 0. 0 0", "pack 0 0 0."], [(0, 0, 1, 0), (1, 2, 2, 1), (1, 1, 2, 0), (1, 0, 2, 2)], [(0, 0, [2.5]), (0, 0, [4])], [[0, 3, 1, 0], [0, 3, 1, 2.5]])
test("news expr", ["expr ($i2 != $i3) + 0 * $i1"], [], [(0, 2, [5]), (0, 0, [1, 5]), (0, 0, [1, 6])], [[0, 0], [0, 1]])
test("float expr", ["expr ($f2 != $f3) + 0 * $i1"], [], [(0, 2, [0.1]), (0, 0, [1, 0.1]), (0, 0, [1, 0.2]), (0, 2, [3]), (0, 0, [0, 3.0])], [[0, 0], [0, 1], [0, 0]])
test("mouse", ["expr max(-100.\\, min(100.\\, 1 * (11 - $i2) / 8 * 100.))"], [], [(0, 0, [5, 3]), (0, 0, [5, 30])], [[0, 100], [0, -100]])
test("ok expr", ["expr ($i1 < 7 && $i1 != 2) || $i1 == $i3 + 0 * $i2"], [], [(0, 2, [8]), (0, 0, [8, 0.5]), (0, 0, [9, 0.5]), (0, 0, [2, 0.5]), (0, 0, [3, 0.5])], [[0, 1], [0, 0], [0, 0], [0, 1]])
test("route", ["route 0 1 2"], [], [(0, 0, [0, 0.5]), (0, 0, [2, 7]), (0, 0, [1, 3])], [[0, 0.5], [2, 7], [1, 3]])
test("coll", ["coll probe1", "i 0"], [(0, 0, 1, 0)], [(0, 0, [3, 17]), (0, 0, [3]), (0, 0, [4])], [[0, 17]])
test("rev", ["zl rev", "listfunnel 0"], [(0, 0, 1, 0)], [(0, 0, [1, 2.5])], [[0, 0, 2.5], [0, 1, 1]])
test("uzi", ["uzi 3"], [], [(0, 0, ["bang"])], [[2, 1], [0, "bang"], [2, 2], [0, "bang"], [2, 3], [0, "bang"], [1, "bang"]])
V = "vexpr ($i6 == 0) * pow(min(1.\\, max(0.\\, ($f1 - $f2) / $f3))\\, $f4) + ($i6 == 1) * log(max($f1\\, $f5) / $f5) / $f3 + ($i6 == 2) * max(0.\\, pow(10.\\, min($f1\\, 40.) / 20.) - $f2) / $f3"
test("normalize", [V], [], [(0, 1, [0.0, 4.0, 0.001, -12.0]), (0, 2, [2000.0, 8.517193, 1.999, 24.0]), (0, 3, [0.3333333333, 1.0, 1.0, 1.0]), (0, 4, [1.0, 4.0, 1.0, 1.0]), (0, 5, [0, 1, 2, 0]), (0, 0, [250.0, 20000.0, 6.0206, 0])], [[0, 0.5, 1.0, 1.0, 0.5]])
test("curve", ["expr 3 + (1. - abs($i3 - (1. - exp(-($f2 * 0.09 + 0.002 * (($f2 >= 0) * 2 - 1)) * $i1 / 24.)) / (1. - exp(-($f2 * 0.09 + 0.002 * (($f2 >= 0) * 2 - 1)))))) * 16"], [], [(0, 2, [1]), (0, 1, [0.0]), (0, 0, [24]), (0, 0, [12]), (0, 2, [0]), (0, 0, [24])], [[0, 19], [0, 11.004], [0, 3]])

boxes, lines, plan = [], [], []
def box(i, text, x, y, cls="newobj", **kw): boxes.append({"box": dict({"id": i, "maxclass": cls, "text": text, "patching_rect": [x, y, 200, 22]}, **kw)})
def cord(a, o, b, i): lines.append({"patchline": {"source": [a, o], "destination": [b, i]}})
atom = lambda a: '"%s"' % a if isinstance(a, str) and " " in a else str(a)
box("js", 'js probe.js "%s"' % out, 20, 60); box("lb", "loadbang", 20, 20); cord("lb", 0, "js", 0)
for k, (name, objs, cords, sends, want) in enumerate(T):
    for j, t in enumerate(objs): box("o%d_%d" % (k, j), t, 300 + k * 250, 200 + j * 40)
    for a, o, b, i in cords: cord("o%d_%d" % (k, a), o, "o%d_%d" % (k, b), i)
    for o in range(1 + max([w[0] for w in want] + [0])):
        box("r%d_%d" % (k, o), "prepend %d %d" % (k, o), 300 + k * 250, 600 + o * 30); cord("o%d_%d" % (k, len(objs) - 1), o, "r%d_%d" % (k, o), 0); cord("r%d_%d" % (k, o), 0, "js", 0)
    for j, (o, i, a) in enumerate(sends): box("m%d_%d" % (k, j), " ".join(map(atom, a)), 300 + k * 250, 20 + j * 25, "message", varname="m%d_%d" % (k, j)); cord("m%d_%d" % (k, j), 0, "o%d_%d" % (k, o), i)
    plan.append([name, len(sends), want])
(out / "probe.maxpat").write_text(json.dumps({"patcher": {"fileversion": 1, "rect": [80, 80, 500, 300], "boxes": boxes, "lines": lines}}))
(out / "probe.js").write_text("""outlets = 0; var T = %s, got = [];
var task = new Task(run, this);
function bang() { task.schedule(1000); }
function list() { var a = arrayfromargs(arguments); got[a[0]].push(a.slice(1)); }
function same(a, b) {
    if (a.length != b.length) return false;
    for (var i = 0; i < a.length; i++) if (typeof b[i] == "number" ? !(Math.abs(a[i] - b[i]) < 1e-4) : String(a[i]) != b[i]) return false;
    return true;
}
function run() {
    var f = new File(jsarguments[1] + "/probe.txt", "write", "TEXT"); f.eof = 0;
    for (var t = 0; t < T.length; t++) {
        got[t] = [];
        for (var i = 0; i < T[t][1]; i++) this.patcher.getnamed("m" + t + "_" + i).message("bang");
        var g = got[t], w = T[t][2], ok = g.length == w.length;
        for (i = 0; ok && i < g.length; i++) ok = same(g[i], w[i]);
        f.writeline((ok ? "ok     " : "WRONG  ") + T[t][0] + ": " + JSON.stringify(g) + (ok ? "" : "  wanted " + JSON.stringify(w)));
    }
    f.writeline("done"); f.close(); messnamed("max", "quit");
}
""" % json.dumps(plan))
print("wrote", len(T), "tests to", out)
