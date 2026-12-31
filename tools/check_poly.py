#!/usr/bin/env python3
"""Runs the device POLY.amxd in the simulation of maxsim.py, with its voices as C++ (genexpr.py, poly_host.cpp) behind it: that every control
arrives, the notes and their voices, the LFO panel, the presets, the file itself, and the sound at the end.
Usage: python3 tools/check_poly.py [out.wav]   (from the repository root). With a name it also writes what the last test played."""
import array, json, math, os, re, struct, subprocess, sys, tempfile, wave
sys.path[:0] = ["tools", "m4l"]
import genexpr, poly_spec as S
from maxsim import Device, LIVE, load
FILE = "m4l/POLY.amxd"

# ---- the file: made from these sources, and a frozen device as Live writes them
raw = open(FILE, "rb").read()
with tempfile.TemporaryDirectory() as t:
    subprocess.check_call([sys.executable, "m4l/make_poly.py", t + "/p.amxd"], stdout=subprocess.DEVNULL); assert open(t + "/p.amxd", "rb").read() == raw, "POLY.amxd is out of date: run m4l/make_poly.py"
assert raw[:12] == b"ampf\x04\0\0\0iiii" and raw[12:20] == b"meta\x04\0\0\0" and raw[24:28] == b"ptch" and struct.unpack("<I", raw[28:32])[0] == len(raw) - 32
body = raw[32:]; tag, first, zero, at = struct.unpack(">4sIII", body[:16]); assert (tag, first, zero) == (b"mx@c", 16, 0)
def chunks(b):
    while b: n = struct.unpack(">I", b[4:8])[0]; yield b[:4], b[8:n]; b = b[n:]
(name, dirs), = chunks(body[at:]); assert name == b"dlst"; files = {}; end = 16
for name, d in chunks(dirs):
    d = dict(chunks(d)); assert name == b"dire" and list(d) == [b"type", b"fnam", b"sz32", b"of32", b"vers", b"flag", b"mdat"]
    size, off = [struct.unpack(">I", d[k])[0] for k in (b"sz32", b"of32")]; assert off == end; end += size
    files[d[b"fnam"].rstrip(b"\0").decode()] = json.loads(body[off:off + size].rstrip(b"\0"))["patcher"]
assert end == at and list(files) == ["POLY.amxd", "poly-voice-%s.maxpat" % S.VERSION.replace(".", "")], list(files)
P = files["POLY.amxd"]; VOICE = files[list(files)[1]]; texts = [b["box"].get("text", "") for b in P["boxes"]]
assert "poly~ %s 8 up 4" % list(files)[1][:-7] in texts and P["dependency_cache"][0]["name"] == list(files)[1]
assert not [t for t in texts if re.search(r"\de-\d", t)], "expr cannot read 5e-05"
assert not any("vst" in t.lower() or "MONO" in t or "mono" in t.lower().replace("p_mono", "") for t in texts), [t for t in texts if "mono" in t.lower() or "vst" in t.lower()]
for p in (P, VOICE):                            # every cord goes from an outlet that is there to an inlet that is there
    box = {b["box"]["id"]: b["box"] for b in p["boxes"]}; assert len(box) == len(p["boxes"])
    for l in p["lines"]:
        (a, o), (b, i) = l["patchline"]["source"], l["patchline"]["destination"]; assert o < box[a]["numoutlets"] and i < box[b]["numinlets"], (box[a].get("text"), o, box[b].get("text"), i)
longnames = [b["box"]["saved_attribute_attributes"]["valueof"]["parameter_longname"] for b in P["boxes"] if "valueof" in b["box"].get("saved_attribute_attributes", {})]
assert len(set(longnames)) == len(longnames)
gen = next(b["box"] for b in VOICE["boxes"] if b["box"].get("text", "").startswith("gen~")); code = next(b["box"]["code"] for b in gen["patcher"]["boxes"] if "code" in b["box"])
G = genexpr.Translator(code.replace("\r\n", "\n")); hpp = G.run("PolyVoice")
print("the file: %d objects, %d controls, one voice of %d lines" % (len(P["boxes"]), len(longnames), code.count("\n")))

