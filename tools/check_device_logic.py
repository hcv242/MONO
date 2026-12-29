#!/usr/bin/env python3
"""Runs the device in the simulation of maxsim.py:
  * presets: saved and restored; the ones saved with 1.6.0 to 1.9.0 are taken over
  * the file of the SFZ wave: chosen, sent, kept with the set and the presets, and what the plugin says about it
  * the ENV / MOD / LFO buttons: open panels sit side by side without gaps, closed ones are out of sight, the width fits
  * the tabs of OSC, FILTER, ENVELOPES and LFO, and the Plaits knobs: what belongs in view is there, and nothing lies over it
Usage: python3 tools/check_device_logic.py   (from the repository root; exits 1 on a problem)"""
import itertools, json, re, subprocess, sys
from maxsim import Device, LIVE, atoms, load, plugin_params
P = load(); bad = []; new = Device(P).start(); new.take(); box = new.box

# ---- presets of 1.6.0 to 1.8.0: 32 of them, in the order of that time (its device is in the repository's history; the names are repeated here)
src = open("m4l/make_amxd.py").read(); a = src.index("V3_ORDER = ["); env = {}
exec(src[a:src.index("_found = {}", a)], env)
OLD, V3, NEW = env["OLD_ORDER"], env["V3_ORDER"], env["PRESET_ORDER"]
assert len(OLD) == 115 and len(V3) == 91
lim = {}
for b in box.values():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {})
    if b.get("varname") in NEW: lim[b["varname"]] = (0, len(v["parameter_enum"]) - 1) if "parameter_enum" in v else (v["parameter_mmin"], v["parameter_mmax"])
start = {n: new.value(n) for n in NEW}
def top(d): return [i for i, b in d.box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] not in ("SHAPES", "SAVE")][0]
DEST = ("Off", "Pitch", "Osc Level", None, "Sub Level", "Cutoff", "Resonance", "Filter Drive", "Filter Env", "Filter Decay", "Drive", "Drive Tone", "Amp Decay", "Volume", "Uni Phase", "Uni Detune",
        "Uni Blend", None, "Harmonics", "Timbre", "Morph", None, None, None, "Aux", None, None, "Glide", "Filter Key", "Filter Vel", "Mud", "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth",
        "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve", "Amp Sustain", "Amp Release", "Flt Sustain", "Flt Release", "Pit Sustain", "Pit Release", "Spread",
        None, "Osc Phase") + (None,) * 9 + ("Cutoff 2", "Resonance 2", "Flt 2 Drive", "Flt 2 Env", "Flt 2 Key", "Flt 2 Vel")
enum = lambda n: box[new.name[n]]["saved_attribute_attributes"]["valueof"]["parameter_enum"]
for ORDER, key, nv in ((V3, "Preset Data 3", 91), (OLD, "Preset Data 2", 115), (OLD, "Preset Data 2", 109)):      # the lengths there were
    data, want = [], []
    for s in range(32):
        row, w = [], dict(start)
        for k, n in enumerate(ORDER[:nv]):
            if not n: row.append(s * k % 7); continue
            if n == "Phase Reset": row.append(s % 2); w["Osc Phase"] = min(360, int(w["Osc Phase"] + 1.5)) if s % 2 else 0; continue
            lo, hi = lim[n]; v = lo + (s * 7 + k * 3) % 32 / 31 * (hi - lo)
            if isinstance(start[n], int): v = int(v)
            if ORDER is V3: w[n] = v
            elif n.endswith(" To"): v = (s * 5 + k) % 66; w[n] = enum(n).index(DEST[v] or "Off")
            elif n in ("Filter Type", "F2 Type"): v = (s * 3 + k) % 41; w[n] = 0 if v == 27 else v + (v < 27)
            else: w[n] = v
            row.append(v)
        data += ["Old%d" % (s + 1)] + row; want.append(w)
    d = Device(P, {key: data}).start(); d.flush()
    for s in (0, 5, 17, 31):
        d.out(top(d), 0, [s]); d.flush()
        for n in NEW:
            if abs(d.value(n) - want[s][n]) > 1e-6 * max(1, abs(want[s][n])): bad.append("old preset with %d values: %s is %s, not %s" % (nv, n, d.value(n), want[s][n]))
        if d.S[[i for i, b in box.items() if b["maxclass"] == "textedit"][0]]["v"] != ["Old%d" % (s + 1)]: bad.append("old preset lost its name")
