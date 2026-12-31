// POLY's voice (m4l/poly_voice.genexpr, turned into C++ by genexpr.py) next to the parts of MONO it follows, and by itself.
// Run by tools/poly_test.py, which makes poly_voice.hpp.
#include "../plugins/MONO/MonoDSP.hpp"
#include "poly_voice.hpp"
#include "meters.hpp"
#include <chrono>
#include <complex>
#include <cstdio>
#include <functional>
#include <memory>
#include <random>
#include <string>
#include <vector>
using namespace mono;

static const double SR = 4 * 48000;
static int failures = 0;
static void report(const char* name, bool ok, const std::string& text = "")
{
    if (!ok) ++failures;
    printf("%-46s %s  %s\n", name, text.c_str(), ok ? "ok" : "FAIL");
}
static std::string num(double x) { char t[60]; snprintf(t, 60, "%.4g", x); return t; }
typedef std::vector<double> Buf;

struct Shared { std::vector<float> x; Shared() { FILE* f = fopen(BUFFER_FILE, "rb"); x.resize(BUFFER_SIZE); if (!f || fread(x.data(), 4, x.size(), f) != x.size()) exit(2); fclose(f); } };

struct Note {
    std::unique_ptr<PolyVoice> mem{ new PolyVoice }; PolyVoice& v = *mem; Shared shared; double out[3] = {}; double trig = 0;
    Note(double sr = SR) { v.sr = sr; v.d_lfob = { shared.x.data(), int(shared.x.size()) }; set("a_at", 0); set("velsens", 0); set("ophase", 1); set("cutoff", 14.6); set("a_de", 10000); }
    Note& set(const char* n, double x) { double* p = v.param(n); if (!p) { printf("no Param %s\n", n); exit(2); } *p = x; return *this; }
    double get(const char* n) { return *v.param(n); }
    Note& on(double note, double vel = 100, double from = -1) { set("p_note", note); set("p_vel", vel); set("p_from", from); set("p_gate", 1); set("p_trig", ++trig); return *this; }
    Note& off() { return set("p_gate", 0); }
    double next() { v.process(out); return out[1] / TRIM; }      // without the room for chords
    Buf run(double seconds) { Buf b(size_t(seconds * v.sr)); for (double& x : b) x = next(); return b; }
    void lfo(int l, int rate, int mode, double amount, int to) { float* s = &shared.x[size_t(SETTINGS + l * 8)]; s[0] = float(rate); s[1] = float(mode); s[6] = float(amount); s[7] = float(to); }
    void row(int r, int src, int dst, double amount) { float* s = &shared.x[size_t(MATRIX + r * 3)]; s[0] = float(src); s[1] = float(dst); s[2] = float(amount); }
};
static double peak(const Buf& b, size_t from = 0) { double m = 0; for (size_t i = from; i < b.size(); ++i) m = std::max(m, std::fabs(b[i])); return m; }
static double rms(const Buf& b, size_t from = 0) { double m = 0; for (size_t i = from; i < b.size(); ++i) m += b[i] * b[i]; return std::sqrt(m / double(b.size() - from)); }
static double jump(const Buf& b, size_t from = 1) { double m = 0; for (size_t i = from; i < b.size(); ++i) m = std::max(m, std::fabs(b[i] - b[i - 1])); return m; }
static double tone(const Buf& x, double hz, double sr = SR)
{
    double re = 0, im = 0, w = 0; const size_t n = x.size();
    for (size_t i = 0; i < n; ++i) { const double h = 0.5 - 0.5 * std::cos(2 * M_PI * double(i) / double(n)), p = 2 * M_PI * hz * double(i) / sr; re += h * x[i] * std::cos(p); im += h * x[i] * std::sin(p); w += h; }
    return 2 * std::sqrt(re * re + im * im) / w;
}
static double dB(double x) { return 20 * std::log10(std::max(x, 1e-12)); }
static double midi(double n) { return 440 * std::exp2((n - 69) / 12); }
// the pitch from the rising zero crossings
static double pitch(const Buf& b) { double first = -1, last = -1; int n = 0; for (size_t i = 1; i < b.size(); ++i) if (b[i - 1] < 0 && b[i] >= 0) { last = double(i - 1) + b[i - 1] / (b[i - 1] - b[i]); if (first < 0) first = last; else ++n; } return SR * n / (last - first); }

