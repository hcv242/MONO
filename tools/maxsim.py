#!/usr/bin/env python3
"""A small simulation of the Max objects m4l/MONO.amxd uses, because Max isn't available in the build. The whole device runs in it.
qlim, deferlow and delay hold their messages until flush(). Used by check_device_logic.py and check_lfo_panel.py."""
import ast, json, math, re, shlex, subprocess, sys, tempfile, os

def load(path="m4l/MONO.amxd"):
    raw = open(path, "rb").read()
    if raw[32:36] == b"mx@c": return json.JSONDecoder().raw_decode(raw[48:].decode("utf-8", "replace"))[0]["patcher"]      # frozen: the device comes first
    return json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])["patcher"]
def plugin_params():
    """the plugin's own table, from MonoDSP.hpp: name -> (min, max, default, taper, integer)"""
    with tempfile.TemporaryDirectory() as d:
        open(d + "/p.cpp", "w").write('#include "%s"\n#include <cstdio>\nint main(){ for (const auto& p : kParamInfo) std::printf("%%s\\t%%.9g\\t%%.9g\\t%%.9g\\t%%.9g\\t%%d\\n", '
                                      'p.name, p.min, p.max, p.def, p.taper, p.integer); }' % os.path.abspath("plugins/MONO/MonoDSP.hpp"))
        ns = re.search(r"^namespace (\w+)", open("plugins/MONO/MonoDSP.hpp").read(), re.M)
        if ns: s = open(d + "/p.cpp").read().replace("int main", "using namespace %s;\nint main" % ns.group(1)); open(d + "/p.cpp", "w").write(s)
        subprocess.check_call([os.environ.get("CXX", "g++"), "-std=c++17", "-O0", "-w", "-o", d + "/p", d + "/p.cpp"])
        rows = [l.split("\t") for l in subprocess.check_output([d + "/p"], text=True).splitlines()]
    return [(r[0], tuple(map(float, r[1:5])) + (r[5] == "1",)) for r in rows]
def normal(info, v):
    lo, hi, _, t, _ = info
    if t == 1: return math.log(v / lo) / math.log(hi / lo)
    if t < 0: g = lambda q: 10 ** (q / 20); return (g(v) - g(lo)) / (g(hi) - g(lo))
    return ((v - lo) / (hi - lo)) ** (1 / t if t > 1 else 1)
def plain(info, n):
    lo, hi, _, t, whole = info
    v = lo * (hi / lo) ** n if t == 1 else 20 * math.log10(10 ** (lo / 20) + n * (10 ** (hi / 20) - 10 ** (lo / 20))) if t < 0 else lo + (hi - lo) * n ** (t if t > 1 else 1)
    return round(v) if whole else v

def num(w):
    for f in (int, float):
        try: return f(w)
        except ValueError: pass
    return w
def atoms(text): return [num(w) for w in shlex.split(text)]
class CInts(ast.NodeTransformer):
    """/ and % as in C: whole numbers give whole numbers, cut towards 0"""
    def visit_BinOp(self, n):
        self.generic_visit(n); f = {ast.Div: "_div", ast.Mod: "_mod"}.get(type(n.op))
        return ast.copy_location(ast.Call(ast.Name(f, ast.Load()), [n.left, n.right], []), n) if f else n
def _div(a, b):
    if isinstance(a, float) or isinstance(b, float): return a / b
    q = abs(a) // abs(b) if b else 0; return q if (a < 0) == (b < 0) else -q
def _mod(a, b): return math.fmod(a, b) if isinstance(a, float) or isinstance(b, float) else a - b * _div(a, b)
def compile_expr(text):
    t = text.replace("\\,", ",").replace("&&", " and ").replace("||", " or ")
    t = re.sub(r"\$([if])(\d+)", lambda m: "%s(A[%s])" % ({"i": "int", "f": "float"}[m[1]], int(m[2]) - 1), t)
    env = {"max": max, "min": min, "int": int, "float": float, "exp": math.exp, "pow": pow, "abs": abs, "log": math.log, "log10": math.log10, "_div": _div, "_mod": _mod}
    code = compile(ast.fix_missing_locations(CInts().visit(ast.parse(t.strip(), mode="eval"))), text, "eval")
    def f(a):
        r = eval(code, env, {"A": a}); return r if isinstance(r, float) else int(r)
    return f