for n in (1, 32, 32 * 109, 32 * 117, 32 * 100 + 5):                    # damaged: the presets stay as in a new device
    d = Device(P, {"Preset Data 2": [0] * n}).start(); d.out(top(d), 0, [3]); d.flush()
    if any(d.value(k) != start[k] for k in NEW): bad.append("a damaged list of %d items was accepted" % n)
# this version's own, saved and loaded, and before the old ones where both are there
d = Device(P, {"Preset Data 2": data}).start()
save = [i for i, b in box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "SAVE"][0]
chosen = {n: lim[n][1] if isinstance(start[n], int) else (lim[n][0] * .25 + lim[n][1] * .75) for n in NEW}
for n, v in chosen.items(): d.set(n, v)
d.flush(); d.out(save, 0, [7]); d.flush()
kept = {v["parameter_longname"]: d.S[i]["v"] for i, b in box.items() for v in [b.get("saved_attribute_attributes", {}).get("valueof")] if v and "v" in d.S.get(i, {})}
d = Device(P, kept).start(); d.out(top(d), 0, [6]); d.flush()
if any(abs(d.value(n) - chosen[n]) > 1e-6 * abs(chosen[n]) for n in NEW): bad.append("a saved preset doesn't come back")
d.out(top(d), 0, [5]); d.flush()
if any(abs(d.value(n) - want[5][n]) > 1e-6 * max(1, abs(want[5][n])) for n in NEW): bad.append("the old presets are gone after a save")
print("presets: %d values each; those of 1.6.0 to 1.9.0 are taken over" % len(NEW))

# ---- names of saved presets, and the arrows
field = [i for i, b in box.items() if b["maxclass"] == "textedit"][0]
keep_ = lambda d: {v["parameter_longname"]: d.S[i]["v"] for i, b in box.items() for v in [b.get("saved_attribute_attributes", {}).get("valueof")] if v and "v" in d.S.get(i, {})}
def name_of(d): return " ".join(map(str, d.S[field].get("v", ["Init"])))
def listed(d): return [" ".join(map(str, m[1:])) for m in d.S[top(d)]["log"] if m != "bang" and m[0] == "append"][-32:]
def named(d, slot, want, typed=None):
    if typed is not None: d.S[field]["v"] = typed.split()
    d.out(save, 0, [slot]); d.flush()
    if name_of(d) != want or listed(d)[slot - 1] != "%d %s" % (slot, want): bad.append("saved to %d as %s, in the list %s, not %s" % (slot, name_of(d), listed(d)[slot - 1], want))
d = Device(P).start(); d.flush()
W, FT = enum("Wave"), enum("Filter Type")
named(d, 1, "Moog Saw - Moog 12 LP")                                   # preset 1 is still called Init
d.set("Wave", W.index("TB-303 Saw")); d.set("Filter Type", FT.index("TB-303 LP")); d.flush()
named(d, 1, "Moog Saw - Moog 12 LP")                                   # the same place again: the name stays
named(d, 2, "TB-303 Saw - TB-303 LP")
named(d, 2, "My Bass 2", "My Bass 2"); d.set("Wave", W.index("P Kick")); d.set("Filter Type", 0); d.flush()
named(d, 2, "My Bass 2"); named(d, 3, "P Kick - No Filter"); named(d, 4, "Other", "Other"); named(d, 5, "P Kick - No Filter", "")
d.set("Wave", W.index("SFZ")); d.flush(); named(d, 6, "SFZ - No Filter"); d.dialog = "Macintosh HD:/a b/Low Bass.sfz"; d.out(d.name["SFZ Load"], 0, "bang"); d.flush(); named(d, 7, "Low Bass.sfz - No Filter")
d = Device(P, keep_(d)).start(); d.flush()
if name_of(d) != "Low Bass.sfz - No Filter": bad.append("after opening the set the name field reads " + name_of(d))
arrows = [i for i, b in box.items() if b.get("text") in ("◀", "▶") and b["presentation_rect"][1] == 47.5]
arrows.sort(key=lambda i: box[i]["presentation_rect"][0]); cur = d.name["Preset Slot"]
if len(arrows) != 2: bad.append("the presets have %d arrows" % len(arrows))
def press(k, want):
    d.out(arrows[k], 0, "bang"); d.flush()
    if d.S[cur]["v"] != want: bad.append("an arrow leads to preset %d, not %d" % (d.S[cur]["v"], want))
press(0, 6); press(0, 5); press(1, 6); d.out(top(d), 0, [31]); d.flush(); press(1, 1); press(0, 32); press(1, 1)
if name_of(d) != "Moog Saw - Moog 12 LP" or d.value("Wave") != W.index("TB-303 Saw"): bad.append("the arrow didn't load preset 1")
press(1, 2)
if name_of(d) != "My Bass 2" or d.value("Wave") != W.index("P Kick"): bad.append("the arrow didn't load preset 2: %s" % name_of(d))
named(d, 9, "P Kick - No Filter"); press(1, 10); print("preset names and arrows: checked")