# ---- the controls
class Poly(Device):
    log = None                                  # set: everything also goes here, with its time, for the sound
    def take(self):
        """what went to the voices since the last call: [(voice, 0 = all, or "poke", name or place, value)]"""
        r = []
        for k, m in self.voices:
            if k == "poly" and m[0] == "target": self.to = int(m[1]); continue
            who = "poke" if k == "poke" else 0 if k == "all" else self.to
            r.append((who, m[0], m[1] if len(m) > 1 else None)); assert k == "poke" or m[0] == "wake" or m[0] in G.params, m
        self.voices.clear()
        for who, n, v in r:
            if who == "poke": self.buf[int(n)] = v
            elif who == 0: self.par[n] = v
        if self.log is not None: self.log += [(self.clock, who or "all", n, v or 0) for who, n, v in r]
        return r
    def midi(self, *b): self.out(self.find("midiparse")[0], 7, ["midievent"] + list(b)); return self.take()
    def notes(self, *b): return [q for q in self.midi(*b) if q[0] != "poke"]
def new(stored=None):
    d = Poly(P, stored); d.buf = {}; d.par = {}; d.start(); d.take(); return d
d = new(); PAR = {n for n in G.params if not n.startswith("p_")}
assert set(d.par) - {"p_gate"} == PAR, set(d.par) ^ PAR
start = S.buffer_start(); assert all(abs(d.buf.get(k, 0) - v) < 1e-5 for k, v in enumerate(start)), [k for k, v in enumerate(start) if abs(d.buf.get(k, 0) - v) > 1e-5]
assert S.TIME + 4 <= S.PRESSURE and S.PRESSURE + 128 <= S.BUFFER_SIZE and S.RATIOS_AT + 21 <= S.CHANNELS and S.CHANNELS + 64 <= S.NOTES and S.NOTES + 16 <= S.TIME
moved = {}
for n, i in d.name.items():
    if d.box[i]["maxclass"] not in LIVE or not d.box[i].get("parameter_enable"): continue
    v = d.box[i]["saved_attribute_attributes"]["valueof"]; hi = len(v["parameter_enum"]) - 1 if "parameter_enum" in v else v["parameter_mmax"]
    lo = 0 if "parameter_enum" in v else v["parameter_mmin"]
    before = dict(d.par), dict(d.buf); d.set(n, hi if d.value(n) != hi else lo); d.take(); moved[n] = [k for a, b in zip(before, (d.par, d.buf)) for k in b if a.get(k) != b[k]]
deaf = [n for n, k in moved.items() if not k and not re.search(r"Open|Tab$|LFO (Grid|Snap)|Preset Slot|Scale Key|Play Mode|Poly Voices|Glide Mode|Filter Model|Filter Type|Filter$", n)]; assert not deaf, deaf
assert all(len(k) == 1 or n == "Scale Key" and set(k) == {"snapmask", "snapmask_2"} for n, k in moved.items() if k), moved      # the key counts for both filters
moved.pop("Scale Key"); went = sorted(str(q) for k in moved.values() for q in k); assert set(went) >= PAR and len(set(went)) == len(went), (PAR - set(went), [q for q in went if went.count(q) > 1])
d = new(); d.set("Cutoff Hz", 440.0); d.set("Osc Level dB", -6.0); d.set("O2 Level dB", -60.0); d.set("Unison Voices", 6); d.set("Unison Rate", 0); d.set("Scale Key", 2); d.set("F1 Scale", 1); d.take()
assert abs(2 ** d.par["cutoff"] - 440) < 1e-6 and abs(d.par["lev1"] - 10 ** -.3) < 1e-9 and d.par["lev2"] == 0 and d.par["uvoices"] == 8 and d.par["urate"] == 1
rows = [b["box"] for b in P["boxes"] if b["box"].get("varname") == "F1 Scale"][0]["saved_attribute_attributes"]["valueof"]["parameter_enum"]
bits = int(d.par["snapmask"]); print("the controls: %d move one thing each; D %s is %s" % (sum(map(bool, moved.values())), rows[1], bin(bits))); assert bits >> 2 & 1

