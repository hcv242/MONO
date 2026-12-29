// SPDX-License-Identifier: GPL-3.0-only
// The filters of MonoFx.hpp: what they do to the spectrum, their level beside the others, that they stay sane, and their cost.
#include "../plugins/MONO/MonoDSP.hpp"
#include <chrono>
#include <complex>
#include <cstdio>
#include <functional>
#include <string>
using namespace mono;
static int failures = 0;
static void report(const std::string& n, bool ok, const std::string& more = "") { std::printf("%-34s %s  %s\n", n.c_str(), more.c_str(), ok ? "ok" : "FAIL"); if (!ok) ++failures; }
static const double osr = 192000;
typedef std::vector<double> D;
// the answer to a small click, and its level at a frequency in dB
static D click(int type, double fc, double res, double secs = 1) { FxFilters f; f.setSampleRate(osr); D y(size_t(osr * secs)); for (size_t i = 0; i < y.size(); ++i) y[i] = f.process(i == 0 ? 1e-3 : 0, type, fc, res, osr) * 1e3; return y; }
static double db(const D& y, double hz) { std::complex<double> s = 0, w = std::polar(1.0, -2 * M_PI * hz / osr), p = 1; for (double v : y) { s += v * p; p *= w; } return 20 * std::log10(std::abs(s) + 1e-12); }
static std::string fmt(std::initializer_list<double> v) { std::string s; char t[32]; for (double x : v) { std::snprintf(t, sizeof t, "%.1f ", x); s += t; } return s; }
static std::vector<float> play(const std::function<void(Engine&)>& set, double secs = 0.6, double sr = 48000, int note = 40)
{
    Engine e; e.setSampleRate(sr); e.params[pWave] = kWaveFatSaw; e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterEnvAmt] = 0; e.params[pPhaseReset] = 1; set(e);
    std::vector<float> x(size_t(sr * secs)); e.noteOn(note, 110); for (size_t i = 0; i < x.size(); i += 64) e.render(x.data() + i, uint32_t(std::min<size_t>(64, x.size() - i))); return x;
}
static double rms(const std::vector<float>& x, size_t a = 0) { double s = 0; for (size_t i = a; i < x.size(); ++i) s += double(x[i]) * x[i]; return std::sqrt(s / double(x.size() - a)); }