int main()
{
    // ---- the waves
    Oscillator osc; osc.setSampleRate(SR);
    for (int w = 0; w < 12; ++w)
    {
        double worst = 0, worstSync = 0;
        for (double hz : { 41.2, 440.0, 3000.0 })
        {
            const double g[] = { 9000, 5000, 1, 3500, 1, 1, 14000, 20000, 11000, 16000, 1, 1 }, dt = hz / SR;
            const double glp = f_onepole(SR, g[w]), ghp = f_onepole(SR, w < 8 ? 8 : 25);
            OscState a, s; double p = 0, lp = 0, hp = 0, slp = 0, shp = 0, base = 0, was = 0, y = 0, ph = 0;
            for (int i = 0; i < 40000; ++i)
            {
                a.phase = p;
                std::tie(y, lp, hp) = f_shapewave(SR, w, f_rawwave(SR, w, p, dt), lp, hp, glp, ghp, dt);
                worst = std::max(worst, std::fabs(y - osc.main(a, w, dt, hz, SR)));
                const double fm = 0.3 * std::sin(i * 0.003), fmStep = i ? fm - 0.3 * std::sin((i - 1) * 0.003) : 0;
                std::tie(y, slp, shp, base, was) = f_syncwave(SR, w, p, dt, 1.7, fm, fmStep, slp, shp, base, was, glp, ghp, dt * 1.7);
                worstSync = std::max(worstSync, std::fabs(y - osc.synced(s, w, p, dt, 1.7, hz * 1.7, SR, fm, fmStep)));
                p = wrap1(p + dt);
            }
        }
        report(("wave " + std::to_string(w) + ", alone and with sync, as MONO's").c_str(), worst < 2e-5 && worstSync < 2e-5, num(worst) + " " + num(worstSync));
    }
    // ---- pitch
    {
        double worst = 0;
        for (double n : { 24.0, 60.0, 61.5, 96.0 }) { Note a; a.set("oscwave", 11).on(n); a.run(0.05); worst = std::max(worst, std::fabs(1200 * std::log2(pitch(a.run(0.6)) / midi(n)))); }
        Note b; b.shared.x[CHANNELS] = 1; b.shared.x[CHANNELS + 12] = 2; b.shared.x[CHANNELS + 8] = 9; b.set("oscwave", 11).set("tune", 7).set("p_ch", 3).on(50); b.run(0.05);
        worst = std::max(worst, std::fabs(1200 * std::log2(pitch(b.run(0.6)) / midi(60))));
        report("pitch, tune and bend", worst < 0.1, num(worst) + " ct");
        Note c; c.set("oscwave", 11).set("glidems", 200).on(60, 100, 48); c.run(0.095); const double mid = pitch(c.run(0.01)); c.run(0.15);
        const double end = pitch(c.run(0.3));
        report("glide", std::fabs(12 * std::log2(mid / midi(54))) < 0.5 && std::fabs(1200 * std::log2(end / midi(60))) < 0.2, num(69 + 12 * std::log2(mid / 440)) + " in the middle");
        c.set("p_note", 72).set("p_glide", 1); c.run(0.25); report("legato: a glide without a new attack", std::fabs(1200 * std::log2(pitch(c.run(0.3)) / midi(72))) < 0.2);
    }
    // ---- levels
    for (int w = 0; w < 12; ++w) { Note a; a.set("oscwave", w).on(48); const Buf b = a.run(0.5); printf("   wave %2d open filter: peak %6.2f dB, rms %6.2f dB\n", w, dB(peak(b, 2000)), dB(rms(b, 2000))); }
    // ---- the filter: slope, corner, resonance
    for (int type = 0; type < 3; ++type)
    {
        auto gain = [&](double hz, double cut, double res) {      // a quiet sine through it
            Note a; a.set("oscwave", 11).set("lev1", 0.01).set("ftype", type).set("cutoff", std::log2(cut)).set("reso", res).on(69 + 12 * std::log2(hz / 440)); a.run(0.1); return dB(tone(a.run(0.2), hz) / 0.01); };
        const double pass = type == 0 ? gain(100, 1000, 0) : type == 1 ? gain(1000, 1000, 0) : gain(10000, 1000, 0);
        const double low = gain(8000, 1000, 0) - gain(4000, 1000, 0), high = gain(125, 1000, 0) - gain(250, 1000, 0);
        const double res = gain(1000, 1000, 100), wide = gain(1000, 1000, 0);
        const bool ok = type == 0 ? low < -32 && low > -38 : type == 1 ? low < -9 && high < -9 : high < -20 && high > -27;
        report(type == 0 ? "filter, low pass" : type == 1 ? "filter, band pass" : "filter, high pass", ok && res > wide + 6,
               num(pass) + " dB passes, " + num(low) + " dB for the octave above, " + num(high) + " below; at the corner " + num(wide) + ", res 100: " + num(res));
    }
    // ---- the analog filters: slope and corner of each type, and where they ring
    for (int m = 1; m < 5; ++m)
    {
        auto gain = [&](int type, double hz, double res) { Note a; a.set("oscwave", 11).set("lev1", 0.01).set("ftype", 3 * m + type).set("cutoff", std::log2(1000.0)).set("reso", res).on(69 + 12 * std::log2(hz / 440)); a.run(0.1); return dB(tone(a.run(0.2), hz) / 0.01); };
        const double low = gain(0, 100, 0), corner = gain(0, 1000, 0) - low, slope = gain(0, 16000, 0) - gain(0, 8000, 0), hp = gain(2, 1000, 0) - gain(2, 15000, 0), hslope = gain(2, 125, 0) - gain(2, 250, 0), bp = gain(1, 1000, 0) - std::max(gain(1, 500, 0), gain(1, 2000, 0));
        report(("analog filter " + std::to_string(m)).c_str(), std::fabs(corner + 3) < 0.6 && slope < -20 && slope > -25 && hslope > 19 - 45 && hslope < -19 && std::fabs(hp + 3) < 1.2 && bp > 1,
               num(low) + " dB passes, " + num(corner) + " at the cutoff, " + num(slope) + " an octave; HP " + num(hp) + ", " + num(hslope) + "; BP " + num(bp));
        Note a; a.set("oscwave", 11).set("lev1", 0.3).set("ftype", 3 * m).set("reso", 90).set("snapmask", 1).set("cutoff", std::log2(300.0)).on(48); a.run(0.2); const double ring = 69 + 12 * std::log2(a.v.v_cutnow * a.v.v_kpole / 440);
        report("... rings at a note of the scale", std::fabs(ring / 12 - std::round(ring / 12)) < 0.02, num(ring));
        Note b; b.set("oscwave", 11).set("a_at", 5).on(48); b.run(0.1); const double calm = jump(b.run(0.05)); b.set("ftype", 3 * m); const double sw = jump(b.run(0.05)); b.set("ftype", 3 * m + 2); double sw2 = jump(b.run(0.05)); b.set("ftype", 3 * m); sw2 = std::max(sw2, jump(b.run(0.05))); b.set("ftype", 0); sw2 = std::max(sw2, jump(b.run(0.05)));
        report("... and comes in without a click", sw < calm * 6 && sw2 < calm * 6, num(calm) + ", " + num(sw) + ", " + num(sw2));
    }
    // ---- the odd ones, 15 to 23: how loud, where their peaks are, that they ring and stop, and no click
    {
        const char* names[] = { "comb", "comb odd", "phaser 4", "phaser 8", "flanger", "flanger neg", "distressor", "vowel", "none" };
        auto level = [](int type, double res, double cut) { Note a; a.set("ftype", type).set("reso", res).set("cutoff", std::log2(cut)).on(45); a.run(0.1); const Buf b = a.run(0.6); return std::pair<double, double>(dB(rms(b)), dB(peak(b))); };
        for (int t = 0; t < 9; ++t)
        {
            std::string text; double most = -99, least = 99, top = -99;
            for (double res : { 0.0, 20.0, 60.0, 100.0 }) { for (double cut : { 300.0, 1000.0, 4000.0 }) { const auto l = level(15 + t, res, cut); most = std::max(most, l.first); least = std::min(least, l.first); top = std::max(top, l.second); text += num(std::round(l.first * 10) / 10) + " "; } text += "| "; }
            report(names[t], most < -2.5 && least > -24 && top < 8, text + "peak " + num(top) + " dB");
            Note b; b.set("oscwave", 11).set("a_at", 5).on(48); b.run(0.1); const double calm = jump(b.run(0.05)); b.set("ftype", 15 + t); double sw = jump(b.run(0.05)); b.set("ftype", 0); sw = std::max(sw, jump(b.run(0.05))); b.set("ftype", 22 - t); sw = std::max(sw, jump(b.run(0.05)));
            report("... comes in without a click", sw < calm * 8, num(calm) + ", " + num(sw));
            Note c; c.set("ftype", 15 + t).set("reso", 90).set("a_re", 20).on(48); c.run(0.3); c.off(); const Buf e = c.run(0.3); report("... is silent after the note", peak(e, 40000) == 0, num(peak(e, 40000)));
        }
        printf("   for comparison: Para %.1f, Juno %.1f, Prophet-5 %.1f dB at 1 kHz\n", level(0, 20, 1000).first, level(3, 20, 1000).first, level(9, 20, 1000).first);
        auto gain = [](int type, double hz, double cut, double res) { Note a; a.set("oscwave", 11).set("lev1", 0.01).set("ftype", type).set("cutoff", std::log2(cut)).set("reso", res).on(69 + 12 * std::log2(hz / 440)); a.run(0.3); return dB(tone(a.run(0.2), hz) / 0.01); };
        // the peaks: every multiple of the cutoff; every odd one
        report("comb: peaks at the harmonics", gain(15, 500, 500, 60) - gain(15, 750, 500, 60) > 10 && gain(15, 1000, 500, 60) - gain(15, 1250, 500, 60) > 10, num(gain(15, 500, 500, 60)) + ", between " + num(gain(15, 750, 500, 60)));
        report("comb odd: at the odd ones", gain(16, 500, 500, 60) - gain(16, 1000, 500, 60) > 10 && gain(16, 1500, 500, 60) - gain(16, 1000, 500, 60) > 8, num(gain(16, 500, 500, 60)) + ", between " + num(gain(16, 1000, 500, 60)));
        double best = -99, bestAt = 0; for (double hz = 490; hz <= 510; hz += 0.5) { const double g = gain(15, hz, 500, 100); if (g > best) { best = g; bestAt = hz; } } report("comb: in tune", std::fabs(1200 * std::log2(bestAt / 500)) < 4, num(bestAt) + " Hz for 500");
        for (int t = 2; t < 6; ++t)
        {
            // they move by themselves: a tone in the middle comes and goes
            Note a; a.set("oscwave", 11).set("ftype", 15 + t).set("cutoff", std::log2(1500.0)).set("reso", 50).on(84); a.run(0.1); double lo = 99, hi = -99; for (int i = 0; i < 40; ++i) { const double g = dB(rms(a.run(0.1))); lo = std::min(lo, g); hi = std::max(hi, g); }
            report((std::string(names[t]) + ": moves").c_str(), hi - lo > 6, num(lo) + " to " + num(hi) + " dB");
        }
        {
            // the distressor: a soft and a loud note come closer
            auto out = [](double res, double lev) { Note a; a.set("ftype", 21).set("reso", res).set("cutoff", 14).set("lev1", lev).on(45); a.run(0.3); return dB(rms(a.run(0.2))); };
            const double range = out(70, 1) - out(70, 0.1); report("distressor: 20 dB become few", range > 0 && range < 5, num(range) + " dB");
        }
        {
            std::string text; bool ok = true; const double cut[] = { 200, 447, 1000, 2236, 5000 }, f1[] = { 300, 500, 730, 530, 270 };
            for (int v = 0; v < 5; ++v) { const double at = gain(22, f1[v], cut[v], 80), off = gain(22, f1[v] * 1.45, cut[v], 80); ok = ok && at > off + 3; text += num(std::round(at - off)) + " "; }
            report("vowel: the first formant of U O A E I", ok, text + "dB over what is beside it");
        }
    }
    // ---- drive, tone and mud, against MONO's: the same note without them goes through MONO's
    for (int type = 0; type < 11; ++type)
    {
        double worst = 0;
        for (double db : { 1.5, 9.0, 30.0 })
        {
            Note a, b; b.set("dtype", type).set("drive", db); a.on(40); b.on(40); Saturator s;
            for (int i = 0; i < 30000; ++i) { const double x = s.process(float(a.next()), float(db), type, SR), y = b.next(); worst = std::max(worst, std::fabs(x - y)); }
        }
        report(("drive " + std::to_string(type) + " as MONO's").c_str(), worst < 2e-3, num(worst));
    }
    for (double t : { -60.0, 70.0 })
    {
        Note a, b; b.set("dtone", t); a.on(40); b.on(40); ToneShelf s; double worst = 0;
        for (int i = 0; i < 30000; ++i) { const double x = s.process(a.next(), coefG(1500, SR), t > 0 ? std::pow(10, 0.12 * t / 20) : 1, coefG(20000 * std::pow(0.02, -t / 100), SR), t < 0); worst = std::max(worst, std::fabs(x - b.next())); }
        report("drive tone", worst < 1e-6, num(worst));
    }
    {
        Note a, b; b.set("mud", -12); a.on(40); b.on(40); Bell s; s.set(300, -12, 1, SR); double worst = 0;
        for (int i = 0; i < 30000; ++i) worst = std::max(worst, std::fabs(s.process(a.next()) - b.next()));
        report("mud", worst < 1e-6, num(worst));
    }
    // ---- envelopes against MONO's
    {
        double worst = 0;
        for (int k = 0; k < 6; ++k)
        {
            Note a; const float at = k * 7.0f, de = 60 + k * 30.0f, su = k * 0.17f, re = 5 + k * 40.0f, c = k * 0.3f - 0.8f;
            a.set("a_at", at).set("a_de", de).set("a_su", su * 100).set("a_re", re).set("a_ca", c * 100).set("a_cd", -c * 100).set("a_cr", c * 50).on(40);
            Envelope e; e.trigger();
            for (int i = 0; i < 20000; ++i)
            {
                if (i == 9000) { a.off(); e.release(); }
                for (int n = 0; n < 16; ++n) a.next();
                if (i == 9000 || i < 3) { for (int n = 0; n < 16; ++n) e.process(SR, at, de, su, re, c, -c, c * 0.5f, false); continue; }
                float y = 0; for (int n = 0; n < 16; ++n) y = e.process(SR, at, de, su, re, c, -c, c * 0.5f, false);
                worst = std::max(worst, std::fabs(a.v.v_av - double(y)));
            }
        }
        report("envelopes as MONO's", worst < 0.02, num(worst));
        Note b; b.set("a_re", 100).on(48); b.run(0.1); b.off(); double t = 0; while (b.out[0] != 0 && t < 1) { b.next(); t += 1 / SR; }
        report("the voice says when it is over", std::fabs(t - 0.15) < 0.005, num(t * 1000) + " ms after the key");
        Note c; c.set("a_de", 100).set("a_su", 0).set("oneshot", 1).set("a_re", 30).on(48); c.run(0.3); report("... and by itself without a sustain", c.out[0] == 0);
    }
    // ---- LFOs
    {
        float p[kLfoPoints] = { float(lfoPack(0, 10, 0)), float(lfoPack(200, 100, 3)), float(lfoPack(300, 40, -3)), float(lfoPack(300, 80, 0)), float(lfoPack(768, 0, 4)) };
        LfoShape shape; shape.set(p); double worst = 0;
        Note a; std::copy(p, p + kLfoPoints, a.shared.x.begin() + kLfoPoints); a.lfo(1, 21, 1, 100, 1); a.set("oscwave", 11).on(60);   // 2 Hz, Retrig
        for (int i = 0; i < 12000; ++i) { const double x = std::fmod(a.v.v_hms * 0.002, 1); for (int n = 0; n < 16; ++n) a.next(); if (i > 100 && x > 0.01 && std::fabs(x - 300.0 / 768) > 0.02) worst = std::max(worst, std::fabs(a.v.d_lout.x[1] - shape.at(x))); }
        report("a drawn LFO", worst < 0.05, num(worst) + " (it is smoothed over 1 ms)");
        Note b; b.lfo(0, 3, 0, 100, 2); b.shared.x[TIME] = 9; b.set("p_mono", 0).set("oscwave", 11).on(60); b.run(0.002); report("an LFO starts at its place in the song", std::fabs(b.v.d_lpos.x[0] - 0) < 1 && std::fabs(b.v.d_lout.x[0] - 0.5) < 0.02, num(b.v.d_lout.x[0]));
        Note c; c.lfo(0, 8, 2, 100, 2); c.set("oscwave", 11).on(60); const Buf x = c.run(0.55); report("Envelope mode plays once", peak(x, size_t(0.52 * SR)) < 1e-3 * peak(x));
    }
    {   // an LFO moves each destination as a row of the matrix does
        std::string bad;
        for (int to = 1; to < DESTS; ++to)
        {
            if (to == DEST_OSC_LEVEL || to == DEST_VOLUME || to == DEST_OSC_PHASE || to == DEST_LFO_TIME || (to >= LFO_DEPTH && to < LFO_DEPTH + 15)) continue;      // the levels, the phase and LFO Time have ways of their own; the depths: below
            Note a, b; for (Note* n : { &a, &b }) n->set("lev2", 0.5).set("filenv", 20).set("p_rand", 1).set("oscwave", 4);
            for (int i = 0; i < 32; ++i) a.shared.x[size_t(i)] = i < 2 ? float(1 + i * 768 * 2121 + 100 * 21 + 10) : 0;       // a flat line at the top
            a.lfo(0, 8, 0, 40, to); b.row(0, 6, to, 40); a.on(50); b.on(50); double worst = 0; for (int i = 0; i < 9000; ++i) worst = std::max(worst, std::fabs(a.next() - b.next()));
            if (worst > 1e-6) bad += " " + std::to_string(to) + ":" + num(worst);
        }
        report("an LFO reaches every destination", bad.empty(), bad);
    }
    // ---- the matrix
    {
        Note a; a.row(0, 4, 1, 12); a.set("oscwave", 11).on(60, 127); a.run(0.05); report("Velocity to Pitch, 12 is 12 semitones", std::fabs(1200 * std::log2(pitch(a.run(0.3)) / midi(72))) < 0.2);
        Note b; b.row(6, 7, DEST_VOLUME, -100); b.shared.x[CHANNELS + 1] = 1; b.on(60); report("Mod Wheel to Volume, -100 %", peak(b.run(0.1), 1000) < 1e-6);
    }
    // ---- clicks
    {
        Note a; a.set("oscwave", 11).set("a_at", 5).on(48); a.run(0.1); const double calm = jump(a.run(0.1)); a.on(55); const double steal = jump(a.run(0.05));
        a.off(); const double rel = jump(a.run(0.1));
        report("a stolen voice and a release don't click", steal < calm * 4 && rel < calm * 2, num(calm) + ", stolen " + num(steal) + ", released " + num(rel));
    }
    // ---- unison, osc 2, sub, spread
    {
        bool ok = true; double least = 1e9, most = 0;
        for (int m = 0; m < 8; ++m) { Note a; a.set("umode", m).set("uvoices", 8).set("uphase", 40).on(45); const double r = rms(a.run(0.6), 9000); ok = ok && std::isfinite(r); least = std::min(least, r); most = std::max(most, r); }
        report("the unison modes keep the level", ok && most / least < 4, num(dB(least)) + " to " + num(dB(most)) + " dB");
        Note b; b.set("oscwave", 11).set("lev1", 0).set("lev2", 1).set("semi2", 7).on(60); b.run(0.05); report("osc 2, 7 semitones up", std::fabs(1200 * std::log2(pitch(b.run(0.3)) / midi(67))) < 0.2);
        Note c; c.set("oscwave", 11).set("lev1", 0).set("levsub", 1).on(60); c.run(0.05); report("sub, an octave down", std::fabs(1200 * std::log2(pitch(c.run(0.3)) / midi(48))) < 0.2);
        Note d; d.set("spread", 100).set("p_slot", 2); const int key[] = { 65, 61, 70 }; for (int i = 0; i < 3; ++i) { d.shared.x[size_t(NOTES + i)] = float(key[i]); d.shared.x[size_t(NOTES + 8 + i)] = 1; } d.on(60); double l = 0, r = 0; for (int i = 0; i < 20000; ++i) { d.next(); l += std::fabs(d.out[1]); r += std::fabs(d.out[2]); }
        report("spread: the lowest note is on the left", r < l * 1e-6);
    }
    // ---- cutoff scale: C major, 1000 Hz goes to B5 or C6
    {
        Note a; a.set("cutoff", std::log2(1000.0)).set("snapmask", 0xAB5).on(60); a.run(0.05); const double n = 69 + 12 * std::log2(a.v.v_cutnow / 440);
        report("cutoff in a scale", std::fabs(n - 83) < 0.01, num(n));
    }
    // ---- the bands on the knobs: what the voice says about each, place + 128 x colour, 100 = nothing moves it
    {
        auto slot = [](Note& a, const std::string& n) { for (int i = 0; i < METER_COUNT; ++i) if (n == METER_NAMES[i]) return int(a.shared.x[size_t(METERS_AT + 2 + i)]); printf("no meter %s\n", n.c_str()); exit(2); };
        auto shown = [](Note& a) { int n = 0; for (int i = 0; i < METER_COUNT; ++i) n += int(a.shared.x[size_t(METERS_AT + 2 + i)]) != 100; return n; };
        auto flag = [](Note& a) { return a.shared.x[METERS_AT + 1]; };
        auto place = [](double x, double lo, double hi, double ex) { return int(std::floor(std::pow(std::min(1.0, std::max(0.0, (x - lo) / (hi - lo))), 1 / ex) * 99 + 0.5)); };
        { Note a; a.on(60); a.run(0.05); report("bands: none by itself", shown(a) == 0 && flag(a) == 0 && a.shared.x[METERS_AT] == 1, std::to_string(shown(a))); }
        {
            Note a; a.set("cutoff", std::log2(1000.0)).lfo(2, 10, 0, 50, DEST_UNI_PHASE); a.on(60); int lo = 999, hi = -1, dst = -1, others = 0;      // one knob follows it, in the colour of LFO 3
            for (int k = 0; k < 40; ++k) { a.run(0.02); for (int i = 0; i < METER_COUNT; ++i) { const int v = int(a.shared.x[size_t(METERS_AT + 2 + i)]); if (v == 100) continue; if (v / 128 != 3) ++others; if (dst < 0) dst = i; if (i != dst) ++others; lo = std::min(lo, v % 128); hi = std::max(hi, v % 128); } }
            report("bands: an LFO moves one, in its colour", dst >= 0 && others == 0 && hi - lo > 10 && hi < 100 && flag(a) == 1, (dst < 0 ? "none" : METER_NAMES[dst]) + std::string(" ") + std::to_string(lo) + ".." + std::to_string(hi));
        }
        {
            Note a; a.set("cutoff", std::log2(200.0)).set("filenv", 24).set("f_at", 0).set("f_su", 100); a.on(60); a.run(0.06); const int v = slot(a, "Cutoff Hz");
            report("bands: the filter envelope on the cutoff", v / 128 == 10 && std::abs(v % 128 - place(a.v.v_cutnow, 20, 20000, 4)) <= 1 && v % 128 > place(200, 20, 20000, 4) + 5, std::to_string(v % 128) + ", at rest " + std::to_string(place(200, 20, 20000, 4)));
            for (int note : { 40, 80 })
            {   // key tracking and velocity set where a note starts from; the band is what moves, so the envelope's goes up from the knob on every note
                Note b; b.set("cutoff", std::log2(364.0)).set("filenv", 46).set("filkey", 100).set("filvel", 50).set("f_at", 5).set("f_de", 150).set("f_su", 0).on(note, 70); const int rest = place(364, 20, 20000, 4); int least = 999, most = 0;
                for (int k = 0; k < 60; ++k) { b.run(0.02); const int q = slot(b, "Cutoff Hz"); least = std::min(least, q % 128); most = std::max(most, q % 128); if (q / 128 != 10) least = -1; }
                report(("bands: the envelope's goes up, note " + std::to_string(note)).c_str(), least == rest && most > rest + 15, std::to_string(least) + ".." + std::to_string(most) + ", the knob " + std::to_string(rest));
            }
            a.lfo(0, 10, 0, 90, CUTOFF_DEST); a.run(0.05); report("bands: the strongest gives the colour", slot(a, "Cutoff Hz") / 128 == 1, std::to_string(slot(a, "Cutoff Hz") / 128));
        }
        { Note a; a.set("q_depth", 12).set("q_at", 0).set("q_su", 100); a.on(60); a.run(0.06); const int v = slot(a, "Tune"); report("bands: the pitch envelope on the tuning", v / 128 == 11 && v % 128 == 99, std::to_string(v % 128)); }
        {
            // two voices, one buffer~: the newest note's show; when it is over the other goes on, and at the end nothing is left
            Note a, b; b.v.d_lfob = a.v.d_lfob; a.lfo(0, 10, 0, 50, CUTOFF_DEST); auto both = [&](double t) { for (int i = 0; i < int(t * SR); ++i) { a.next(); b.next(); } }; const float& owner = a.shared.x[METERS_AT];
            a.set("a_re", 5); b.set("a_re", 5); a.on(60); both(0.03); const float first = owner; b.trig = 1; b.on(64); both(0.03); const float second = owner; b.off(); both(0.1); const float third = owner; const bool lit = shown(a) == 1; a.off(); both(0.1);
            report("bands: the newest note's, then none", first == 1 && second == 2 && third == 1 && lit && owner == 0 && flag(a) == 0 && shown(a) == 0, num(first) + " " + num(second) + " " + num(third) + " " + num(owner));
        }
    }
    // ---- the depths as destinations: with the velocity at 127 a row adds just its amount, from the first sample on
    {
        auto same = [](const char* name, std::function<void(Note&)> f, std::function<void(Note&)> g) { Note a, b; f(a); g(b); a.on(50, 127); b.on(50, 127); double worst = 0, sum = 0; for (int i = 0; i < 60000; ++i) { const double x = a.next(); sum += std::fabs(x); worst = std::max(worst, std::fabs(x - b.next())); } report(name, worst < 1e-6 && sum > 100, num(worst)); };
        auto differ = [](const char* name, std::function<void(Note&)> f) { Note a, b; f(a); a.on(50, 127); b.on(50, 127); double worst = 0; for (int i = 0; i < 60000; ++i) worst = std::max(worst, std::fabs(a.next() - b.next())); report(name, worst > 0.05, num(worst)); };
        for (int l = 0; l < 8; ++l) same(("depth of LFO " + std::to_string(l + 1)).c_str(), [l](Note& a) { a.lfo(l, 10, 0, 0, 1); a.row(0, 4, LFO_DEPTH + l, 60); }, [l](Note& a) { a.lfo(l, 10, 0, 60, 1); });
        for (int r = 0; r < 7; ++r) same(("amount of row " + std::to_string(r + 1)).c_str(), [r](Note& a) { a.row(r, 4, 1, 10); a.row(r == 3 ? 2 : 3, 4, LFO_DEPTH + 8 + r, 40); }, [r](Note& a) { a.row(r, 4, 1, 50); });
        same("no more than 100 %", [](Note& a) { a.lfo(0, 10, 0, 80, 1); a.row(0, 4, LFO_DEPTH, 90); }, [](Note& a) { a.lfo(0, 10, 0, 100, 1); });
        same("down to nothing", [](Note& a) { a.lfo(0, 10, 0, 40, 1); a.row(0, 4, LFO_DEPTH, -40); }, [](Note&) {});
        differ("LFO 2 brings in LFO 1", [](Note& a) { a.lfo(0, 14, 0, 0, 1); a.lfo(1, 8, 0, 100, LFO_DEPTH); });
        differ("LFO 1 brings in LFO 2", [](Note& a) { a.lfo(1, 14, 0, 0, 1); a.lfo(0, 8, 0, 100, LFO_DEPTH + 1); });
        differ("LFO 1 brings in a row", [](Note& a) { a.row(2, 4, 1, 0); a.lfo(0, 8, 0, 100, LFO_DEPTH + 10); });
        Note c; c.set("cutoff", std::log2(500.0)).lfo(0, 10, 0, 0, CUTOFF_DEST); c.row(0, 4, LFO_DEPTH, 50); c.on(50, 127); c.run(0.08); int hue = -1; for (int i = 0; i < METER_COUNT; ++i) if (std::string("Cutoff Hz") == METER_NAMES[i]) hue = int(c.shared.x[size_t(METERS_AT + 2 + i)]) / 128;
        report("... and the band of what it moves shows", hue == 1, std::to_string(hue));
        // no filter: the wave as it is, whatever the knobs say
        Note d, e; d.set("ftype", 23).set("cutoff", 5).set("reso", 100).on(45); e.set("ftype", 23).on(45); Note f; f.on(45); d.run(0.1); e.run(0.1); f.run(0.1); const Buf x = d.run(0.3), y = e.run(0.3), z = f.run(0.3);
        double worst = 0; for (size_t i = 0; i < x.size(); ++i) worst = std::max(worst, std::fabs(x[i] - y[i])); report("no filter: the knobs do nothing", worst < 1e-9, num(dB(rms(x))) + " dB, open Para " + num(dB(rms(z))) + " dB");
    }
    // ---- the amounts for a cutoff and the HP are semitones, of an LFO and of the matrix
    {
        std::string bad, text; const char* par[] = { "cutoff", "cutoff_2" }; const int to[] = { DEST_CUTOFF, DEST_F2_CUTOFF };
        for (int k = 0; k < 2; ++k) for (double st : { 7.0, 24.0, 60.0 }) for (int how = 0; how < 2; ++how)
        {
            Note a; a.set("ftype_2", 0).set("filenv", 0).set(par[k], std::log2(200.0)); if (how) a.row(0, 4, to[k], st); else a.lfo(0, 10, 0, st, to[k]);
            a.on(60, 127); double hi = -1; for (int i = 0; i < 1000; ++i) { a.run(0.002); hi = std::max(hi, std::log2(double(k ? a.v.v_cutnow_2 : a.v.v_cutnow))); }
            const double got = 12 * (hi - std::log2(200.0)); text += num(got) + " "; if (std::fabs(got - st) > 0.5) bad += " " + std::to_string(k) + "/" + num(st);
        }
        report("filter amounts are semitones", bad.empty(), text + bad);
    }
    // ---- so are the other units: the amount is what the knob would be turned by
    {
        struct U { const char* text; int to; double amount; const char* par; double from; } const all[] = {
            { "dB of drive", DEST_DRIVE, 12, "drive", 6 }, { "dB of mud", DEST_MUD, -9, "mud", -6 }, { "st of filter envelope", DEST_FILTER_ENV, 24, "filenv", 12 }, { "st of pitch envelope", DEST_PITCH_DEPTH, 7, "q_depth", 5 },
            { "degrees of phase", DEST_OSC_PHASE, 90, "ophase", 45 }, { "degrees of unison phase", DEST_UNI_PHASE, 90, "uphase", 45 }, { "cents of detune", DEST_UNI_DETUNE, 20, "udetune", 10 }, { "waves", DEST_WAVE, 3, "oscwave", 2 }, { "st of osc 2", DEST_O2_TUNE, 7, "semi2", 5 } };
        for (const U& q : all)
        {
            Note a, b, c; double far = 0, moved = 0; for (Note* n : { &a, &b, &c }) { n->set("lev2", 0.7).set("cutoff", 8).set("f_su", 100).set("umode", 2).set("uvoices", 4).set("drive", 3).set(q.par, q.from); }
            a.row(0, 4, q.to, q.amount); b.set(q.par, q.from + q.amount); a.on(48, 127); b.on(48, 127); c.on(48, 127);
            for (int i = 0; i < 24000; ++i) { const double x = b.next(); far = std::max(far, std::fabs(a.next() - x)); moved = std::max(moved, std::fabs(c.next() - x)); }
            report((std::string("amounts are ") + q.text).c_str(), far < 0.02 * moved && moved > 1e-3, num(far) + " off, of " + num(moved));
        }
    }
    // ---- the high pass at the end: off at 20 Hz, 3 dB down at its frequency, 6 dB per octave below, and for the whole sound, drive and all
    {
        auto gain = [](double hz, double cut, double drive) { auto one = [&](double c) { Note a; a.set("oscwave", 11).set("lev1", 0.3).set("ftype", 23).set("dtype", 0).set("drive", drive).set("hpcut", std::log2(c)).on(69 + 12 * std::log2(hz / 440)); a.run(0.3); return dB(tone(a.run(0.3), hz)); }; return one(cut) - one(20); };
        const double at = gain(400, 400, 0), low = gain(50, 400, 0) - gain(100, 400, 0), up = gain(6000, 400, 0), driven = gain(400, 400, 12);
        report("high pass at the end", std::fabs(at + 3) < 0.1 && std::fabs(low + 6) < 0.4 && std::fabs(up) < 0.1 && std::fabs(driven + 3) < 0.1, num(at) + " dB at it, " + num(low) + " an octave, " + num(up) + " above, driven " + num(driven));
        Note a, b; b.set("hpcut", std::log2(20.0)); a.on(30); b.on(30); double worst = 0; for (int i = 0; i < 50000; ++i) worst = std::max(worst, std::fabs(a.next() - b.next())); report("... and nothing at 20 Hz", worst < 1e-12, num(worst));
        Note c; c.set("oscwave", 11).set("a_at", 5).on(48); c.run(0.1); const double calm = jump(c.run(0.05)); c.set("hpcut", std::log2(500.0)); double sw = jump(c.run(0.05)); c.set("hpcut", std::log2(20.0)); sw = std::max(sw, jump(c.run(0.05))); report("... comes in without a click", sw < calm * 2, num(calm) + ", " + num(sw));
        Note d; d.set("hpcut", std::log2(60.0)).set("a_re", 5).on(30); d.run(0.3); d.off(); const Buf e = d.run(0.3); report("... silent when the voice stops", peak(e, size_t(0.053 * SR)) < 1e-4, num(peak(e, size_t(0.053 * SR))));
    }
    // ---- the second filter
    {
        typedef std::function<void(Note&)> F; auto worst = [](F f, F g, double by = 1) { Note a, b; f(a); g(b); a.on(50, 90); b.on(50, 90); double w = 0, sum = 0; for (int i = 0; i < 40000; ++i) { const double x = a.next(); sum += std::fabs(x); w = std::max(w, std::fabs(x * by - b.next())); } return sum > 100 ? w : 99; };
        const char* one[] = { "ftype", "cutoff", "reso", "filfm", "filenv", "filvel", "filkey", "snapmask", "filsat" }; const double at[] = { 0, 9, 60, 30, 30, 40, 70, 0xAB5, 45 };
        double same = 0; std::string text;      // the same settings in either, beside None in the other
        for (int type : { 0, 1, 2, 3, 7, 11, 12, 15, 17, 19, 21, 22 }) { const double w = worst([&](Note& a) { a.set("lev2", 0.3).set("semi2", 7); for (int k = 0; k < 9; ++k) a.set(one[k], at[k]); a.set("ftype", type).set("froute", 1); }, [&](Note& b) { b.set("lev2", 0.3).set("semi2", 7).set("ftype", 23); for (int k = 0; k < 9; ++k) b.set((std::string(one[k]) + "_2").c_str(), at[k]); b.set("ftype_2", type).set("froute", 1); }); same = std::max(same, w); text += num(w) + " "; }
        report("filter 2 is filter 1", same < 1e-9, text);
        const int mine[] = { DEST_CUTOFF, DEST_RESONANCE, DEST_FILTER_FM, DEST_FILTER_SAT, DEST_FILTER_ENV, DEST_FILTER_VEL, DEST_FILTER_KEY }, theirs[] = { DEST_F2_CUTOFF, DEST_F2_RESONANCE, DEST_F2_FM, DEST_F2_SAT, DEST_F2_ENV, DEST_F2_VEL, DEST_F2_KEY }; text = ""; bool ok = true;
        for (int k = 0; k < 7; ++k) { const double w = worst([&](Note& a) { a.set("cutoff", 9).set("filenv", 20).set("reso", 30).set("froute", 1); a.lfo(0, 10, 0, 45, mine[k]); }, [&](Note& b) { b.set("ftype", 23).set("ftype_2", 0).set("cutoff_2", 9).set("filenv_2", 20).set("reso_2", 30).set("froute", 1); b.lfo(0, 10, 0, 45, theirs[k]); }); ok = ok && w < 1e-9; text += num(w) + " "; }
        report("... with destinations of its own", ok, text);
        const F lp = [](Note& a) { a.set("cutoff", 9.5).set("reso", 50); }, both = [](Note& a) { a.set("cutoff", 9.5).set("reso", 50).set("ftype_2", 0).set("cutoff_2", 9.5).set("reso_2", 50).set("froute", 1); };
        report("in parallel two equal ones add up", worst(lp, both, 1.2) < 1e-9);
        const F dry = [](Note& a) { a.set("cutoff", 9.5).set("reso", 50).set("froute", 1); }; report("in parallel None is the dry sound", worst(lp, dry, 0.6) > 0.1);
        auto gain = [](double hz, bool two) { Note a; a.set("oscwave", 11).set("lev1", 0.01).set("cutoff", std::log2(1000.0)).on(69 + 12 * std::log2(hz / 440)); if (two) a.set("ftype_2", 0).set("cutoff_2", std::log2(1000.0)); a.run(0.1); return dB(tone(a.run(0.2), hz) / 0.01); };
        const double g1 = gain(4000, false) - gain(100, false), g2 = gain(4000, true) - gain(100, true), level = gain(100, true) - gain(100, false); report("in series they cut twice as much", std::fabs(g2 - 2 * g1) < 0.5 && std::fabs(level) < 3, num(g1) + ", " + num(g2) + " dB; below them " + num(level) + " dB louder");
        for (int type : { 0, 6, 15, 18, 21, 22 })
        {
            Note b; b.set("oscwave", 11).set("a_at", 5).on(48); b.run(0.1); const double calm = jump(b.run(0.05)); double sw = 0;
            for (auto step : { std::pair<const char*, double>("ftype_2", type), { "froute", 1 }, { "froute", 0 }, { "ftype", 21 }, { "ftype_2", 23 }, { "froute", 1 }, { "froute", 0 }, { "ftype", 0 } }) { b.set(step.first, step.second); const Buf q = b.run(0.05); sw = std::max(sw, jump(q)); }
            report("... and come in without a click", sw < calm * 8, num(calm) + ", " + num(sw));
            for (int r = 0; r < 2; ++r) for (int first : { 0, 15, 21 }) { Note c; c.set("ftype", first).set("ftype_2", type).set("froute", r).set("reso", 90).set("reso_2", 90).set("a_re", 20).on(48); c.run(0.2); c.off(); const Buf e = c.run(0.15); if (peak(e, 25000) > 1e-9) report("... are silent after the note", false, std::to_string(first) + " " + std::to_string(type) + " " + num(peak(e, 25000))); if (c.v.v_f2on == 0) report("filter 2 works", false); }
        }
        Note d; d.on(50); d.run(0.1); report("filter 2 rests while it is None", d.v.v_f2on == 0); d.set("froute", 1); d.run(0.1); d.set("froute", 0); d.run(0.1); report("... and again afterwards", d.v.v_f2on == 0);
        Note e; e.set("ftype_2", 0).set("cutoff_2", 9).set("filenv_2", 40).set("f_at", 0).set("f_su", 100).set("filenv", 0).on(60); e.run(0.06); int one_ = 0, two_ = 0; for (int i = 0; i < METER_COUNT; ++i) { const int q = int(e.shared.x[size_t(METERS_AT + 2 + i)]); if (std::string("Cutoff Hz") == METER_NAMES[i]) one_ = q; if (std::string("F2 Cutoff Hz") == METER_NAMES[i]) two_ = q; }
        report("filter 2 has bands of its own", one_ == 100 && two_ / 128 == 10, std::to_string(one_) + " " + std::to_string(two_));
    }
    // ---- saturation: harmonics that a sine has not, more of them the further it goes, about as loud, and no steps
    {
        std::string bad, text;
        for (int type = 0; type < 24; ++type)
        {
            const double cut = type % 3 == 2 && type < 15 ? 150 : 600; double was = -200;
            for (double s : { 0.0, 50.0, 100.0 })
            {
                Note a; a.set("oscwave", 11).set("ftype", type).set("cutoff", std::log2(cut)).set("reso", 20).set("filsat", s).on(48); a.run(0.3); const Buf b = a.run(0.4); double h = 0; for (int k = 2; k < 8; ++k) h += std::pow(tone(b, midi(48) * k), 2);
                const double thd = dB(std::sqrt(h) / tone(b, midi(48))); if (thd < was + 0.5 && !(type == 21 && s > 0)) bad += " " + std::to_string(type) + ":" + num(was) + ">" + num(thd); was = thd; if (s == 100 && (type % 3 == 0 || type > 14)) text += num(std::round(thd)) + " ";
            }
            Note c; c.set("oscwave", 11).set("ftype", type).set("cutoff", std::log2(cut)).on(48); c.run(0.2); c.run(0.02); const double calm = jump(c.run(0.03)); c.set("filsat", 60); const double sw = jump(c.run(0.05)); if (sw > calm * 12 && sw > 0.03) bad += " click " + std::to_string(type) + " " + num(calm) + " " + num(sw);
        }
        report("saturation in every filter", bad.empty(), text + "dB of harmonics" + bad);
    }
    // ---- anything goes: random settings at three sample rates stay finite and below a sane level
    {
        std::mt19937 rnd(7); auto u = [&](double a, double b) { return std::uniform_real_distribution<double>(a, b)(rnd); };
        struct R { const char* n; double lo, hi; bool whole; }; static const R knobs[] = {
            { "oscwave", 0, 11, true }, { "lev1", 0, 2, false }, { "lev2", 0, 2, false }, { "levsub", 0, 2, false }, { "tune", -12, 12, false }, { "ophase", 0, 360, true }, { "semi2", -12, 12, true }, { "sync2", 0, 1, true },
            { "fm2", 0, 100, false }, { "xmod", 0, 100, false }, { "am2", 0, 100, false }, { "umode", 0, 7, true }, { "uvoices", 2, 8, true }, { "spread", 0, 100, false }, { "ftype", 0, 23, true }, { "cutoff", 4, 14.6, false },
            { "reso", 0, 100, false }, { "filfm", 0, 100, false }, { "filenv", 0, 96, false }, { "filvel", 0, 100, false }, { "filkey", 0, 100, false }, { "dtype", 0, 10, true }, { "drive", 0, 36, false }, { "dtone", -100, 100, false },
            { "dpost", 0, 1, true }, { "mud", -24, 0, false }, { "hpcut", 4.4, 11, false },
            { "ftype_2", 0, 23, true }, { "cutoff_2", 4, 14.6, false }, { "reso_2", 0, 100, false }, { "filfm_2", 0, 100, false }, { "filenv_2", 0, 96, false }, { "filvel_2", 0, 100, false }, { "filkey_2", 0, 100, false }, { "snapmask_2", 0, 4095, true }, { "froute", 0, 1, true }, { "filsat", 0, 100, false }, { "filsat_2", 0, 100, false }, { "a_at", 0, 50, false }, { "f_at", 0, 100, false }, { "q_depth", -48, 48, false }, { "subwave", 0, 1, true }, { "snapmask", 0, 4095, true } };
        double most = 0; bool ok = true; int bad = -1;
        for (int k = 0; k < 400; ++k)
        {
            Note a(k % 3 == 0 ? 176400 : k % 3 == 1 ? 192000 : 384000);
            for (const R& r : knobs) a.set(r.n, r.whole ? double(int(u(r.lo, r.hi + 0.999))) : u(r.lo, r.hi));
            for (int l = 0; l < 8; ++l) if (u(0, 1) < 0.4) a.lfo(l, int(u(0, 25)), int(u(0, 3)), u(-100, 100), int(u(0, DESTS)));
            for (int i = 0; i < 7; ++i) if (u(0, 1) < 0.5) a.row(i, int(u(0, 11)), int(u(0, DESTS)), u(-100, 100));
            a.on(u(12, 110), u(1, 127)); const Buf b = a.run(0.08); if (k % 2) a.on(u(12, 110)); else a.off(); const Buf c = a.run(0.08);
            for (int i = 0; i < METER_COUNT; ++i) { const int q = int(a.shared.x[size_t(METERS_AT + 2 + i)]); ok = ok && q >= 0 && q <= 99 + 12 * 128 + 1 && q % 128 <= 100; }
            const double m = std::max(peak(b), peak(c)); most = std::max(most, m); for (double x : b) ok = ok && std::isfinite(x); for (double x : c) ok = ok && std::isfinite(x);
            if ((!ok || m > 60) && bad < 0) bad = k;
        }
        report("400 random sounds stay finite", ok && most < 60, "peak " + num(most) + (bad >= 0 ? ", first in " + std::to_string(bad) : ""));
    }
    // ---- time
    for (int k = 0; k < 7; ++k)
    {
        Note a; if (k == 6) a.set("ftype", 12).set("ftype_2", 12); else if (k > 3) a.set("ftype", k == 4 ? 18 : 22); else if (k == 3) a.set("ftype", 12).set("reso", 80); else if (k) a.set("lev2", 1).set("filfm", 20).set("drive", 6); if (k == 2) { a.set("umode", 2).set("uvoices", 8); for (int l = 0; l < 8; ++l) a.lfo(l, 10, 0, 20, l + 1); }
        a.on(48); const auto t = std::chrono::steady_clock::now(); double sum = 0; for (int i = 0; i < int(SR); ++i) sum += a.next();
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
        printf("   %s: %.1f %% of a core for a voice%s\n", k == 0 ? "one oscillator" : k == 1 ? "two, FM and drive" : k == 2 ? "8 x unison and all LFOs"   : k == 3 ? "one oscillator, Minimoog filter" : k == 4 ? "one oscillator, phaser 8" : k == 5 ? "one oscillator, vowel" : "one oscillator, two Minimoog filters", s * 100, sum == 12345 ? "!" : "");
    }
    printf(failures ? "%d FAILED\n" : "all passed\n", failures);
    return failures != 0;
}