# ---- the notes
def on(d, k, v=100, ch=0): return d.notes(0x90 | ch, k, v)
def off(d, k, ch=0): return d.notes(0x80 | ch, k, 0)
def played(r): v = {a: b for _, a, b in r if a != "wake"}; assert len({q[0] for q in r}) == 1 and r[0][1] == "wake" and (r[-1][1] in ("p_trig", "p_glide")), r; return r[0][0], v
d = new(); seen = []
for k in range(8): v, p = played(on(d, 60 + k)); seen.append(v); assert (p["p_note"], p["p_slot"], p["p_mono"], p["p_gate"]) == (60 + k, v, 0, 1)
assert seen == list(range(1, 9))
assert played(on(d, 80))[0] == 1, "the oldest is stolen"
assert off(d, 60) == [], "its key means nothing any more"
assert off(d, 63) == [(4, "p_gate", 0)] and off(d, 62) == [(3, "p_gate", 0)]
assert played(on(d, 90))[0] == 3 and played(on(d, 91))[0] == 4 and played(on(d, 61))[0] == 2, "a free one, the oldest first; and the voice that has the key"
assert d.notes(0x90, 61, 0) == [(2, "p_gate", 0)], "velocity 0"
d = new(); d.set("Poly Voices", 1); assert (0, "p_gate", 0) in d.take(); assert [played(on(d, 60 + k))[0] for k in range(5)] == [1, 2, 3, 1, 2]
for k in range(5): off(d, 60 + k)
assert [d.buf[S.NOTES + 8 + k] for k in range(8)] == [0] * 8
a, b = played(on(d, 60, ch=1)), played(on(d, 60, ch=2)); assert a[0] != b[0] and (a[1]["p_ch"], b[1]["p_ch"]) == (1, 2) and off(d, 60, 2) == [(b[0], "p_gate", 0)], "MPE: the same key on two channels"
d.midi(0xE2, 0, 0x60); d.midi(0xE0, 0, 0x7F); d.midi(0xD2, 127); d.midi(0xB2, 74, 127); assert d.buf[S.CHANNELS + 8] == 24 and abs(d.buf[S.CHANNELS] - 1.97) < .01 and d.buf[S.CHANNELS + 10] == 1 and d.buf[S.CHANNELS + 11] == 1
# where a glide starts
d = new(); assert played(on(d, 60))[1]["p_from"] == -1 and played(on(d, 64))[1]["p_from"] == 60; off(d, 60); off(d, 64); assert played(on(d, 67))[1]["p_from"] == -1
off(d, 67); d.set("Glide Mode", 1); d.take(); assert played(on(d, 50))[1]["p_from"] == 67
# one voice: legato and retrig, and back to a key that is still down
d = new(); d.set("Play Mode", 0); d.take(); v, p = played(on(d, 60)); assert v == 1 and p["p_mono"] == 1 and "p_trig" in p and p["p_from"] == -1
v, p = played(on(d, 64)); assert v == 1 and "p_trig" not in p and p["p_note"] == 64 and "p_glide" in p
played(on(d, 67)); assert off(d, 64) == []; v, p = played(off(d, 67)); assert p["p_note"] == 60 and "p_glide" in p and off(d, 60) == [(1, "p_gate", 0)]
d.set("Play Mode", 1); d.take(); on(d, 60); v, p = played(on(d, 64)); assert v == 1 and "p_trig" in p and p["p_from"] == 999; assert played(off(d, 64))[1]["p_note"] == 60 and off(d, 60) == [(1, "p_gate", 0)]
d.set("Ignore Note Off", 1); d.take(); on(d, 60); on(d, 64); assert off(d, 64) == [] and off(d, 60) == []
d.set("Play Mode", 2); d.take(); on(d, 60); assert off(d, 60) == [] and d.buf[S.NOTES + 8] == 0
d.set("Ignore Note Off", 0); d.take(); on(d, 61); assert d.midi(0xB0, 123, 0)[0] == (0, "p_gate", 0) and played(on(d, 62))[1]["p_from"] == -1
# the song's place
d.transport = (960, 1, 90); on(d, 60); assert abs(d.buf[S.TIME] - (2 - .003 * 1.5)) < 1e-9 and d.buf[S.TIME + 2] == 90
d.transport = (960, 0, 90); d.out(d.find("clocker")[0], 0, [2000.0]); d.take(); assert abs(d.buf[S.TIME] - 3) < 1e-9 and d.buf[S.TIME + 1] == 2
print("the notes: voices, stealing, MPE, glide, legato, retrig, 1-shot, the song's place")

