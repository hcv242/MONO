"""GenExpr (the language of gen~'s codebox) to C++, so that POLY's voice can be compiled, heard and measured without Max.

It knows the part of the language that m4l/poly_voice.genexpr uses and is stricter than Max: a name has to exist in the block that uses
it or around it, and may not be the name of one of gen's operators. In gen every number is a double and x / 0 is 0, here too.
"""
import re

OPERATORS = set("""abs absdiff acos acosh add and asin asinh atan atan2 atodb bool buffer ceil change channels clamp clip codebox constant cos cosh counter
cycle data dbtoa dcblock degrees degtorad delay delta dim div e elapsed eq eqp exp exp2 expr f2i fastcos fastexp fastpow fastsin fasttan fixdenorm fixnan floor fold
fract ftom gate gen gt gte gtep gtp halfpi history hypot in interp invpi isdenorm isnan latch length ln2 ln10 log log10 log10e log2 log2e lookup lt lte ltep
ltp max maximum mc_channel mc_channelcount min minimum mix mod mstosamps mtof mul mulequals nearest neg neq neqp noise not or out param pass peek phasewrap
phasor phi pi plusequals poke pow radians radtodeg rate rdiv require return rmod round rsub sah sample samplerate sampstoms sample_phase scale selector send
receive setparam sign sin sinh slide smoothstep snorm splat sqrt sqrt1_2 sqrt2 step sub swiz switch switch_ t60 t60time tan tanh train triangle trunc
twopi vectorsize voice voicecount wave wrap xor dimensions""".split())
KEYWORDS = set("""local end function repeat until then do nil true false while elseif auto bool break case char class const continue default delete double enum
extern float goto inline int long new operator private public register short signed sizeof static struct template this typedef union unsigned using void
volatile""".split())
USED = {"abs", "sin", "cos", "tan", "tanh", "atan", "exp", "exp2", "log", "log2", "sqrt", "pow", "floor", "min", "max", "clip", "peek", "poke"}
TOKEN = re.compile(r"\s+|//[^\n]*|(\d+\.\d*|\.\d+|\d+)|([A-Za-z_]\w*)|(\+=|-=|\*=|/=|<=|>=|==|!=|&&|\|\||\"[^\"]*\"|[-+*/%<>=!?:;,(){}\[\]])")


class Problem(Exception):
    pass


