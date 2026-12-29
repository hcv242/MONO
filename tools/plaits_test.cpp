// Checks of the Plaits waves: every model makes sound at the right pitch and level, stays finite with every control at its
// ends, starts the same with RESET on, and follows notes, osc 2's pitch and the mod matrix. Prints what each one costs.
#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include "../plugins/MONO/MonoPresets.hpp"
using namespace mono;
using Buf = std::vector<float>;

static int failures = 0;
static void report(const std::string& name, bool ok, const char* text = "")
{
    if (!ok) ++failures;
    printf("%-26s %-86s %s\n", name.c_str(), text, ok ? "ok" : "FAIL");
}
static std::unique_ptr<Engine> engine(int model, double sr)
{
    auto e = std::make_unique<Engine>(); e->setSampleRate(sr);
    e->params[pWave] = float(kWaveCount + model); e->params[pFilterMode] = kFiltBypass; e->params[pPitchDepth] = 0;
    e->params[pAmpDecay] = kAmpDecayInf; e->params[pPhaseReset] = 1;
    return e;
}
static Buf play(Engine& e, int note, size_t n, int block = 256)
{
    Buf x(n); e.noteOn(note, 127);
    for (size_t i = 0; i < n; i += size_t(block)) e.render(&x[i], uint32_t(std::min(size_t(block), n - i)));
    return x;
}
static double rms(const Buf& x, size_t a, size_t b) { double s = 0; for (size_t i = a; i < b; ++i) s += double(x[i]) * x[i]; return std::sqrt(s / double(b - a)); }
static double peak(const Buf& x) { double p = 0; for (float v : x) p = std::max(p, std::isfinite(v) ? std::fabs(double(v)) : 1e9); return p; }
static double diff(const Buf& a, const Buf& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, std::fabs(double(a[i]) - b[i])); return d; }
// how well x repeats after one cycle of hz: 1 = exactly (interpolated autocorrelation)
static double repeats(const Buf& x, double sr, double hz)
{
    const double lag = sr / hz; const size_t n = x.size() / 3, at = x.size() / 3; double ab = 0, aa = 0, bb = 0;
    for (size_t i = 0; i < n; ++i)
    {
        const double p = double(at + i) + lag; const size_t k = size_t(p); const double f = p - double(k);
        const double a = x[at + i], b = x[k] * (1 - f) + x[k + 1] * f; ab += a * b; aa += a * a; bb += b * b;
    }
    return ab / std::sqrt(aa * bb + 1e-30);
}
// the pitch near hz where x repeats best
static double pitch(const Buf& x, double sr, double hz, double* how)
{
    double best = -2, at = 0;
    for (double c = -150; c <= 150; c += 1.5) { const double h = hz * std::pow(2, c / 1200), r = repeats(x, sr, h); if (r > best) { best = r; at = c; } }
    *how = best; return at;
}