# ---- the LFO panel: drawing, shapes, tabs, turning; and what the set keeps
def pts(d, l): return [d.buf[(l - 1) * 32 + k] for k in range(32)]
def draw(d, p): d.S[d.name["LFO Editor"]]["p"] = sorted(p); d.out(d.name["LFO Editor"], 3, "bang"); d.flush(); d.take()
TRI = [S.pack(0, 0, 0), S.pack(384, 100, 0), S.pack(768, 0, 0)] + [0] * 29
d = new(); assert all(pts(d, l) == TRI for l in range(1, 9))
d.set("LFO Tab", 2); d.flush(); draw(d, [[0, 1, 0], [4, .25, -.5], [16, 0, 1]]); W = [S.pack(0, 100, 0), S.pack(192, 25, -5), S.pack(768, 0, 10)] + [0] * 29; assert pts(d, 3) == W and pts(d, 1) == TRI
d.out(d.name["LFO Turn Right"], 0, "bang"); d.flush(); d.take(); assert pts(d, 3) != W; d.out(d.name["LFO Turn Left"], 0, "bang"); d.flush(); d.take(); assert pts(d, 3) == W
menu = [i for i, b in d.box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "SHAPES"][0]; shapes = set()
for k in range(1, " ".join(d.box[menu]["items"]).count(",") + 1): d.out(menu, 0, [k]); d.flush(); d.take(); shapes.add(tuple(pts(d, 3)))
assert len(shapes) == 34
# the arrows beside the menu: around all of them, from the one that the LFO has; a drawn one goes on from the last. The menu has its name
arrow = [sorted([b["presentation_rect"][0], i] for i, b in d.box.items() if b["maxclass"] == "live.text" and b.get("text") == t and b.get("presentation") and abs(b["presentation_rect"][2] - 15) < .1 and b["presentation_rect"][3] == 16)[-1][1] for t in "◀▶"]
def step(k): d.out(arrow[k], 0, "bang"); d.flush(); d.take(); return tuple(pts(d, 3))
def named(): return d.S[menu]["log"][-1][-1]
order = []
for k in range(1, 35): d.out(menu, 0, [k]); d.flush(); d.take(); order.append(tuple(pts(d, 3))); assert named() == k
assert step(1) == order[0] and named() == 1 and step(1) == order[1] and step(0) == order[0] and step(0) == order[33] and named() == 34 and [step(1) for _ in order] == order
other = pts(d, 1); draw(d, [[0, 1, 0], [3, .1, 0], [16, 0, 0]]); assert named() == 0 and step(1) == order[0] and pts(d, 1) == other
d.set("LFO Tab", 0); d.flush(); assert named() == 1 + order.index(tuple(TRI)); d.out(arrow[1], 0, "bang"); d.flush(); d.take(); assert tuple(pts(d, 1)) == order[(order.index(tuple(TRI)) + 1) % 34] and tuple(pts(d, 3)) == order[0]
d.buf.update({k: v for k, v in enumerate(TRI)}); d.out(arrow[0], 0, "bang"); d.flush(); d.take(); assert pts(d, 1) == TRI; d.set("LFO Tab", 2); d.flush()
draw(d, [[0, 1, 0], [4, .25, -.5], [16, 0, 1]])

# ---- presets: save, recall, program change on the MIDI thread, and the set that is opened again
d.set("Wave", 5); d.set("Mod 2 From", 4); d.set("Mod 2 To", 4); d.set("Mod 2 Amount", 33); d.set("L3 Rate", 20); d.set("L3 To", 1); d.set("L3 Depth", 7.0); d.set("L4 To", 30); d.set("Filter 1", 4); d.set("Filter 2", 7); d.set("F2 Cutoff Hz", 555.0); d.set("Filter Routing", 1); d.set("Cutoff Hz", 333.0); d.set("Play Mode", 0); d.flush(); d.take()
bang = lambda n: [i for i, b in d.box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == n][0]
sound = dict(d.par), {k: v for k, v in d.buf.items() if k < S.RATES_AT}
d.out(bang("SAVE"), 0, [7]); d.flush(); d.take(); assert d.coll["---polypresets"][7][0] == "Juno-60 Square - Prophet-5 LP", d.coll["---polypresets"][7][:3]
def recall(d, n): pm = d.name.get("x") or next(i for i, b in d.box.items() if b["maxclass"] == "umenu" and b.get("items") == []); d.out(pm, 0, [n - 1]); d.flush(); d.take()
recall(d, 1); assert d.par["oscwave"] == 0 and pts(d, 3) == TRI and d.value("Play Mode") == 2 and d.value("Cutoff Hz") == 1000
def same(): return all(abs(d.par[k] - v) < 1e-9 for k, v in sound[0].items()) and all(abs(d.buf[k] - v) < 1e-9 for k, v in sound[1].items())
recall(d, 7); assert same() and d.value("Play Mode") == 0
recall(d, 1); n = len(d.Q)
for b in (0xC0, 6): d.out(d.find("midiin")[0], 0, [b])
d.take(); assert same() and d.value("Wave") == 0, "the voices have it at once, the panel not yet"; d.midi(0x90, 60, 100); assert d.take() == []
d.flush(); d.take(); assert same() and d.value("Wave") == 5 and d.value("L3 Rate") == 20 and d.value("Preset Slot") == 7
keep = {}
for i, b in d.box.items():
    v = b.get("saved_attribute_attributes", {}).get("valueof")
    if v and "v" in d.S.get(i, {}): keep[v["parameter_longname"]] = d.S[i]["v"]