# ---- the file of the SFZ wave
d = Device(P).start(); have = {}
def sent(d):
    d.flush(); n = 0
    for k, v in d.take(): have[k] = v; n += k.startswith("SFZ ")
    return n
def path():
    b = b""
    for k in range(120): v = round(have.get("SFZ %03d" % k, 0) * 65535); b += bytes((v >> 8, v & 255))
    return b.rstrip(b"\0").decode()
stat = [i for i, b in box.items() if b.get("text") == "NO FILE"][0]; name = [j for i in d.find("fromsymbol") for k, _ in d.W[i, 0] for j, _ in d.W[k, 0]][0]
said = {}; keep = Device._send
def spy(self, i, n, m):
    if i in (stat, name): said[i] = m[1:]
    keep(self, i, n, m)
Device._send = spy
def pick(d, p): d.dialog = p; d.out(d.name["SFZ Load"], 0, "bang"); return sent(d)
def check(ok, what):
    if not ok: bad.append("SFZ: " + what)
check(sent(d) == 0, "something is sent without a file")
A, B = "Macintosh HD:/Users/me/Música nova/Baixo é 1.sfz", "/b/Low Bass.sfz"
d.set("Wave", 36); sent(d)
for st, text in ((0, "NO FILE"), (2, "NOT FOUND"), (3, "NO SOUND"), (10 + 12 + 10000 + 1000000, "10 OF 12"), (10 + 12 + 12000, "12 (NO COPY)"), (10 + 12 + 12000 + 1000000, "12 LOADED")):
    d.reply["SFZ State"] = st / 2e6; check(pick(d, A) == 120 and path() == A, "the path arrives as %r" % path())
    check(" ".join(map(str, said.get(stat, []))) == text, "the plugin says %d, shown is %s" % (st, said.get(stat)))
check(said.get(name) == ["Baixo", "é", "1.sfz"], "the name shown is %s" % said.get(name))
d.set("Wave", 0); sent(d); said.clear(); pick(d, A); check(stat not in said, "the plugin is asked although the wave isn't SFZ"); d.set("Wave", 36); sent(d); check(stat in said, "the plugin isn't asked when SFZ is chosen")
d.dialog = None; d.out(d.name["SFZ Load"], 0, "bang"); check(sent(d) == 0, "a cancelled dialog sends something")
save = [i for i, b in box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "SAVE"][0]
d.out(save, 0, [3]); sent(d); pick(d, B); check(path() == B, "the second file"); d.out(save, 0, [4]); sent(d)
d.out(top(d), 0, [2]); sent(d); check(path() == A, "preset 3 has another file"); d.out(top(d), 0, [3]); sent(d); check(path() == B, "preset 4 has another file")
d.out(top(d), 0, [0]); check(sent(d) == 0 and path() == B, "a preset without a file changes it")
kept_ = {v["parameter_longname"]: d.S[i]["v"] for i, b in box.items() for v in [b.get("saved_attribute_attributes", {}).get("valueof")] if v and "v" in d.S.get(i, {})}
have.clear(); d = Device(P, kept_).start(); check(sent(d) >= 120 and path() == B, "the file isn't there after opening the set"); d.out(top(d), 0, [2]); sent(d); check(path() == A, "the file of a preset isn't there after opening the set")
check(pick(d, "/" + "x" * 300) == 0 and path() == A, "a path that is too long is sent"); check(pick(d, "/" + "é" * 119 + "x") == 120 and len(path()) == 121, "240 bytes don't fit")
print("SFZ file: checked"); Device._send = keep

# ---- the presets inside the plugin: written when the set has loaded and after a save, called by a program change with a single value
import random; random.seed(5)
from maxsim import Plugin
def panel(d):
    """what the panel stands for: every control, sent by a push to another plugin"""
    d.take(); d.out(push, 1, "bang"); q = Plugin(); q.take(d); return q.now