int main()
{
    const double sr = 48000; char t[256];
    for (int m = 0; m < kPlaitsCount; ++m)
    {
        const bool pitched = m == 0 || m == 1 || (m >= 5 && m <= 6) || (m >= 8 && m <= 13);
        auto e = engine(m, sr); if (m == 6 || m == 14) e->params[pO1Harm] = 0;
        if (m == 10) e->params[pO1Timbre] = 0;             // its modulator is no whole ratio: a little beating is right
        const auto t0 = std::chrono::steady_clock::now();
        const Buf x = play(*e, 45, size_t(sr));
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        double how = 0; const double off = pitch(Buf(x.begin() + 12000, x.begin() + 30000), sr, 110, &how);
        const double early = rms(x, 0, 9600), late = rms(x, 38400, 48000);
        bool ok = early > 0.03 && peak(x) < 2.5 && (!pitched || (std::fabs(off) < 6 && how > 0.9));
        snprintf(t, sizeof t, "level %.3f then %.3f, peak %.2f, pitch %+.1f ct (repeats %.2f), %.0f ms per s", early, late, peak(x), off, how, ms);
        report(kPlaitsNames[m], ok, t);
    }
    double worst = 0; int worstModel = 0; bool finite = true;
    for (int m = 0; m < kPlaitsCount; ++m)                      // every control at both ends, very low and high notes
        for (int c = 0; c < 16; ++c)
        {
            auto e = engine(m, 44100);
            for (int k = 0; k < 4; ++k) e->params[pO1Harm + k] = (c >> k & 1) ? 100.f : 0.f;
            Buf x = play(*e, c & 1 ? 12 : 108, 5000); e->noteOff(c & 1 ? 12 : 108); const Buf y = play(*e, c & 1 ? 100 : 24, 5000);
            x.insert(x.end(), y.begin(), y.end());
            for (float v : x) finite = finite && std::isfinite(v);
            if (peak(x) > worst) { worst = peak(x); worstModel = m; }
        }
    snprintf(t, sizeof t, "highest peak %.2f (%s)", worst, kPlaitsNames[worstModel]);
    report("controls_at_their_ends", finite && worst < 4, t);

    for (int m = 0; m < kPlaitsCount; ++m)                      // RESET: the same note again is the same sound; phase moves it
    {
        const bool steady = m < 2 || m == 5 || m == 6 || (m >= 8 && m <= 14);
        if (!steady) continue;
        auto e = engine(m, sr); e->params[pAmpDecay] = 300;
        const Buf a = play(*e, 40, 9600); e->noteOff(40); play(*e, 52, 7777); e->noteOff(52);
        Buf gap(2400); e->render(gap.data(), 2400);
        const Buf b = play(*e, 40, 9600);
        auto e2 = engine(m, sr); e2->params[pAmpDecay] = 300; e2->params[pOscPhase] = 120;
        const Buf c = play(*e2, 40, 9600);
        snprintf(t, sizeof t, "%s: repeated note differs by %.1e, phase 120 deg by %.2f", kPlaitsNames[m], diff(a, b), diff(a, c));
        report("reset_and_phase", diff(a, b) < 2e-3 && diff(a, c) > 0.02, t);
    }
    for (double rate : { 44100.0, 96000.0 })                    // the same pitch at other sample rates
    {
        auto e = engine(8, rate); const Buf x = play(*e, 45, size_t(rate)); double how;
        const double off = pitch(Buf(x.begin() + long(rate / 4), x.begin() + long(rate * 0.65)), rate, 110, &how);
        snprintf(t, sizeof t, "%.0f Hz: %+.1f ct", rate, off); report("sample_rate", std::fabs(off) < 6, t);
    }
    {   // osc 2: a copy of a Plaits wave doubles it, its own wave and controls are its own, SEMI moves it
        auto a = engine(10, sr), b = engine(10, sr); b->params[pOsc2Level] = 0; b->params[pO2Timbre] = 5;
        const Buf x = play(*a, 45, 24000), y = play(*b, 45, 24000);
        double d = 0; for (size_t i = 0; i < x.size(); ++i) d = std::max(d, std::fabs(2.0 * x[i] - y[i]));
        snprintf(t, sizeof t, "osc 2 as osc 1 against twice osc 1: %.1e", d); report("osc2_copy", d < 1e-4, t);
        auto c = engine(8, sr); c->params[pWave] = 0; c->params[pOscLevel] = -60; c->params[pOsc2Level] = 0; c->params[pOsc2Wave] = float(1 + kWaveCount + 8); c->params[pOsc2Semi] = 7;
        const Buf z = play(*c, 45, 48000); double how; const double off = pitch(Buf(z.begin() + 12000, z.begin() + 30000), sr, 110 * std::pow(2, 7 / 12.0), &how);
        c->params[pO2Timbre] = 90; c->noteOff(45); const Buf z2 = play(*c, 45, 48000);
        snprintf(t, sizeof t, "own wave, +7 st: %+.1f ct, timbre changes it by %.2f", off, diff(z, z2)); report("osc2_own_wave", std::fabs(off) < 6 && diff(z, z2) > 0.05, t);
        auto f = engine(8, sr); f->params[pWave] = kWaveSine; f->params[pOscLevel] = -60; f->params[pOsc2Level] = 0; f->params[pOsc2Wave] = 1 + kWavePolySaw;
        auto g = engine(8, sr); g->params[pWave] = kWavePolySaw;
        report("osc2_own_mono_wave", diff(play(*f, 45, 9600), play(*g, 45, 9600)) < 1e-6);
    }
    for (int k = 0; k < 6; ++k)                                 // mod matrix
    {
        auto run = [&](float amt) { auto e = engine(10, sr); if (k >= 3) { e->params[pWave] = 0; e->params[pOscLevel] = -60; e->params[pOsc2Level] = 0; e->params[pOsc2Wave] = float(1 + kWaveCount + 10); }
            e->params[pMod1Src] = kSrcFilterEnv; e->params[pMod1Dst] = float(kDstO1Harm + k); e->params[pMod1Amt] = amt; return play(*e, 45, 9600); };
        snprintf(t, sizeof t, "changes the sound by %.2f", diff(run(0), run(60)));
        report(std::string("to_") + kModDstNames[kDstO1Harm + k], diff(run(0), run(60)) > 0.05, t);
    }
    {   // a new note cuts the last one without a click: a low sine-like tone, no step above what its waves make
        auto e = engine(10, sr); e->params[pPhaseReset] = 0; e->params[pAmpAttack] = 5; e->params[pO1Timbre] = 0; e->params[pO1Harm] = 50;
        Buf x = play(*e, 33, 9600); double inside = 0; for (size_t i = 2401; i < x.size(); ++i) inside = std::max(inside, std::fabs(double(x[i]) - x[i - 1]));
        double step = 0; float last = x.back();
        for (int n = 0; n < 8; ++n) { e->noteOff(33); const Buf y = play(*e, 33, 3000 + size_t(n) * 111); for (size_t i = 0; i < y.size(); ++i) { step = std::max(step, std::fabs(double(y[i]) - last)); last = y[i]; } }
        snprintf(t, sizeof t, "largest step %.4f, inside a note %.4f", step, inside); report("retrigger", step < std::max(0.03, 2.5 * inside), t);
    }
    {   // plugin presets: old ones load with osc 2 copying osc 1, new ones come back
        PresetBank bank; float p[kParamCount]; bank.deserialize("3 osc_wave=5\n"); bank.recall(2, p);
        const bool old = p[pWave] == 5 && p[pOsc2Wave] == 0 && p[pO1Timbre] == 50;
        p[pWave] = 30; p[pOsc2Wave] = 36; p[pO2Morph] = 12; bank.store(4, p); PresetBank again; again.deserialize(bank.serialize().c_str()); again.recall(4, p);
        report("plugin_presets", old && p[pWave] == 30 && p[pOsc2Wave] == 36 && p[pO2Morph] == 12);
    }
    printf(failures ? "%d FAILED\n" : "all ok\n", failures);
    return failures ? 1 : 0;
}