e = new(keep); assert all(abs(e.par[k] - v) < 1e-9 for k, v in sound[0].items()) and pts(e, 3) == W and e.coll["---polypresets"][7] == d.coll["---polypresets"][7]
d = e; recall(d, 1); recall(d, 7); assert same()
enum = lambda n: d.box[d.name[n]]["saved_attribute_attributes"]["valueof"]["parameter_enum"]
names, olds, last = enum("Filter 1"), enum("Filter Type"), enum("Filter"); assert names == enum("Filter 2")
assert len(names) == 24 and names[0] == "None" and [n[-2:] for n in names[1:16]] == ["LP"] * 5 + ["BP"] * 5 + ["HP"] * 5 and sorted(names) == sorted(olds) == sorted(last) and names[1] == olds[0] == last[0] == "Para LP"
e = new(); assert names[e.value("Filter 1")] == "Para LP" and names[e.value("Filter 2")] == "None" and e.par["ftype"] == 0 and e.par["ftype_2"] == 23 and e.par["froute"] == 0
for f, q in (("Filter 1", "ftype"), ("Filter 2", "ftype_2")):
    for k, n in enumerate(names): d.set(f, k); d.take(); assert olds[int(d.par[q])] == n, "the voice plays what the menu says"
def was(now, **c):
    d.set("Filter 1", 1)
    for n, v in c.items(): d.set(n.replace("_", " "), v)
    d.flush(); d.take(); assert names[d.value("Filter 1")] == now and d.value("Filter Type") == d.value("Filter Model") == d.value("Filter") == 0 and olds[int(d.par["ftype"])] == now, (now, d.value("Filter 1"))
was("Minimoog HP", Filter_Type=2, Filter_Model=4); was("Minimoog HP", Filter_Model=4, Filter_Type=2); was("Juno LP", Filter_Model=1); was("Para BP", Filter_Type=1)      # sounds of 1.1.0
for k, n in enumerate(olds): was(n, Filter_Type=k)          # of 1.1.1 to 1.3.1
for k, n in enumerate(last): was(n, Filter=k)               # and of 1.4.0 to 1.5.1
for c, k, n in (("Filter Type", 5, "Juno HP"), ("Filter Type", 0, "Para LP"), ("Filter Type", 21, "Distressor"), ("Filter", 23, "None"), ("Filter", 3, "Prophet-5 LP")):
    old = {q: v for q, v in keep.items() if q not in ("Filter 1", "Filter 2")}; old[c] = k; e = new(old); e.flush(); e.take(); assert names[e.value("Filter 1")] == n and e.value(c) == 0 and olds[int(e.par["ftype"])] == n and names[e.value("Filter 2")] == "None", "an older set"
d.set("Filter Type", 7); d.set("Filter Type", 0); d.set("Filter 1", 20); d.flush(); d.take(); assert d.value("Filter 1") == 20, "another preset right after an old one"
d.set("F2 Scale", 0); d.set("F1 Scale", 2); d.take(); assert d.par["snapmask_2"] == 0 and d.par["snapmask"] != 0; d.set("F1 Scale", 0); d.set("F2 Scale", 2); d.take(); assert d.par["snapmask"] == 0 and d.par["snapmask_2"] != 0
# the two tabs: each knob is there on its own tab only, at the same place, with its band
def at(n): return d.at[n][0]
for t, here, away in ((1, "F2 Cutoff Hz", "Cutoff Hz"), (0, "Cutoff Hz", "F2 Cutoff Hz")):
    d.set("Filter Tab", t); d.flush(); assert at(here) < 1000 < at(away) and at("Pie " + here) < 1000 < at("Pie " + away) and at("Cover " + here) < 1000, t
