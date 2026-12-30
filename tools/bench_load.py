#!/usr/bin/env python3
"""How long Max takes to load the device, and which objects cost what.

python3 tools/bench_load.py OUT_DIR A.amxd [B.amxd ...]
then, on a Mac:  open -n -a ".../Max.app" OUT_DIR/bench.maxpat     (Live has a Max.app inside: Contents/App-Resources/Max)
Max loads every patch a few times, writes OUT_DIR/results.txt (its last line is "done") and quits.
ms load: until the patch is there. stall: how long Max's main thread was busy in the 4 s after that.
"""
import json, sys
from pathlib import Path

out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
names = []
style = {}                                     # as compact as the device itself
def write(name, patcher, stall=False):
    p = {k: v for k, v in patcher.items() if k not in ("devicewidth", "latency", "is_mpe")}
    p["openinpresentation"] = 0
    (out / (name + ".maxpat")).write_text(json.dumps({"patcher": p}, ensure_ascii=False, **style), encoding="utf-8")
    names.append((name, 1 if stall else 0))
def device(path):
    d = Path(path).read_bytes()
    return json.JSONDecoder().raw_decode(d[d.index(b"{"):].decode("utf-8", "replace"))[0]["patcher"]
def only(p, keep, lines=True):
    bs = [b for b in p["boxes"] if keep(b["box"])]
    ids = {b["box"]["id"] for b in bs}
    ls = [l for l in p["lines"] if l["patchline"]["source"][0] in ids and l["patchline"]["destination"][0] in ids] if lines else []
    return dict(p, boxes=bs, lines=ls)
is_vst = lambda b: b.get("text", "").startswith("vst~")

for n, path in enumerate(sys.argv[2:]):
    style = {"separators": (",", ":")} if b"\n " not in Path(path).read_bytes()[:400] else {"indent": 1}
    p, t = device(path), "dev%d_" % n + Path(path).stem.replace(".", "_").replace("-", "_").replace(" ", "_")
    write(t, p, True)
    write(t + "_novst", only(p, lambda b: not is_vst(b)), True)
    write(t + "_novst_nolines", only(p, lambda b: not is_vst(b), False))
    if n == 0:
        write("only_vst", only(p, is_vst))
        write("only_newobj_nolines", only(p, lambda b: b["maxclass"] == "newobj" and not is_vst(b), False))
        write("only_message_nolines", only(p, lambda b: b["maxclass"] == "message", False))
        for c in ("panel", "live.comment", "dial", "live.dial", "live.numbox", "live.menu", "live.text", "lcd", "umenu"):
            write("only_" + c.replace(".", "_"), only(p, lambda b: b["maxclass"] == c, False))
        empty = dict(p, boxes=[], lines=[])
        for t_ in ("expr $i1 + 1", "prepend a", "gate 1 1", "change 0", "t b i", "zl reg", "sel 1", "i 0", "qlim 50 @defer 1", "sprintf set %d"):
            k = "x500_" + t_.split(" ")[0]
            write(k, dict(empty, boxes=[{"box": {"id": "obj-%d" % i, "maxclass": "newobj", "text": t_, "patching_rect": [20, 20 + i, 100, 22]}} for i in range(500)]))

        def grid(n, m, pre=""):                  # n objects, m cords
            return dict(empty, boxes=[{"box": {"id": "obj-%s%d" % (pre, i), "maxclass": "newobj", "text": "t l l", "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "patching_rect": [20 + i % 50 * 60, 20 + i // 50 * 30, 50, 22]}} for i in range(n)],
                        lines=[{"patchline": {"source": ["obj-%s%d" % (pre, i % n), i // n % 2], "destination": ["obj-%s%d" % (pre, (i * 7 + 1 + i // n) % n), 0]}} for i in range(m)])
        write("obj2000", grid(2000, 0)); write("obj2000_cords4000", grid(2000, 4000))
        write("sub10_obj2000_cords4000", dict(empty, boxes=[{"box": {"id": "obj-%d" % k, "maxclass": "newobj", "text": "p a%d" % k, "numinlets": 0, "numoutlets": 0, "patching_rect": [20, 20 + 30 * k, 60, 22], "patcher": grid(200, 400)}} for k in range(10)]))

(out / "bench.js").write_text("""autowatch = 0; outlets = 0;
var L = %s, REP = 3, res = [], i = 0, r = 0, obj = null, last = 0, busy = 0, worst = 0, until = 0;
var tick = new Task(run, this);
function now() { return new Date().getTime(); }
function bang() { tick.schedule(1500); }
function save(end) {
    var f = new File(jsarguments[1] + "/results.txt", "write", "TEXT"); f.eof = 0;
    for (var k in res) f.writeline(res[k]);
    if (end) f.writeline("done");
    f.close();
}
function run() {
    if (i >= L.length) { save(1); messnamed("max", "quit"); return; }
    var t = now();
    obj = this.patcher.newdefault(300, 50, L[i][0]);
    t = now() - t; res.push(L[i][0] + " load " + t);
    busy = worst = 0; last = now(); until = last + (L[i][1] ? 4000 : 50);
    tick.cancel(); watch.schedule(5);
}
var watch = new Task(look, this);
function look() {
    var n = now(), gap = n - last - 5; last = n;
    if (gap > 10) { busy += gap; if (gap > worst) worst = gap; }
    if (n < until) { watch.schedule(5); return; }
    if (L[i][1]) res[res.length - 1] += " stall " + busy + " longest " + worst;
    this.patcher.remove(obj); save(0);
    if (++r >= REP) { r = 0; i++; }
    tick.schedule(200);
}
""" % json.dumps(names))
box = lambda i, c, t, y: {"box": {"id": "obj-%d" % i, "maxclass": c, "text": t, "patching_rect": [20, y, 300, 22]}}
(out / "bench.maxpat").write_text(json.dumps({"patcher": {"fileversion": 1, "rect": [80, 80, 500, 300],
    "boxes": [box(1, "newobj", "loadbang", 20), box(2, "newobj", 'js bench.js "%s"' % out, 60)],
    "lines": [{"patchline": {"source": ["obj-1", 0], "destination": ["obj-2", 0]}}]}}))
print("wrote", len(names), "patches to", out)