def far(a, b, path=True): return [k for k in b if (path or not k.startswith("SFZ ")) and k != "Song Delay" and abs(a.get(k, -9) - b[k]) > 1e-6]
d = Device(P).start(); push = [i for i, t in d.T.items() if t == ["t", "b", "b"] and len(d.W.get((i, 1), ())) > 50 and any(d.box[k].get("text", "").startswith("pattr sfzfile") for k, _ in d.W.get((i, 1), ()))]
assert len(push) == 1; push = push[0]; pl = Plugin(); pl.take(d); midi = d.find("midiin")[0]
if sorted(pl.slot) != list(range(1, 33)) or pl.writes != 1: bad.append("a new device writes %d presets" % pl.writes)
saved_ = {}
for s in (1, 2, 3, 5, 8, 13, 21, 32):
    for n in random.sample(NEW, 40): lo, hi = lim[n]; x = random.uniform(lo, hi); d.set(n, round(x) if isinstance(start[n], int) else x)
    for l in range(1, 9): d.set("L%d Rate" % l, random.randrange(8)); d.set("L%d Bipolar" % l, random.randrange(2)); d.out(d.name["LFO Turn Left"], 0, "bang"); d.set("LFO Tab", l - 1)
    if s in (5, 21): d.dialog = "/x/File %d.sfz" % s; d.out(d.name["SFZ Load"], 0, "bang")
    d.flush(); pl.take(d); w = pl.writes; d.out(save, 0, [s]); d.flush(); pl.take(d); saved_[s] = panel(d); pl.take(d)
    if pl.writes != w + 1 or pl.hold: bad.append("saving preset %d writes %d" % (s, pl.writes - w))
    if far(pl.slot[s], saved_[s]) or far(pl.now, saved_[s]): bad.append("preset %d in the plugin differs: %s" % (s, (far(pl.slot[s], saved_[s]) + far(pl.now, saved_[s]))[:4]))
def change(d, n): d.out(midi, 0, [192]); d.out(midi, 0, [n - 1])
def play(d, pl, what):
    d.flush(); pl.take(d); most = 0
    for k in range(200):                                                # one for every note: the plugin has the preset at once, for one value
        s = random.choice(list(saved_)); change(d, s); most = max(most, pl.take(d))
        if far(pl.now, saved_[s], pl.file[s]): bad.append("%s: preset %d isn't there: %s" % (what, s, far(pl.now, saved_[s], pl.file[s])[:4])); break
    if most != 1: bad.append("%s: a program change sends %d values" % (what, most))
    d.flush(); pl.take(d); now = panel(d); pl.take(d)
    if far(now, saved_[s], pl.file[s]) or d.S[d.name["Preset Slot"]]["v"] != s: bad.append("%s: the panel doesn't show preset %d: %s" % (what, s, far(now, saved_[s], pl.file[s])[:4]))
    if far(pl.now, now): bad.append("%s: the plugin differs from the panel" % what)
play(d, pl, "after saving")
k_ = keep_(d); d = Device(P, k_).start(); pl = Plugin(); pl.take(d)
if pl.writes != 1 + len(saved_): bad.append("opening the set writes %d presets, not %d" % (pl.writes, 1 + len(saved_)))
for s in saved_:
    if far(pl.slot[s], saved_[s], pl.file[s]) or (s in (5, 21)) > pl.file[s]: bad.append("after opening the set preset %d in the plugin differs: %s" % (s, far(pl.slot[s], saved_[s])[:4]))
play(d, pl, "after opening the set")
def steps(d, until):                                                    # like flush(), but stops there
    while d.Q and min(q[2] for q in d.Q) <= until:
        q = min(d.Q, key=lambda q: q[2]); d.Q.remove(q); d.now = max(d.now, q[2]); d.out(q[0], 0, q[1])
    d.now = until
all_ = [i for i in d.find("0") if any(d.T.get(k, [""])[:3] == ["gate", "2", "1"] for k, _ in d.W.get((i, 0), ()))][0]
for at in list(range(0, 3000, 97)):                                      # a program change, and a knob, while the presets are being written
    d.flush(); pl.take(d); t0 = d.now; d.out(all_, 0, [0]); steps(d, t0 + at); pl.take(d); s = random.choice(list(saved_)); change(d, s); pl.take(d)
    if far(pl.now, saved_[s], pl.file[s]): bad.append("a program change %d ms after the writing began has no effect" % at)
    d.set("Cutoff Hz", 200 + at); steps(d, d.now + 30); d.flush(); pl.take(d); now = panel(d); pl.take(d)
    if far(pl.now, now) or far(now, saved_[s], pl.file[s]) or pl.hold: bad.append("%d ms after the writing began: %s, panel %s" % (at, far(pl.now, now)[:3], far(now, saved_[s], pl.file[s])[:3]))
for l in range(1, 9):                                                   # what the pattr gives back late isn't sent again
    i = d.find("pattr lfo%ddata" % l)[0]; d.flush(); d.take(); d.out(i, 0, d.S[i]["v"]); d.flush()
    if d.take(): bad.append("LFO %d is sent again when its pattr answers" % l)