class Translator:
    def __init__(self, text):
        self.toks, line, at = [], 1, 0
        while at < len(text):
            m = TOKEN.match(text, at)
            if not m:
                raise Problem("line %d: %r" % (line, text[at:at + 20]))
            for kind, s in zip(("num", "name", "op"), m.groups()):
                if s is not None:
                    self.toks.append((kind, s, line))
            line += m.group().count("\n")
            at = m.end()
        self.toks.append(("end", "", line))
        self.i = 0
        self.functions, self.params, self.histories, self.data, self.buffers = {}, {}, {}, {}, []
        self.outs, self.used = 0, set()

    # ---- reading
    def peek(self, k=0):
        return self.toks[self.i + k][1]

    def fail(self, why):
        raise Problem("line %d: %s, near %r" % (self.toks[self.i][2], why, " ".join(t[1] for t in self.toks[self.i:self.i + 6])))

    def take(self, want=None):
        kind, s, _ = self.toks[self.i]
        if want is not None and s != want:
            self.fail("expected %r" % want)
        self.i += 1
        return s

    def name(self):
        if self.toks[self.i][0] != "name":
            self.fail("expected a name")
        s = self.peek()
        if s in OPERATORS or s in KEYWORDS:
            self.fail("%r means something else in gen" % s)
        return self.take()

    # ---- names
    def known(self, n):
        return any(n in s for s in self.scopes) or n in self.histories or n in self.params

    def var(self, n):
        if n in self.params:
            self.used.add(n)
        elif not self.known(n):
            self.fail("%r doesn't exist here" % n)
        return "v_" + n

    # ---- expressions
    def expr(self):
        c = self.binary(0)
        if self.peek() == "?":
            self.take()
            a = self.expr()
            self.take(":")
            return "(%s != 0 ? %s : %s)" % (c, a, self.expr())
        return c

    LEVELS = [["||"], ["&&"], ["==", "!="], ["<", ">", "<=", ">="], ["+", "-"], ["*", "/", "%"]]

    def binary(self, level):
        if level == len(self.LEVELS):
            return self.unary()
        a = self.binary(level + 1)
        while self.toks[self.i][0] == "op" and self.peek() in self.LEVELS[level]:
            op = self.take()
            b = self.binary(level + 1)
            if op == "/":
                a = "gdiv(%s, %s)" % (a, b)
            elif op == "%":
                self.fail("no %")
            elif level < 2:
                a = "double((%s) != 0 %s (%s) != 0)" % (a, op, b)
            elif level < 4:
                a = "double(%s %s %s)" % (a, op, b)
            else:
                a = "(%s %s %s)" % (a, op, b)
        return a

    def unary(self):
        if self.peek() == "-":
            self.take()
            return "(-%s)" % self.unary()
        if self.peek() == "!":
            self.take()
            return "double(%s == 0)" % self.unary()
        kind, s, _ = self.toks[self.i]
        if kind == "num":
            self.take()
            return s if "." in s else s + ".0"
        if s == "(":
            self.take()
            e = self.expr()
            self.take(")")
            return e
        if kind != "name":
            self.fail("expected a value")
        if self.peek(1) == "(":
            return self.call(1)
        self.take()
        if s == "samplerate":
            return "sr"
        if re.fullmatch(r"in\d+", s):
            return "0.0"
        return self.var(s)

    def call(self, wanted):
        f = self.take()
        self.take("(")
        args = []
        if f in ("peek", "poke"):
            d = self.take()
            if d not in self.data and d not in self.buffers:
                self.fail("%r is no data" % d)
            args.append("d_" + d)
            self.take(",")
        while self.peek() != ")":
            args.append(self.expr())
            if self.peek() != ")":
                self.take(",")
        self.take(")")
        if f in self.functions:
            n, outs = self.functions[f]
            if n != len(args) or outs != wanted:
                self.fail("%s takes %d and returns %d, not %d and %d" % (f, n, outs, len(args), wanted))
            return "f_%s(%s)" % (f, ", ".join(["sr"] + args))
        if f not in USED:
            self.fail("%r isn't a function known here" % f)
        return "g_%s(%s)" % (f, ", ".join(args))

    # ---- statements
    def block(self, out, tab):
        self.take("{")
        self.scopes.append(set())
        while self.peek() != "}":
            self.statement(out, tab)
        self.scopes.pop()
        self.take("}")

    def assign(self, n):
        """the C++ on the left of the =, and whether the name is new"""
        if re.fullmatch(r"out\d+", n):
            self.outs = max(self.outs, int(n[3:]))
            return "out[%d]" % (int(n[3:]) - 1), False
        if n in self.params:
            self.fail("%r is a Param" % n)
        if n in OPERATORS or n in KEYWORDS or n in self.functions or n in self.data or n in self.buffers:
            self.fail("%r means something else" % n)
        new = not self.known(n)
        if new:
            self.scopes[-1].add(n)
        return "v_" + n, new

    def simple(self):
        """an assignment without its ;"""
        if self.peek() == "poke":
            return self.call(1)
        names = [self.take()]
        while self.peek() == ",":
            self.take()
            names.append(self.take())
        op = self.take()
        if len(names) > 1:
            if op != "=" or self.peek() not in self.functions:
                self.fail("expected a function with %d results" % len(names))
            value = self.call(len(names))
            if len(set(names)) != len(names):
                self.fail("the same name twice")
            text = "const auto t_ = %s; " % value
            left = [self.assign(n) for n in names]
            return "".join("double %s; " % l for l, new in left if new) + "{ " + text + " ".join("%s = std::get<%d>(t_);" % (l, k) for k, (l, _) in enumerate(left)) + " }"
        value = self.expr()
        left, new = self.assign(names[0])
        if op == "=":
            return ("double " if new else "") + "%s = %s" % (left, value)
        if new or op not in ("+=", "-=", "*="):
            self.fail("can't %s here" % op)
        return "%s %s %s" % (left, op, value)

    def statement(self, out, tab):
        s = self.peek()
        if s == "if":
            self.take()
            self.take("(")
            out.append(tab + "if ((%s) != 0) {" % self.expr())
            self.take(")")
            self.block(out, tab + "\t")
            while self.peek() == "else":
                self.take()
                if self.peek() == "if":
                    self.take()
                    self.take("(")
                    out.append(tab + "} else if ((%s) != 0) {" % self.expr())
                    self.take(")")
                else:
                    out.append(tab + "} else {")
                self.block(out, tab + "\t")
            out.append(tab + "}")
        elif s == "for":
            self.take()
            self.take("(")
            self.scopes.append(set())
            a = self.simple()
            self.take(";")
            b = self.expr()
            self.take(";")
            c = self.simple()
            self.take(")")
            out.append(tab + "for (%s; (%s) != 0; %s) {" % (a, b, c))
            self.block(out, tab + "\t")
            self.scopes.pop()
            out.append(tab + "}")
        elif s == "return":
            self.take()
            values = [self.expr()]
            while self.peek() == ",":
                self.take()
                values.append(self.expr())
            self.take(";")
            if self.peek() != "}" or len(self.scopes) != 2:
                self.fail("a return has to be the last statement")
            self.returned = len(values)
            out.append(tab + ("return %s;" % values[0] if len(values) == 1 else "return std::make_tuple(%s);" % ", ".join(values)))
        else:
            out.append(tab + self.simple() + ";")
            self.take(";")

    def function(self, out):
        f = self.name()
        self.take("(")
        args = [self.name()]
        while self.peek() == ",":
            self.take()
            args.append(self.name())
        self.take(")")
        self.scopes, self.returned, body = [set(args)], 0, []
        self.block(body, "\t")
        if not self.returned:
            self.fail("%s returns nothing" % f)
        out.append("static inline auto f_%s(%s) {" % (f, ", ".join(["double sr"] + ["double v_" + a for a in args])))
        out += body + ["}"]
        self.functions[f] = (len(args), self.returned)

    def declaration(self):
        kind = self.take()
        while True:
            n = self.name()
            if n in self.params or n in self.histories or n in self.data or n in self.functions:
                self.fail("%r twice" % n)
            value = "0"
            if self.peek() == "(":
                self.take()
                value = self.take()
                if value == "-":
                    value += self.take()
                self.take(")")
            if kind == "Param":
                self.params[n] = value
            elif kind == "History":
                self.histories[n] = value
            elif kind == "Data":
                self.data[n] = int(value)
            else:
                self.buffers.append(n)
            if self.take() == ";":
                return

    def run(self, struct):
        functions, body = [], []
        while self.toks[self.i][0] == "name" and self.peek(1) == "(" and self.peek() != "poke" and self.peek() != "if":
            self.function(functions)
        self.scopes = [set()]
        while self.peek() in ("Param", "History", "Data", "Buffer"):
            self.declaration()
        while self.toks[self.i][0] != "end":
            self.statement(body, "\t\t")
        idle = [n for n in self.params if n not in self.used]
        if idle:
            raise Problem("Params nobody reads: " + ", ".join(idle))
        o = ["// made by tools/genexpr.py", "#pragma once", "#include <algorithm>", "#include <cmath>", "#include <cstring>", "#include <tuple>",
             "static inline double gdiv(double a, double b) { return b == 0 ? 0 : a / b; }",
             "static inline double g_abs(double x) { return std::fabs(x); }"]
        o += ["static inline double g_%s(double x) { return std::%s(x); }" % (f, f) for f in ("sin", "cos", "tan", "tanh", "atan", "exp", "exp2", "floor")]
        o += ["static inline double g_log(double x) { return x <= 0 ? 0 : std::log(x); }",
              "static inline double g_log2(double x) { return x <= 0 ? 0 : std::log2(x); }",
              "static inline double g_sqrt(double x) { return x <= 0 ? 0 : std::sqrt(x); }",
              "static inline double g_pow(double x, double y) { return x < 0 && y != std::floor(y) ? 0 : std::pow(x, y); }",
              "static inline double g_min(double a, double b) { return a < b ? a : b; }",
              "static inline double g_max(double a, double b) { return a > b ? a : b; }",
              "static inline double g_clip(double x, double a, double b) { return x < a ? a : x > b ? b : x; }",
              "template <int N> struct GenData { double x[N] = {}; };",
              "template <int N> static inline double g_peek(const GenData<N>& d, double i) { return i >= 0 && i < N ? d.x[int(i)] : 0; }",
              "template <int N> static inline double g_poke(GenData<N>& d, double v, double i) { if (i >= 0 && i < N) d.x[int(i)] = v; return v; }",
              "struct GenBuffer { float* x; int n; };",
              "static inline double g_peek(const GenBuffer& d, double i) { return i >= 0 && i < d.n ? d.x[int(i)] : 0; }",
              "static inline double g_poke(GenBuffer& d, double v, double i) { if (i >= 0 && i < d.n) d.x[int(i)] = float(v); return v; }"]
        o += functions
        o += ["struct %s {" % struct, "\tdouble sr = 44100;"]
        o += ["\tdouble v_%s = %s;" % x for x in list(self.params.items()) + list(self.histories.items())]
        o += ["\tGenData<%d> d_%s;" % (size, n) for n, size in self.data.items()]
        o += ["\tGenBuffer d_%s { nullptr, 0 };" % n for n in self.buffers]
        o += ["\tdouble* param(const char* name) {"]
        o += ["\t\tif (!std::strcmp(name, \"%s\")) return &v_%s;" % (n, n) for n in self.params]
        o += ["\t\treturn nullptr;", "\t}", "\tvoid process(double* out) {"] + body + ["\t}", "};"]
        return "\n".join(o) + "\n"