print("the LFO panel and the presets: save, recall, program change, set opened again")

# ---- the coloured bands on the knobs: what the voices write in the buffer~ is drawn from the knob's own place to there, in the colour of what moves it
d = new(); at = S.METERS_AT; names = [m[0] for m in S.METERS]; metro = d.find("qmetro 40")[0]; count = [0]; send0 = d._send
def counted(i, n, m): count[0] += 1; send0(i, n, m)
d._send = counted
def tick(): count[0] = 0; d.out(metro, 0, "bang"); return count[0]
def band(n): return d.S.get(d.name["Pie " + n], {}).get("v"), d.S.get(d.name["Cover " + n], {}).get("v"), d.box[d.name["Pie " + n]]["needlecolor"]
def colour(k): return [float(q) for q in d.box[d.W[(d.find("sel 0 1 2 3 4 5 6 7 8 9 10 11 12")[0], k)][0][0]]["text"].split()[1:]]
assert tick() < 9, "nothing sounds: hardly any work"; assert len({tuple(colour(k)) for k in range(13)}) == 5
assert not d.take(), "looking sends nothing to the voices"
mods = dict(zip(names, range(len(names)))); d.peek = {at + 2 + k: 100 for k in mods.values()}; d.peek[at + 1] = 1
for k, n in enumerate(names):                    # each one by itself, above and below its setting
    _, _, lo, hi, ex = S.METERS[k][:5]; own = int(max(0, (d.value(n) - lo) / (hi - lo)) ** (1 / ex) * 99 + .5)
    for place, hue in ((99, 1 + k % 12), (0, 0), (own, 3)):
        d.peek[at + 2 + k] = place + 128 * hue; tick(); pie, cover, c = band(n); assert pie == max(place, own) and c == colour(hue), (n, own, place, pie, c)
        assert abs(cover - (min(place, own) * 3000 / 99 * (1 - .1 / 310) + 50.5)) <= 1.01, (n, cover)
        assert all(q == n or band(q)[2][3] == 0 for q in names), n
    d.peek[at + 2 + k] = 100; tick(); assert band(n)[2] == [0, 0, 0, 0], n
d.peek[at + 2] = 50 + 128; tick(); assert band("Tune")[2][3] == 1; busy = tick(); assert busy < 700, busy
d.peek[at + 2] = 100; d.peek[at + 1] = 0; tick(); assert band("Tune")[2][3] == 0 and tick() < 9, "after the last note the bands go"; assert not d.take()
print("the bands: %d knobs, each in its colour and place" % len(names))

# ---- the sound: a chord, stolen voices, a mono line, all through the device
ends = []                                       # the buffer~ after the last play()
def play(events, seconds, controls={}):
    with tempfile.TemporaryDirectory() as t:
        open(t + "/poly_voice.hpp", "w").write(hpp); open(t + "/zero", "wb").write(bytes(4 * S.BUFFER_SIZE))
        exe = "/tmp/poly_host_%d" % os.getpid()
        if not os.path.exists(exe): subprocess.check_call(["g++", "-std=c++17", "-O2", "-w", "-I", t, "-DBUFFER_SIZE=%d" % S.BUFFER_SIZE, "tools/poly_host.cpp", "-o", exe])
        d = Poly(P); d.buf = {}; d.par = {}; d.log = []; d.clock = 0; d.start(); d.take()
        for n, v in controls.items(): d.set(n, v)
        d.flush(); d.take()
        for tm, *b in sorted(events): d.clock = tm; d.midi(*b)
        text = "".join("%.6f %s %s %.9g\n" % q for q in d.log) + "end %g\n" % seconds
        r = subprocess.run([exe, t + "/zero", t + "/end"], input=text.encode(), capture_output=True); assert r.returncode == 0, r.stderr
        ends[:] = struct.unpack("<%df" % S.BUFFER_SIZE, open(t + "/end", "rb").read())
        a = array.array("f"); a.frombytes(r.stdout); return a[::2], a[1::2], [int(q) for q in r.stderr.split()]