print("presets inside the plugin: checked")

# ---- PHASE: 0 reads FREE, from there on degrees + 1
d = Device(P).start(); d.flush(); r = box[d.name["Osc Phase"]]["presentation_rect"]; texts = []
lab = [i for i, b in box.items() if b["maxclass"] == "live.comment" and b.get("presentation") and abs(b["presentation_rect"][0] - (r[0] - 10)) < .1 and abs(b["presentation_rect"][1] - (r[1] + 25.2)) < .1]
def spy2(self, i, n, m):
    if i in lab: texts.append(" ".join(map(str, m[1:])))
    keep(self, i, n, m)
Device._send = spy2
for v in (0, 1, 91, 360, 0): d.set("Osc Phase", v); d.flush()
Device._send = keep
if [q for q in texts if q][-5:] != ["FREE", "0 deg", "90 deg", "359 deg", "FREE"]: bad.append("PHASE reads %s" % texts)

# ---- every control shows its own unit in Live's automation: nothing but these may be a bare number
for b in box.values():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {})
    if v.get("parameter_type") in (0, 1) and not v.get("parameter_invisible") and v.get("parameter_unitstyle") in (0, 1, None) and v["parameter_longname"] != "Preset Slot":
        bad.append("%s has no unit" % v["parameter_longname"])
longs = [b["saved_attribute_attributes"]["valueof"]["parameter_longname"] for b in box.values() if "valueof" in b.get("saved_attribute_attributes", {})]
if len(set(longs)) != len(longs): bad.append("a Live name is used twice")
if len(new.name) != sum("varname" in b for b in box.values()): bad.append("a scripting name is used twice")

# ---- the orange needles: the plugin's own numbers, its list against the device's, and nothing but the drawing changes
import os, tempfile
with tempfile.TemporaryDirectory() as t:
    open(t + "/m.cpp", "w").write('#include "%s"\n#include <cstdio>\nusing namespace mono; int main() { for (int i = 0; i < kMeterCount; ++i) { const ParamInfo& q = kParamInfo[kMeters[i].param]; const float x = kMeters[i].param == pF2Cutoff || kMeters[i].param == pCutoffHz ? 900.0f : q.min + 0.3f * (q.max - q.min); std::printf("%%s\\t%%.9g\\t%%.9g\\n", q.name, x, meterPlace(i, x)); } }' % os.path.abspath("plugins/MONO/MonoDSP.hpp"))
    subprocess.check_call([os.environ.get("CXX", "g++"), "-std=c++17", "-O0", "-w", "-c", "-o", t + "/m.o", t + "/m.cpp"]); subprocess.check_call([os.environ.get("CXX", "g++"), "-std=c++17", "-O0", "-w", "-c", "-o", t + "/d.o", "plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp"])
    pl_o = "build/pl.o" if os.path.exists("build/pl.o") else t + "/pl.o"
    if pl_o != "build/pl.o": subprocess.check_call([os.environ.get("CXX", "g++"), "-std=c++17", "-O1", "-w", "-Iplugins/MONO/eurorack", "-c", "-o", pl_o, "plugins/MONO/MonoPlaits.cpp"])
    subprocess.check_call([os.environ.get("CXX", "g++"), "-o", t + "/m", t + "/m.o", t + "/d.o", pl_o]); rows = [l.split("\t") for l in subprocess.check_output([t + "/m"], text=True).splitlines()]
s_ = src[src.index("METER_KNOBS = ["):]; exec(s_[:s_.index("METERS = {}")], env); MK = env["METER_KNOBS"]; env2 = {}
exec(src[src.index("VST_NAMES = {"):src.index("def wire_param")], env2)
for q in re.findall(r"VST_NAMES\.update\((\{[^%]*?\})\)", src): env2["VST_NAMES"].update(eval(q))
if len(MK) != len(rows): bad.append("%d needles, %d in the plugin" % (len(MK), len(rows)))
d = Device(P).start(); d.flush()
for n, (p, x, at) in zip(MK, rows):
    v = box[d.name[n]]["saved_attribute_attributes"]["valueof"]
    if env2["VST_NAMES"].get(n, n) != p: bad.append("the needle of %s is the plugin's %s" % (n, p))
    here = (float(x) - v["parameter_mmin"]) / (v["parameter_mmax"] - v["parameter_mmin"])
    if abs(max(0, here) ** (1 / v.get("parameter_exponent", 1)) - float(at)) > 1e-3: bad.append("%s is drawn at %.4f, its needle at %s" % (n, max(0, here) ** (1 / v.get("parameter_exponent", 1)), at))