int main()
{
    {   D p = click(kFxFlangerP, 500, 0.5), n = click(kFxFlangerN, 500, 0.5);
        report("flanger_plus", db(p, 500) - db(p, 750) > 15 && db(p, 1000) - db(p, 1250) > 15, fmt({ db(p, 500), db(p, 750), db(p, 1000), db(p, 1250) }));
        report("flanger_minus", db(n, 750) - db(n, 500) > 15 && db(n, 1250) - db(n, 1000) > 15, fmt({ db(n, 500), db(n, 750), db(n, 1000), db(n, 1250) })); }
    for (double fc : { 55.0, 220.0, 880.0 })
        for (int t : { kFxCombP, kFxCombN })
        {   // the pitch of the strongest partial near CUTOFF, in cents, and the next partials
            const D y = click(t, fc, 0.9, 2); double best = -99, at = 0;
            for (double c = -40; c <= 40; c += 1) { const double v = db(y, fc * std::pow(2, c / 1200)); if (v > best) { best = v; at = c; } }
            const double even = db(y, 2 * fc), odd = db(y, 3 * fc);
            report("comb_in_tune", std::fabs(at) <= 4 && (t == kFxCombP ? best - even < 6 : best - even > 20 && best - odd < 8), std::string(kFxNames[t]) + " " + fmt({ fc, at, best, even, odd }));
        }
    for (int t : { kFxPhaser4, kFxPhaser8 })
    {   // half as many notches as stages
        const D y = click(t, 800, 0.3, 0.3); int notches = 0; D c; for (double h = 30; h < 20000; h *= 1.01) c.push_back(db(y, h));
        for (size_t i = 1; i + 1 < c.size(); ++i) if (c[i] < c[i - 1] && c[i] < c[i + 1] && c[i] < -12) ++notches;
        report("phaser_notches", notches == (t == kFxPhaser4 ? 2 : 4), std::string(kFxNames[t]) + " " + std::to_string(notches));
    }
    {   // at the ends and in the middle of CUTOFF: U, A, I. The first formants stand out
        auto top = [](const D& y, double a, double b) { double m = -99; for (double h = a; h < b; h *= 1.02) m = std::max(m, db(y, h)); return m; };
        const D u = click(kFxVowelLow, 80, 0.8, 0.3), A = click(kFxVowelLow, 640, 0.8, 0.3), I = click(kFxVowelLow, 5000, 0.8, 0.3);
        report("vowels", top(u, 300, 420) - top(u, 1500, 3500) > 6 && top(A, 560, 640) - top(A, 200, 400) > 6 && top(I, 230, 270) - top(I, 700, 1100) > 12 && top(I, 1700, 2700) - top(I, 700, 1100) > 6,
               fmt({ top(u, 300, 420), top(u, 1500, 3500), top(A, 560, 640), top(A, 200, 400), top(I, 230, 270), top(I, 700, 1100), top(I, 1700, 2700) })); }
    {   const D n = click(kFxNotch, 700, 0.5), p = click(kFxPeak, 700, 0.5), d = click(kFxDisperser, 700, 0.5);
        report("notch", db(n, 700) < -40 && std::fabs(db(n, 70)) < 1 && std::fabs(db(n, 7000)) < 1, fmt({ db(n, 70), db(n, 700), db(n, 7000) }));
        report("peak", std::fabs(db(p, 700) - db(p, 70) - 18) < 0.5 && std::fabs(db(p, 7000) - db(p, 70)) < 0.5, fmt({ db(p, 70), db(p, 700), db(p, 7000) }));
        double late = 0, e = 0; for (size_t i = 0; i < d.size(); ++i) { e += d[i] * d[i]; if (i > size_t(osr * 0.004)) late += d[i] * d[i]; }
        report("disperser_flat_but_late", std::fabs(db(d, 100)) < 0.1 && std::fabs(db(d, 700)) < 0.1 && std::fabs(db(d, 5000)) < 0.1 && late > 0.01 * e, fmt({ db(d, 100), db(d, 700), db(d, 5000), 100 * late / e })); }
    {   // a 1000 Hz sine times 300 Hz: 700 and 1300 are left at full RES
        FxFilters f; f.setSampleRate(osr); D y(size_t(osr) / 2); for (size_t i = 0; i < y.size(); ++i) y[i] = f.process(0.1 * std::sin(2 * M_PI * 1000 * double(i) / osr), kFxRing, 300, 1, osr);
        report("ring_mod", db(y, 700) - db(y, 1000) > 40 && std::fabs(db(y, 700) - db(y, 1300)) < 1, fmt({ db(y, 700), db(y, 1000), db(y, 1300) }));
        FxFilters g; g.setSampleRate(osr); int steps = 0; double last = 0; for (int i = 0; i < 192000; ++i) { const double v = g.process(0.8 * std::sin(2 * M_PI * 3 * i / osr), kFxCrush, 1000, 0, osr); steps += v != last; last = v; }
        report("bitcrush_rate", std::abs(steps - 2000) < 30, std::to_string(steps)); }

    // the level beside the Moog's, at the knobs' defaults and others, with a note of each octave
    double lo = 99, hi = -99;
    for (int t = 0; t < kFxCount; ++t)
    {
        std::string s = kFxNames[t]; double a = 99, b = -99;
        for (float hz : { 300.f, 1500.f }) for (float res : { 0.f, 50.f, 100.f })
        {
            const double r = rms(play([=](Engine& e) { e.params[pFilterMode] = float(kFiltFx + t); e.params[pCutoffHz] = hz; e.params[pResonance] = res; }), 4800), ref = rms(play([=](Engine& e) { e.params[pFilterMode] = kFiltFat12; e.params[pCutoffHz] = 1500; e.params[pResonance] = 20; }), 4800);
            const double v = 20 * std::log10(r / ref); s += fmt({ v }); a = std::min(a, v); b = std::max(b, v);
        }
        lo = std::min(lo, a); hi = std::max(hi, b); report("level", a > -13 && b < 7, s);
    }
    int wild = 0, dead = 0, block = 0;
    for (int t = 0; t < kFxCount; ++t)
        for (float hz : { 5.f, 60.f, 20000.f })
            for (double sr : { 44100.0, 96000.0 })
            {   // everything up, the cutoff swept fast, both filters
                const auto x = play([=](Engine& e) { e.params[pFilterMode] = e.params[pF2Mode] = float(kFiltFx + t); e.params[pCutoffHz] = hz; e.params[pF2Cutoff] = 300; e.params[pResonance] = e.params[pF2Resonance] = 100; e.params[pFilterDrive] = e.params[pF2Drive] = 24;
                    e.params[pFilterEnvAmt] = 96; e.params[lfoAmount(kLfoCutoff, 0)] = 96; e.params[lfoParam(kLfoCutoff, kLfoRate)] = 24; }, 0.4, sr);
                double peak = 0; for (float v : x) { if (!std::isfinite(v)) { peak = 1e9; break; } peak = std::max(peak, std::fabs(double(v))); }
                if (peak > 8) { ++wild; std::printf("  %s at %.0f Hz: %.1f\n", kFxNames[t], hz, peak); }
                if (rms(x) < 1e-4) { ++dead; std::printf("  %s at %.0f Hz is silent\n", kFxNames[t], hz); }
            }
    report("everything_up_stays_sane", wild == 0 && dead == 0);
    for (int t = 0; t < kFxCount; ++t)
    {   // the second note of an engine is the same as the first of a new one: nothing is left in the filter
        auto set = [=](Engine& e) { e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = float(kFiltFx + t); e.params[pCutoffHz] = 200; e.params[pResonance] = 70; e.params[pPhaseReset] = 1; e.params[pAmpDecay] = kAmpDecayInf; };
        Engine a, b; a.setSampleRate(48000); b.setSampleRate(48000); set(a); set(b); std::vector<float> x(9600), y(9600), z(19200);
        a.noteOn(52, 100); a.render(z.data(), 9600); a.noteOff(52); a.render(z.data(), 19200); a.noteOn(40, 100); b.render(z.data(), 19200); b.noteOn(40, 100); a.render(x.data(), 9600); b.render(y.data(), 9600);
        double d = 0; for (size_t i = 0; i < 9600; ++i) d = std::max(d, std::fabs(double(x[i]) - y[i])); if (d > 1e-3) { ++block; std::printf("  %s: %.4f\n", kFxNames[t], d); }
    }
    report("a_note_starts_clean", block == 0);
    std::string cost; double most = 0;
    for (int t = -1; t < kFxCount; ++t)
    {
        double best = 1e9;
        for (int k = 0; k < 3; ++k) { const auto t0 = std::chrono::steady_clock::now(); play([=](Engine& e) { e.params[pFilterMode] = t < 0 ? float(kFiltFat24) : float(kFiltFx + t); e.params[pFilterEnvAmt] = 40; }, 0.5); best = std::min(best, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() * 2); }
        cost += (t < 0 ? std::string("Moog 24") : std::string(kFxNames[t])) + " " + fmt({ best }); most = std::max(most, best);
    }
    std::printf("ms for a second: %s\n%d FAILED\n", cost.c_str(), failures);
    return failures != 0;
}