def level(x, hz, a, b):
    a, b = int(a * 48000), int(b * 48000); c = s = 0
    for i in range(a, b): w = .5 - .5 * math.cos(2 * math.pi * (i - a) / (b - a)); c += w * x[i] * math.cos(2 * math.pi * hz * i / 48000); s += w * x[i] * math.sin(2 * math.pi * hz * i / 48000)
    return 4 * math.hypot(c, s) / (b - a)
hz = lambda k: 440 * 2 ** ((k - 69) / 12); peak = lambda x: max(map(abs, x))
L, R, busy = play([(.1, 0x90, 48, 100), (.1, 0x90, 55, 100), (.1, 0x90, 64, 100), (1.1, 0x80, 48, 0), (1.1, 0x80, 55, 0), (1.1, 0x80, 64, 0)], 3.2)
assert busy[0] == 8 and busy[-1] == 0, busy
ch = [level(L, hz(k), .4, 1) for k in (48, 55, 64)]; assert min(ch) > .05 and level(L, hz(50), .4, 1) < .003, ch
assert peak(L[:4700]) == 0 and peak(L[int(1.5 * 48000):]) < 1e-6 and max(peak(L), peak(R)) < 1.4, peak(L); print("a chord: %s, peak %.2f, voices running each second %s" % (" ".join("%.2f" % q for q in ch), peak(L), busy))
# the bands with real voices, that go to sleep after their note
modded = {"L1 Depth": 50.0}; notes = [(.1, 0x90, 60, 100), (.15, 0x90, 64, 100), (.6, 0x80, 64, 0), (.8, 0x80, 60, 0)]; lit = lambda: {names[k]: int(ends[at + 2 + k]) // 128 for k in range(len(names)) if ends[at + 2 + k] != 100}
play(notes, .5, modded); assert ends[at + 1] == 1 and lit() == {"Cutoff Hz": 1}, (ends[at:at + 2], lit())
play(notes, 2, modded); assert ends[at] == 0 and ends[at + 1] == 0 and lit() == {}, (ends[at:at + 2], lit()); print("the bands with real notes: LFO 1 on the cutoff, and none after them")
# the second filter through the device: a low pass after the first takes the octaves above away
chord = [(.1, 0x90, 48, 100)]; open_ = play(chord, 1, {"Cutoff Hz": 20000.0, "Filter Env Amount": 0.0})[0]; shut = play(chord, 1, {"Cutoff Hz": 20000.0, "Filter Env Amount": 0.0, "Filter 2": 3, "F2 Cutoff Hz": 200.0, "F2 Env Amount": 0.0, "F2 Resonance": 0})[0]
was_ = [level(q, hz(48) * k, .4, 1) for q in (open_, shut) for k in (1, 8)]
assert level(open_, hz(48) * 8, .4, 1) > 20 * level(shut, hz(48) * 8, .4, 1) and level(shut, hz(48), .4, 1) > .3 * level(open_, hz(48), .4, 1) > .01, was_; print("the second filter: heard")
L, R, busy = play([(.1, 0x90, 60, 100), (.5, 0x90, 67, 100), (.9, 0x80, 67, 0), (1.3, 0x80, 60, 0)], 1.8, {"Play Mode": 0, "Wave": 11})
assert [max((level(L, hz(k), *t), k) for k in range(55, 72))[1] for t in ((.2, .45), (.6, .85), (1, 1.25))] == [60, 67, 60]; print("legato: up and back")
ev = []; line = [(0, 45), (0, 57), (0, 60), (0, 64), (1, 43), (1, 59), (1, 62), (1, 67), (2, 41), (2, 57), (2, 60), (2, 65), (3, 40), (3, 56), (3, 62), (3, 64)]
for t, k in line: ev += [(.05 + t, 0x90, k, 95), (.95 + t, 0x80, k, 0)]
L, R, busy = play(ev, 5, {"Wave": 4, "Spread": 70, "Unison": 2, "Filter Env Amount": 40.0, "Cutoff Hz": 400.0, "Resonance": 45, "Amp Release": 500.0, "Output": -6.0}); assert all(map(math.isfinite, L)) and peak(L) < 1.5
if len(sys.argv) > 1:
    with wave.open(sys.argv[1], "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); g = .8 / max(peak(L), peak(R)); w.writeframes(array.array("h", [int(32767 * g * q) for z in zip(L, R) for q in z]).tobytes())
print("four chords with unison and spread: peak %.2f, voices %s" % (peak(L), busy)); os.remove("/tmp/poly_host_%d" % os.getpid()); print("all passed")