own = [n for n, _ in plugin_params()]; own = own[-2:] + own[:-2]          # as the plugin lists them (MONO_LISTED_FIRST)
d.index = {n: k + 1 for k, n in enumerate(own)}
at0 = int(re.search(r"^METER_AT = (\d+)", src, re.M).group(1))
if d.index["Meter 01"] != at0 or d.index["Meter Hue 16"] != at0 + 42: bad.append("METER_AT is %d, the plugin's first meter %d" % (at0, d.index["Meter 01"]))
METRO = d.find("qmetro 40")[0]; R = 101 * 101; TOP = 43 * R - 1
def meters(d, at):
    """at: needle -> 0..99. What the plugin would answer, then one round of asking"""
    bits = [0] * 3
    for g in range(24):
        a, b = at.get(2 * g, 100), at.get(2 * g + 1, 100); d.reply["Meter %02d" % (g + 1)] = (g * R + a * 101 + b) / TOP
        if a < 100 or b < 100 or g in lately: bits[g // 8] |= 1 << g % 8
    for k in range(3): d.reply["Meters %d" % (k + 1)] = ((24 + k) * R + bits[k]) / TOP
    lately.clear(); lately.update(k // 2 for k in at); d.asked = 0; d.out(METRO, 0, "bang")
def hues(d, h):
    """h: needle -> its colour's number, the rest are orange. Eight rounds: that is all of them"""
    for k in range(16): d.reply["Meter Hue %02d" % (k + 1)] = ((27 + k) * R + sum(h.get(3 * k + q, 0) * 13 ** (2 - q) for q in range(3))) / TOP
    for k in range(8): d.out(METRO, 0, "bang")
hues(d, {}); lately = set(); d.take(); before = {n: d.S[i]["v"] for n, i in d.name.items() if "v" in d.S.get(i, {}) and not n.startswith(("Pie ", "Cover "))}
needle = lambda n: d.S.get(d.name["Meter " + MK[n]], {})
def lit(n): return needle(n).get("activeneedlecolor", [0] * 4)[3] == 1
def own_place(n):
    v = box[d.name[MK[n]]]["saved_attribute_attributes"]["valueof"]; return int(max(0, (d.value(MK[n]) - v["parameter_mmin"]) / (v["parameter_mmax"] - v["parameter_mmin"])) ** (1 / v.get("parameter_exponent", 1)) * 99 + .5)
def pie(n): return d.box[d.name["Pie " + MK[n]]]
meters(d, {}); asks = [d.asked]
for at in ({k: (k * 13) % 100 for k in range(len(MK))}, {0: 0, 15: 99}, {15: 50, 16: 7}, {}, {43: 1}):
    meters(d, at); asks.append(d.asked)
    for n in range(len(MK)):
        if lit(n) != (n in at) or (n in at and abs(needle(n)["rawfloat"][0] - at[n] / 99) > 1e-6): bad.append("needles %s: %s reads %s" % (at, MK[n], needle(n)))
if asks[0] != 5 or asks[2] > 29 or asks[3] > 10: bad.append("asks the plugin %s times" % asks)
n0 = needle(43).get("n"); meters(d, {43: 1})
if needle(43).get("n") != n0: bad.append("a needle that stands still is drawn again")
for at in ({}, {5: 30}):                                                 # knobs that are automated, with a needle on none of them and on another one
    meters(d, at)
    for k in range(400): d.set("Resonance", k * 37 % 101); d.set("Drive", k * 7 % 361 / 10); d.set("Cutoff Hz", 20 + k * 17.3)
    wrong = [MK[n] for n in range(len(MK)) if lit(n) != (n in at) or (n in at and abs(needle(n)["rawfloat"][0] - at[n] / 99) > 1e-6)]
    if wrong: bad.append("automation moves %d needles: %s" % (len(wrong), wrong[:4]))
for n in ("Resonance", "Drive", "Cutoff Hz"): d.set(n, before[n])
exec(src[src.index("def hexc("):src.index("FONT = ")], env); PAL = [env["ORANGE"]] + env["LFO_HUES"] + env["ENV_HUES"]
if len(PAL) != 13 or PAL[6] == PAL[10] or any(a == b for a, b in zip(PAL[1:9], PAL[2:9])): bad.append("LFO colours: neighbours, or the two that move the cutoff, are the same")
for h in ({n: n % 13 for n in range(len(MK))}, {n: (n * 5 + 3) % 13 for n in range(len(MK))}, {}):             # colours: of needles in view, and of ones that come later
    some = {n: 20 + n for n in range(0, len(MK), 3)}; meters(d, some); hues(d, h)
    for at in (some, {n: 50 for n in range(len(MK))}):
        meters(d, at)
        wrong = [MK[n] for n in at if abs(d.S[d.name["Pie " + MK[n]]]["v"] - max(at[n], own_place(n))) > 1e-6 or abs(d.S[d.name["Cover " + MK[n]]]["v"] - min(at[n], own_place(n))) > 1e-6 or any(abs(a - b) > 1e-3 for a, b in zip(pie(n)["needlecolor"], PAL[h.get(n, 0)][:3] + [.9])) or any(abs(a - b) > 1e-3 for c in ("activeneedlecolor", "needlecolor") for a, b in zip(needle(n)[c], PAL[h.get(n, 0)]))]
        if wrong or [n for n in range(len(MK)) if lit(n) != (n in at) or (pie(n)["needlecolor"][3] > 0) != (n in at)]: bad.append("needles in a wrong colour: %s" % wrong[:4])
    meters(d, {})
for tab, name in (("LFO Tab", "LFO_HUES"), ("Envelope Tab", "ENV_HUES")):
    for k, c in enumerate(env[name]):
        d.set(tab, k); d.flush()
        if any(abs(a - b) > 1e-3 for a, b in zip(d.box[d.name[tab]]["activebgoncolor"], c)): bad.append("%s %d has a wrong colour" % (tab, k + 1))
        if tab == "LFO Tab" and any(abs(a - b) > 1e-3 for a, b in zip(d.box[d.name["LFO Editor"]]["linecolor"], c)): bad.append("the editor of LFO %d has a wrong colour" % (k + 1))
    d.set(tab, 0)
d.flush(); d.take()
if d.take() or before != {n: d.S[i]["v"] for n, i in d.name.items() if "v" in d.S.get(i, {}) and not n.startswith(("Pie ", "Cover "))}: bad.append("the needles change a control or send something")
print("orange needles: %d, %s questions a round" % (len(MK), asks))

# ---- what is in view, in every combination of open panels and in turn every tab
width0 = P["devicewidth"]; d = Device(P).start()
btn = sorted((n for n in d.name if n.endswith(" Open")), key=lambda n: box[d.name[n]]["presentation_rect"][0])
frames = sorted((n for n, i in d.name.items() if box[i]["maxclass"] == "panel" and box[i].get("rounded") == 4 and box[i]["presentation_rect"][0] >= width0
                 and box[i].get("presentation")), key=lambda n: box[d.name[n]]["presentation_rect"][0])
if len(frames) != len(btn): bad.append("%d buttons but %d panels" % (len(btn), len(frames)))
order = [b["box"]["id"] for b in P["boxes"]]                              # the first is in front
for n in btn:
    r = box[new.name[n]]["presentation_rect"]
    for i in order[:order.index(new.name[n])]:
        q = box[i].get("presentation") and box[i]["maxclass"] == "panel" and box[i]["presentation_rect"]
        if q and q[0] < r[0] + r[2] and r[0] < q[0] + q[2] and q[1] < r[1] + r[3] and r[1] < q[1] + q[3]: bad.append("%s is behind a panel" % n)
fixed = {i: list(b["presentation_rect"]) for i, b in box.items() if b.get("presentation") and not b.get("varname")}
KINDS = LIVE + ("umenu", "function", "textedit", "lcd")
def view():
    r = dict(fixed); r.update({d.name[n]: v for n, v in d.at.items()})
    return {i: v for i, v in r.items() if v[0] < d.width}
def look(what):
    v = view()
    for n, i in d.name.items():                                              # every orange needle is where its knob is
        if n.startswith("Meter ") and v.get(i) != v.get(d.name[n[6:]]): bad.append("%s: %s is at %s, the knob at %s" % (what, n, v.get(i), v.get(d.name[n[6:]])))
    v = {i: q for i, q in v.items() if not box[i].get("varname", "").startswith("Meter ")}
    c = [(i, q) for i, q in v.items() if box[i]["maxclass"] in KINDS]
    for i, q in v.items():
        if box[i]["maxclass"] in ("live.comment", "panel"): continue          # a caption's box is wider than its text
        if q[0] < 0 or q[0] + q[2] > d.width + .01 or q[1] < 0 or q[1] + q[3] > 169.01: bad.append("%s: %s sticks out at %s" % (what, box[i].get("varname", box[i].get("text")), q))
    for (i, p), (j, q) in itertools.combinations(c, 2):
        if p[0] < q[0] + q[2] - .5 and q[0] < p[0] + p[2] - .5 and p[1] < q[1] + q[3] - .5 and q[1] < p[1] + p[3] - .5:
            over = min(p[1] + p[3], q[1] + q[3]) - max(p[1], q[1])           # the lowest part of a dial's box is empty
            if "live.dial" not in (box[i]["maxclass"], box[j]["maxclass"]) or over > 15: bad.append("%s: %s lies over %s" % (what, box[i].get("varname", i), box[j].get("varname", j)))
    return {box[i].get("varname") for i, _ in c}
ENVS = ("Amp", "Filter", "Pitch", "Mod")
OWN = ("Velocity Sens", "Osc Phase", "Sub Level dB")
F1, F2 = ("Filter Type", "Cutoff Hz", "Filter Env Amount"), ("F2 Type", "F2 Cutoff", "F2 Env")
ONLY = {0: "O1 Level", 1: "O1 Harm", 2: "O1 Timbre", 3: "O1 Morph", 4: "O1 Aux", 5: "F1 Cutoff", 6: "F1 Reso", 7: "F1 Env"}
def expect(st, wave, flt, env, lfo, osc=0):
    d.flush(); d.take(); what = "osc %d, panels %s, wave %d, filter %d, env %d, lfo %d" % (osc + 1, st, wave, flt + 1, env + 1, lfo + 1); v = look(what); x = width0
    for f, o in zip(frames, st):
        q = d.at[f]
        if o:
            if abs(q[0] - x) > .01: bad.append("%s: a panel is at %g, not %g" % (what, q[0], x))
            x = q[0] + q[2] + 4
        elif sum(st) and q[0] < d.width: bad.append("%s: a closed panel is in view" % what)
    if abs(d.width - x) > .01: bad.append("%s: width %g, not %g" % (what, d.width, x))
    def must(names, yes):
        for n in names:
            if (n in v) != bool(yes): bad.append("%s: %s is %s view" % (what, n, "not in" if yes else "in"))
    one = osc == 0; must(["Wave", "Osc Level dB", "Tune", "Ignore Note Off"], one); must(OWN, one and not 12 <= wave < 36); must(["O1 " + n for n in ("Harmonics", "Timbre", "Morph", "Aux")], one and 12 <= wave < 36); must(["SFZ Load"], one and wave == 36)
    must(["O2 Level dB", "O2 Semi", "O2 Cents", "O2 Sync", "O2 FM", "O2 X-Mod", "O2 AM"], not one)
    must(F1, flt == 0); must(F2, flt == 1); must(["Filter Tab", "Osc Tab"], True)
    for k, e in enumerate(ENVS): must([e + " Attack", e + " Release"], st[0] and k == env)
    must(["Mod %d Amount" % k for k in range(1, 7)], st[2])
    for l in range(8): must(["L%d Rate" % (l + 1), "L%d Bipolar" % (l + 1)] + ["L%d %s" % (l + 1, ONLY[l])], st[1] and l == lfo)
    must(["LFO Tab", "LFO Editor", "LFO Grid", "LFO Turn Left", "LFO Turn Right"], st[1])
if btn != ["Envelopes Open", "LFOs Open", "Mod Matrix Open"]: bad.append("the buttons are in another order: %s" % btn)
states = list(itertools.product((0, 1), repeat=len(btn))); n = 0
for k, st in enumerate(states + states[::-1] + states[1::2] + states[::2]):
    flt, env, lfo = k // 2 % 2, k * 3 % 4, k * 5 % 8
    wave = (0, 36, 12, 35, 36, 11)[k % 6]; d.set("Wave", wave)
    for b, o in zip(btn, st): d.set(b, o)
    osc = (0, 0, 1, 1, 0)[k % 5]
    for t, v in (("Osc Tab", osc), ("Filter Tab", flt), ("Envelope Tab", env), ("LFO Tab", lfo)): d.set(t, v)
    expect(st, wave, flt, env, lfo, osc); n += 1
for lfo in range(8): d.set("LFO Tab", lfo); [d.set(b, 1) for b in btn]; expect((1, 1, 1), wave, flt, env, lfo, osc)
# a set saved with other tabs and panels opens like that
d = Device(P, {btn[2]: 1, "Filter Tab": 1, "LFO Tab": 6, "Osc Tab": 1, "Wave": 20}).start(); expect((0, 0, 1), 20, 1, 0, 6, 1); d.set("Osc Tab", 0); expect((0, 0, 1), 20, 1, 0, 6)
print("panels and tabs: %d states checked (%s)" % (n + 9, ", ".join(btn)))
for b in sorted(set(bad))[:30]: print("FAIL:", b)
sys.exit(1 if bad else 0)