LIVE = ("live.numbox", "live.menu", "live.dial", "live.text", "live.tab")
class Device:
    def __init__(self, patcher=None, stored=None):
        """stored: what the Live set holds: parameter long name -> value (or list, for a pattr)"""
        self.P = patcher or load(); self.box = {b["box"]["id"]: b["box"] for b in self.P["boxes"]}
        self.name = {b["varname"]: i for i, b in self.box.items() if b.get("varname")}
        self.W = {}
        for l in self.P["lines"]:
            (s, so), (d, di) = l["patchline"]["source"], l["patchline"]["destination"]; self.W.setdefault((s, so), []).append((d, di))
        pos = lambda i: self.box[i]["patching_rect"]
        for c in self.W.values(): c.sort(key=lambda t: (-pos(t[0])[0], -pos(t[0])[1], -t[1]))     # Max: right to left, then bottom to top
        self.S = {}; self.Q = []; self.now = 0; self.vst = []; self.coll = {}; self.depth = 0; self.width = self.P["devicewidth"]; self.menu = {}
        self.voices = []; self.peek = {}; self.rnd = 1; self.transport = (0, 0, 120)
        self.asked = 0; self.index = {}; self.reply = {}; self.dialog = None                  # what the plugin answers to "get", by name (0..1); the file chosen in the dialog
        self.at = {n: list(self.box[i]["presentation_rect"]) for n, i in self.name.items() if self.box[i].get("presentation")}
        self.T = {}; stored = stored or {}
        for i, b in self.box.items():
            if b["maxclass"] == "newobj" or b["maxclass"] == "message": self.T[i] = b["text"].split() if '"' not in b["text"] else shlex.split(b["text"])
            v = b.get("saved_attribute_attributes", {}).get("valueof")
            if v and b["maxclass"] in LIVE: self.S[i] = {"v": stored.get(v["parameter_longname"], v["parameter_initial"][0])}
            elif v and v["parameter_longname"] in stored: self.S[i] = {"v": list(stored[v["parameter_longname"]])}
    def start(self):
        """loading: loadbangs, Live's own values, then live.thisdevice and everything that waits for it"""
        for i, t in self.T.items():
            if t[0] == "loadbang": self.out(i, 0, "bang")
        for i, b in self.box.items():
            if b["maxclass"] in LIVE and i in self.S: self.out(i, 0, [self.S[i]["v"]])
        for i, t in self.T.items():
            if t[0] == "live.thisdevice": self.out(i, 0, "bang")
        self.flush(); return self
    def find(self, start):
        r = [i for i, t in self.T.items() if self.box[i]["text"].startswith(start)]; assert r, start; return r
    def value(self, n): return self.S[self.name[n]]["v"]
    def set(self, n, v): self.send(self.name[n], 0, [v])
    def flush(self):
        n = 0
        while self.Q:
            q = min(self.Q, key=lambda q: q[2]); self.Q.remove(q); i, m, t = q; self.now = max(self.now, t); self.out(i, 0, m); n += 1; assert n < 5000, "never ends"
    def take(self):
        """what went to the plugin since the last call: name -> normalized value, in order"""
        v = [m for m in self.vst if isinstance(m[0], str) and len(m) == 2]; self.vst.clear(); return v
    def out(self, i, o, m):
        for d, di in self.W.get((i, o), ()): self.send(d, di, m)
    def send(self, i, n, m):
        self.depth += 1
        if self.depth > 300: raise SystemExit("LOOP at " + str(self.box[i].get("text", self.box[i].get("varname"))))
        try: self._send(i, n, m)
        finally: self.depth -= 1
    def _send(self, i, n, m):
        b = self.box[i]; mc = b["maxclass"]; s = self.S.setdefault(i, {}); out = lambda o, v: self.out(i, o, v)
        first = lambda: m[0]
        if mc in LIVE:
            if "valueof" not in b.get("saved_attribute_attributes", {}):
                if m != "bang": s[m[0]] = m[1:]; s["n"] = s.get("n", 0) + 1            # an orange needle
                return
            if m != "bang" and str(m[0]).endswith("color"): assert len(m) == 5, m; b[m[0]] = m[1:]; return
            if m != "bang" and m[0] in ("_parameter_unitstyle", "_parameter_units"): b["saved_attribute_attributes"]["valueof"][m[0][1:]] = m[1]; return
            v = b["saved_attribute_attributes"]["valueof"]; quiet = m != "bang" and m[0] == "set"
            x = (1 - s["v"] if mc == "live.text" and b.get("mode") == 1 else s["v"]) if m == "bang" else m[1] if quiet else m[0]
            if "parameter_enum" in v: lo, hi = 0, len(v["parameter_enum"]) - 1
            else: lo, hi = v["parameter_mmin"], v["parameter_mmax"]
            x = max(lo, min(hi, x)); s["v"] = int(x) if v["parameter_type"] else float(x)
            if not quiet: out(0, [s["v"]])
            return
        if mc == "message":
            args = m if m != "bang" else []
            for part in b["text"].split(","):
                p = atoms(part); p = [args[int(q[1:]) - 1] if isinstance(q, str) and re.match(r"\$\d$", q) else q for q in p]; out(0, p)
            return
        if mc == "dial":
            if m[0] == "set": s["v"] = int(m[1])
            elif isinstance(m[0], (int, float)): s["v"] = int(m[0]); s["n"] = s.get("n", 0) + 1
            else: assert m[0] == "needlecolor" and len(m) == 5, m; b[m[0]] = m[1:]
            return
        if mc == "function":
            p = s.setdefault("p", []); c = m if m == "bang" else m[0]
            if c == "clear": p.clear()
            elif c == "xyc":
                assert 0 <= m[1] <= 16 + 1e-6 and 0 <= m[2] <= 1 + 1e-9 and abs(m[3]) <= 1 + 1e-9, m; assert all(m[1] != q[0] for q in p), "two points at %g" % m[1]; p.append([float(q) for q in m[1:]]); p.sort()
            elif c == "dump":
                for q in list(p): out(2, list(q))
            else:
                s[c] = m[1:]
                if str(c).endswith("color"): b[c] = m[1:]
            return
        if mc == "textedit": s["v"] = m[1:] if m != "bang" and m[0] == "set" else s.get("v", ["Init"]); m == "bang" and out(0, ["text"] + s["v"]); return
        if mc == "umenu":
            s.setdefault("log", []).append(m)
            if m != "bang" and isinstance(m[0], int): out(0, m)
            return
        if mc != "newobj": return
        t = self.T[i]; op = t[0]
        if op == "vst~":
            # an answer is "the parameter's number, its value", and every value that is set comes back in the same way from the same outlet
            if m[0] == "get": self.asked += 1; m[1] in self.reply and out(3, [self.index.get(m[1], 77), self.reply[m[1]]])
            else:
                self.vst.append(m)
                if len(m) == 2 and m[0] in self.index: out(3, [self.index[m[0]], m[1]])
        elif op == "t":
            for k in range(len(t) - 2, -1, -1):
                q = t[k + 1]; out(k, "bang" if q == "b" else m if q == "l" or m == "bang" else [int(m[0])] if q == "i" else [str(m[0])] if q == "s" else [float(m[0])] if q == "f" else [num(q)])
        elif op == "gate":
            s.setdefault("g", int(t[2]) if len(t) > 2 else 0)
            if n == 0: s["g"] = first()
            elif s["g"]: out(s["g"] - 1, m)
        elif op in ("expr", "vexpr"):
            f = s.get("f") or s.setdefault("f", compile_expr(b["text"].split(" ", 1)[1].split(" @")[0]))
            if op == "vexpr":
                L = s.setdefault("L", {})
                if m != "bang": L[n] = list(m)
                if n: return
                k = 1 + max(map(int, re.findall(r"\$[if](\d)", b["text"]))); a = [L.get(q, []) for q in range(k - 1)]
                assert all(a) and all(len(q) <= 256 for q in a), (b["text"], [len(q) for q in a])
                if "@scalarmode" in t: z = max(map(len, a)); a = [q * z if len(q) == 1 else q for q in a]
                out(0, [f(q) for q in zip(*a)]); return
            a = s.setdefault("a", [0] * 9)
            if m != "bang": a[n:n + len(m)] = m
            if n == 0: out(0, [f(a)])
        elif op in ("pack", "pak"):
            v = s.setdefault("l", [num(q) for q in t[1:]]); ty = s.setdefault("ty", [type(q) for q in v])
            if m != "bang":
                assert n + len(m) <= len(v), (b["text"][:60], len(m))
                for k, q in enumerate(m): v[n + k] = ty[n + k](q)
            if n == 0 or op == "pak": out(0, list(v))
        elif op == "unpack":
            assert len(m) <= len(t) - 1, (b["text"][:60], len(m))
            for k in range(len(m) - 1, -1, -1): out(k, [int(m[k]) if "." not in t[1 + k] else float(m[k])])
        elif op == "change":
            s.setdefault("v", num(t[1]) if len(t) > 1 else 0)
            if m[0] == "set": s["v"] = m[1]
            elif m[0] != s["v"]: s["v"] = m[0]; out(0, m)
        elif op == "sel":
            q = m if m == "bang" else str(m[0])
            if q in t[1:]: out(t.index(q) - 1, "bang")
            else: out(len(t) - 1, m)
        elif op == "route":
            q = "bang" if m == "bang" else str(m[0])
            if q in t[1:]: out(t.index(q) - 1, m[1:] if m != "bang" and len(m) > 1 else "bang")
            else: out(len(t) - 1, m)
        elif op in ("qlim", "deferlow", "delay"):
            if n: return
            if op == "delay" and m == ["stop"]: self.Q[:] = [q for q in self.Q if q[0] != i]; return
            if op != "deferlow": self.Q[:] = [q for q in self.Q if q[0] != i]
            self.Q.append((i, m, self.now + (num(t[1]) if op != "deferlow" else 0)))
        elif op == "pipe":
            if n == 0 and len(m) > 1: out(2, [m[2]]) if len(m) > 2 else 0; out(1, [m[1]]); out(0, [m[0]])
        elif op == "prepend":
            out(0, [num(q) if '"' not in b["text"] else q for q in t[1:]] + (m if m != "bang" else ["bang"]))
        elif op in ("+", "-", "*", "/", "==", "<="):
            if n: s["r"] = first(); return
            r = s.get("r", num(t[1])); q = first(); out(0, [q + r if op == "+" else q - r if op == "-" else q * r if op == "*" else q / r if op == "/" else int(q <= r) if op == "<=" else int(q == r)])
        elif op == "i":
            if m != "bang": s["v"] = int(first())
            if n == 0: out(0, [s.get("v", num(t[1]) if len(t) > 1 else 0)])
        elif op == "split":
            if n: s[n] = first(); return
            out(0 if s.get(1, num(t[1])) <= first() <= s.get(2, num(t[2])) else 1, m)
        elif op == "uzi":
            for k in range(1, int(t[1]) + 1): out(2, [k])
            out(1, "bang")
        elif op == "coll":
            c = self.coll.setdefault(t[1], {})
            if m == ["dump"]:
                for k in list(c): out(1, [k]); out(0, list(c[k]))
                out(3, "bang")
            elif len(m) == 1 and isinstance(m[0], (int, float)):
                if int(m[0]) in c: out(1, [int(m[0])]); out(0, list(c[int(m[0])]))
            elif isinstance(m[0], (int, float)): c[int(m[0])] = m[1:]
            else: raise SystemExit("coll: %s" % m[:4])
        elif op == "pattr":
            if m != "bang": s["v"] = list(m)
            if "v" in s: out(0, list(s["v"]))
        elif op == "thispatcher":
            if m[0] == "latency": return
            assert m[:2] == ["script", "sendbox"] and m[3] == "presentation_rect" and len(m) == 8 and m[2] in self.name, m; self.at[m[2]] = m[4:]
        elif op == "live.thisdevice":
            if m[0] == "setwidth": self.width = m[1]
        elif op == "opendialog": out(0, [self.dialog]) if self.dialog else out(1, "bang")
        elif op == "strippath": out(0, [m[0].split("/")[-1]])
        elif op == "fromsymbol": out(0, [num(q) for q in str(m[0]).split()])
        elif op == "atoi": out(0, list(str(m[0]).encode("utf-8")))
        elif op == "maximum": n == 0 and out(0, [max(m)])
        elif op == "minimum": n == 0 and out(0, [min(m)])
        elif op == "sprintf":
            f = b["text"].split(" ", 1)[1]; sym = f.startswith("symout "); f = f[7:] if sym else f; k = len(re.findall(r"%\w|%\d+\w", f)); a = s.setdefault("a", [0] * k)
            if m != "bang": a[n:n + len(m)] = m; del a[k:]
            if n == 0 and sym: out(0, [f % tuple(a)])
            elif n == 0: out(0, [num(q) for q in (f % tuple(int(q) if isinstance(q, float) and "%d" in f else q for q in a)).split()])
        elif op == "tosymbol": out(0, [" ".join(map(str, m))])
        elif op == "zl":
            k = t[1]; arg = num(t[2]) if len(t) > 2 and t[2][0] != "@" else 0; size = int(t[t.index("@zlmaxsize") + 1]) if "@zlmaxsize" in t else 256
            assert m == "bang" or len(m) <= size, "list of %d atoms in '%s'" % (len(m), b["text"])
            if n: s["r"] = m; return
            r = s.get("r"); a = r[0] if r and k in ("slice", "iter", "nth", "group") else arg
            if k == "group":
                L = s.setdefault("l", [])
                if m == "bang": s["l"] = []; L and out(0, L); return
                L += m; assert len(L) <= size, (b["text"], len(L))
                while len(L) >= a: s["l"] = L[a:]; out(0, L[:a]); L = s["l"]
            elif k == "len": out(0, [len(m)])
            elif k == "sum": out(0, [sum(m)])
            elif k == "filter": q = [a for a in m if a not in (r or [])]; q and out(0, q)
            elif k == "join": assert len(m) + len(r or []) <= size; out(0, m + (r or []))
            elif k == "reg":
                if m != "bang": s["r"] = m
                if s.get("r"): out(0, list(s["r"]))
            elif k == "change":
                if m != s.get("l"): s["l"] = list(m); out(0, m)
            elif k == "compare": out(0, [int(list(m) == list(r or []))])
            elif k == "slice":
                if m[a:]: out(1, m[a:])
                if m[:a]: out(0, m[:a])
            elif k == "nth":
                if len(m) >= a: out(0, [m[a - 1]])
            elif k == "lookup":                                             # places from 0
                if 0 <= m[0] < len(r or []): out(0, [r[int(m[0])]])
            elif k == "delace": out(1, m[1::2]); out(0, m[::2])
            elif k == "sort": assert len({len(str(q)) for q in m}) == 1, m[:5]; out(0, sorted(m))       # so that it doesn't matter if it sorts text or numbers
            elif k == "rev": out(0, m[::-1])
            elif k == "iter":
                for q in range(0, len(m), a): out(0, m[q:q + a])
            else: raise SystemExit("not simulated: " + b["text"])
        elif op == "append": out(0, (m if m != "bang" else ["bang"]) + [num(q) for q in t[1:]])
        elif op == "listfunnel":
            for k, q in enumerate(m): out(0, [k + num(t[1]), q])
        # what POLY has instead of a plugin: everything that goes to the voices ends up in self.voices, in order
        elif op == "s": self.voices.append(("all", m))
        elif op == "peek~" and len(m) == 1: assert n == 0 and type(m[0]) == int, m; out(0, [float(self.peek.get(m[0], 0))])      # what the voices have written
        elif op == "peek~": assert len(m) == 2 and m[0] == int(m[0]), m; self.voices.append(("poke", m))
        elif op == "poly~": self.voices.append(("poly", m))
        elif op == "random": self.rnd = (self.rnd * 1103515245 + 12345) % 2 ** 31; out(0, [self.rnd // 7 % int(t[1])])
        elif op == "transport":
            if m == "bang": ticks, on, bpm = self.transport; out(7, [float(ticks)]); out(6, [on]); out(4, [float(bpm)])
        elif op == "clocker": s["on"] = 1
        elif op in ("buffer~",): pass
        elif op in ("qmetro", "filedate", "regexp", "midiparse", "midiin", "loadbang", "dspstate~", "plugout~"): pass
        else: raise SystemExit("not simulated: " + b["text"])

class Plugin:
    """what the device's values do in the plugin (DevicePresets in MonoPresets.hpp), all of them 0..1"""
    def __init__(self): self.now = {}; self.last = {}; self.slot = {}; self.file = {}; self.hold = False; self.called = 0; self.n = 0; self.writes = 0
    def take(self, d):
        """what was sent since the last call; returns how many values"""
        n = 0
        for k, x in d.take():
            n += 1
            if k == "Preset Write":
                v = round(x * 66); self.hold = v > 0
                if v > 1:
                    self.writes += 1
                    for s in range(1, 33) if v == 66 else [(v - 2) % 32 + 1]: 
                        if v < 66 or s not in self.slot: self.slot[s] = dict(self.last); self.file[s] = 34 <= v < 66
            elif k == "Preset Load":
                v = round(x * 64)
                if v and v != self.called:
                    self.called = v; s = (v - 1) % 32 + 1
                    if s in self.slot: self.now.update({a: b for a, b in self.slot[s].items() if self.file[s] or not a.startswith("SFZ ")})
            elif self.hold and k != "Song Delay": self.last[k] = x
            else: self.now[k] = x
        return n
