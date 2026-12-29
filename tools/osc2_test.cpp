// Offline test of osc 2: silent it changes nothing, at the same pitch it is osc 1 again (unison included), its tuning, and hard sync.
#include "../plugins/MONO/MonoDSP.hpp"
#include <cstdio>
#include <functional>
#include <string>
#include <vector>
using namespace mono;

static const int sr = 48000;
static int failures = 0;
static void report(const std::string& name, bool ok, const char* text = "") { if (!ok) ++failures; printf("%-28s %s  %s\n", name.c_str(), text, ok ? "ok" : "FAIL"); }
typedef std::vector<float> Buf;
typedef std::function<void(Engine&)> Set;
static SfzInstrument* sample = nullptr;
static Buf play(const Set& set, double seconds = 0.4, std::vector<int> notes = { 45 }, const Set& half = nullptr)      // 45 = 110 Hz
{
    static std::vector<std::unique_ptr<Engine>> keep; keep.clear(); keep.emplace_back(new Engine()); Engine& e = *keep.back(); e.setSampleRate(sr);
    e.params[pOscPhase] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pAmpAttack] = 0; e.params[pOscLevel] = -12;
    if (sample) e.setSfz(sample);
    set(e);
    Buf x(size_t(seconds * sr)); e.setTransport(false, 0, 120); e.render(x.data(), 1);
    for (int n : notes) e.noteOn(n, 100);
    for (size_t p = 0; p < x.size(); p += 64) { if (half && p / 64 == x.size() / 128) half(e); e.render(&x[p], uint32_t(std::min<size_t>(64, x.size() - p))); }
    return x;
}
static double diff(const Buf& a, const Buf& b, double by = 1) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, std::fabs(double(a[i]) - by * b[i])); return d; }
static double rmsDiff(const Buf& a, const Buf& b, double by) { double d = 0, s = 0; for (size_t i = 0; i < a.size(); ++i) { d += (a[i] - by * b[i]) * (a[i] - by * b[i]); s += by * b[i] * by * b[i]; } return std::sqrt(d / std::max(s, 1e-12)); }
static double peak(const Buf& a) { double d = 0; for (float v : a) d = std::isfinite(v) ? std::max(d, double(std::fabs(v))) : 1e9; return d; }
static double tone(const Buf& x, double hz)      // Hann window, over the second half
{
    double re = 0, im = 0, s = 0; const size_t a = x.size() / 2, n = x.size() - a;
    for (size_t i = 0; i < n; ++i) { const double w = 0.5 - 0.5 * std::cos(2 * kPi * double(i) / double(n)), p = 2 * kPi * hz * double(i) / sr; re += w * x[a + i] * std::cos(p); im += w * x[a + i] * std::sin(p); s += w; }
    return 2 * std::hypot(re, im) / s;
}
// how much of the second half is left when everything that repeats every 1 / 110 s (as samples: 4800 = 11 cycles) is taken out
static double unrepeated(const Buf& x) { double d = 0, s = 0; for (size_t i = x.size() / 2; i + 4800 < x.size(); ++i) { d += (double(x[i]) - x[i + 4800]) * (double(x[i]) - x[i + 4800]); s += double(x[i]) * x[i]; } return std::sqrt(d / std::max(s, 1e-12)); }
static Set with(int wave, float level, float semi = 0, float cents = 0, bool sync = false, int uni = kUniOff)
{
    return [=](Engine& e) { e.params[pWave] = float(wave); e.params[pO2Level] = level; e.params[pO2Semi] = semi; e.params[pO2Cents] = cents; e.params[pO2Sync] = sync; e.params[pUniMode] = float(uni); e.params[pUniVoices] = 4; };
}
static Set only2(const Set& s) { return [=](Engine& e) { s(e); e.params[pOscLevel] = -60; }; }

int main()
{
    char t[200];
    SfzInstrument in; { auto s = std::make_shared<SfzSample>(); s->rate = 48000; for (int i = 0; i < 4 * 48000; ++i) s->x.push_back(float(0.5 * std::sin(2 * kPi * 440 * i / 48000.0) + 0.2 * std::sin(2 * kPi * 880 * i / 48000.0)));
        SfzRegion r; static auto keep = s; r.s = s.get(); r.center = 69; r.end = int(s->x.size()); in.regions.push_back(r); }
    sample = &in;
    // silent: its tuning and sync change nothing
    double worst = 0; for (int w : { int(kWavePolySaw), kWaveCount + 8, int(kWaveSfz) }) worst = std::max(worst, diff(play(with(w, -60, 0, 0, false, kUniDetune)), play(with(w, -60, 7, 30, true, kUniDetune))));
    report("silent_changes_nothing", worst == 0);
    // the same pitch and level: twice osc 1, with every wave and unison mode, with and without sync
    for (int sync = 0; sync < 2; ++sync)
        for (int w = 0; w < kWaveTotal; ++w)
        {
            const bool noisy = w >= kWaveCount && w < kWaveSfz && !PlaitsOsc::steady(w - kWaveCount); double d = 0;
            const bool swarm = w == kWaveCount + 16;                 // random
            if (noisy || swarm) continue;
            for (int u : { int(kUniOff), int(kUniLock), int(kUniDetune), int(kUniBeat), int(kUniOctaves), int(kUniFifths) }) { const Buf a = play(with(w, -60, 0, 0, false, u), 0.2); const Buf b = play(with(w, -12, 0, 0, sync, u), 0.2); d = std::max(d, sync && w >= kWaveCount ? rmsDiff(b, a, 2) : diff(b, a, 2) / peak(a)); }
            const double most = sync && w >= kWaveCount ? 0.1 : 2e-3;
            if (d > most) { std::snprintf(t, sizeof t, "wave %d%s: off by %.4f", w, sync ? ", sync" : "", d); report("same_as_osc_1", false, t); }
        }
    report("same_as_osc_1_done", true);
    // tuning
    for (int w : { int(kWavePolySaw), kWaveCount + 8, int(kWaveSfz) })
    {
        const Buf x = play(only2(with(w, -6, 7, 50)), 1); const double f = 110 * std::exp2(7.5 / 12);
        std::snprintf(t, sizeof t, "wave %d: %.4f at +7.5 st, %.4f at osc 1's pitch", w, tone(x, f), tone(x, 110)); report("tuning", tone(x, f) > 0.05 && tone(x, 110) < 0.02 * tone(x, f), t);
        const Buf y = play([&](Engine& e) { only2(with(w, -6, 7, 50))(e); e.params[pTune] = -12; }, 1); report("follows_osc_1s_tune", tone(y, f / 2) > 0.05 && tone(y, 110) < 0.02 * tone(y, f / 2));
    }
    // hard sync: with osc 2 at an odd interval, everything repeats with osc 1
    for (int w = 0; w < kWaveTotal; ++w)
    {
        const bool noisy = w >= kWaveCount && w < kWaveSfz && !PlaitsOsc::steady(w - kWaveCount);
        if (noisy || w == kWaveCount + 16 || w == kWaveCount + 14 || w == kWaveCount + 6 || w == kWaveCount + 10 || w == kWave808Sine) continue;      // sounds that never repeat
        const double on = unrepeated(play(only2(with(w, -6, 7, 33, true)), 1)), off = unrepeated(play(only2(with(w, -6, 7, 33)), 1)), down = unrepeated(play(only2(with(w, -6, -5, -20, true)), 1)), self = unrepeated(play(with(w, -60), 1));
        std::snprintf(t, sizeof t, "wave %d: left over %.4f, an interval below %.4f, without %.3f, osc 1 itself %.4f", w, on, down, off, self); const double most = w >= kWaveCount && w < kWaveSfz ? 0.2 : 0.01;      // the Plaits models put their edges on a grid of 48 kHz
        report("sync", on < most && down < most && off > 0.3, t);
    }
    // the jump of the sync makes no more aliases than the saw's own (measured between the harmonics)
    {
        const auto between = [](const Buf& x, double f) { double s = 0; for (double hz = 300; hz < 12000; hz += 97.3) { const double off = std::fabs(hz / f - std::floor(hz / f + 0.5)) * f; if (off > 20) s = std::max(s, tone(x, hz)); } return s; };
        for (int w : { int(kWavePolySaw), int(kWavePolySquare), int(kWaveAcidSaw), int(kWaveFatSaw), int(kWaveSine) })
        {
            const double f = 440 * std::exp2((92 - 69) / 12.0);
            const double a = between(play(only2(with(w, -6, 9, 41, true)), 1, { 92 }), f), b = between(play(only2(with(w, -6, 9, 41)), 1, { 92 }), f * std::exp2(9.41 / 12));
            std::snprintf(t, sizeof t, "wave %d: %.1f dB, without sync %.1f dB", w, 20 * std::log10(a + 1e-9), 20 * std::log10(b + 1e-9)); report("sync_is_clean", a < 0.0035, t);
        }
    }
    // with unison each copy follows osc 1's copy: detuned it beats, locked it repeats
    for (int w : { int(kWavePolySaw), kWaveCount + 8 })
    {
        const double lock = unrepeated(play(only2(with(w, -6, 7, 33, true, kUniLock)), 1)), det = unrepeated(play(only2(with(w, -6, 7, 33, true, kUniDetune)), 1));
        std::snprintf(t, sizeof t, "wave %d: Phase Lock left over %.4f, Detune %.3f", w, lock, det); report("sync_with_unison", lock < 0.1 && det > 0.3, t);
    }
    // everything at once stays finite and in range, also when it is switched during a note, in Poly and with the tuning modulated
    double top = 0;
    for (int w = 0; w < kWaveTotal; w += 1)
        for (int m = 0; m < kPlayModeCount; m += 2)
            top = std::max(top, peak(play([&](Engine& e) { with(w, -12, 5, 7, w & 1, w % kUniModeCount)(e); e.params[pPlayMode] = float(m); e.params[pOscPhase] = float(w % 3 ? 0 : 1); e.params[pMod1Src] = kSrcAmpEnv; e.params[pMod1Dst] = kDstO2Tune; e.params[pMod1Amt] = 100; },
                                          0.1, { 40, 47, 52 }, [&](Engine& e) { e.params[pO2Sync] = !(w & 1); e.params[pO2Semi] = -12; e.params[pWave] = float((w + 1) % kWaveTotal); })));
    std::snprintf(t, sizeof t, "peak %.2f", top); report("stays_in_range", top < 6, t);
    // switching the sync and turning the knobs in a note: no clicks (the largest step of a sine)
    {
        const auto step = [](const Buf& x) { double d = 0; for (size_t i = 1; i < x.size(); ++i) d = std::max(d, std::fabs(double(x[i]) - x[i - 1])); return d; };
        const double still = step(play(only2(with(kWaveSine, -6, 12)))), sw = step(play(only2(with(kWaveSine, -6, 0)), 0.4, { 45 }, [](Engine& e) { e.params[pO2Semi] = 12; })), on = step(play(only2(with(kWaveSine, -6, 7)), 0.4, { 45 }, [](Engine& e) { e.params[pO2Sync] = 1; }));
        std::snprintf(t, sizeof t, "largest step %.4f, SEMI turned %.4f, SYNC switched %.4f", still, sw, on); report("no_clicks", sw < 1.3 * still + 1e-3 && on < 6 * still, t);
    }
    // comes up during a note, and LFO 1 moves both
    {
        const Buf a = play(with(kWaveSfz, -60, 0, 0), 0.4), b = play(with(kWaveSfz, -60), 0.4, { 45 }, [](Engine& e) { e.params[pO2Level] = -12; });
        double d = 0; for (size_t i = a.size() - 4000; i < a.size(); ++i) d = std::max(d, std::fabs(2.0 * a[i] - b[i])); std::snprintf(t, sizeof t, "%.5f", d); report("sfz_comes_up_in_step", d < 2e-3, t);
    }
    // FM and X-MOD with sines: the levels of the sidebands are Bessel functions of the index, 8 x the knob's square. AM: half its depth on each side
    const auto fx = [](Set base, float fm, float xmod, float am) { return Set([=](Engine& e) { base(e); e.params[pO2Fm] = fm; e.params[pO2Xmod] = xmod; e.params[pO2Am] = am; }); };
    {
        const double bessel[6] = { 0.2239, 0.5767, 0.3528, 0.1289, 0.0340, 0.0070 };       // J0..J5 of 2
        const Set o2 = only2(with(kWaveSine, -12, 12)), o1 = [](Engine& e) { with(kWaveSine, -60, 12)(e); e.params[pTune] = 12; };
        const double plain = tone(play(o2, 2), 220); const Buf f = play(fx(o2, 50, 0, 0), 2), x = play(fx([&](Engine& e) { with(kWaveSine, -60, 0)(e); }, 0, 50, 0), 2);
        bool ok = true; for (int n = 3; n < 6; ++n) ok = ok && std::fabs(tone(f, 220 + 110 * n) / plain - bessel[n]) < 0.03;
        std::snprintf(t, sizeof t, "+3: %.3f (%.3f), +4: %.3f (%.3f)", tone(f, 550) / plain, bessel[3], tone(f, 660) / plain, bessel[4]); report("fm_index", ok, t);
        // osc 2 at -inf still moves osc 1. Both at 110 Hz: harmonic n is J(n-1) and J(n+1)
        const double p1 = tone(play(with(kWaveSine, -60), 2), 110), h3 = tone(x, 330) / p1; std::snprintf(t, sizeof t, "%.3f (%.3f to %.3f)", h3, bessel[2] - bessel[4], bessel[2] + bessel[4]); report("xmod_index", h3 > bessel[2] - bessel[4] - 0.02 && h3 < bessel[2] + bessel[4] + 0.02, t);
        const Buf a = play(fx(o2, 0, 0, 100), 2); const double g = 1 / std::sqrt(1.5); std::snprintf(t, sizeof t, "%.3f, sides %.3f and %.3f (%.3f, %.3f)", tone(a, 220) / plain, tone(a, 110) / plain, tone(a, 330) / plain, g, g / 2); report("am_sides", std::fabs(tone(a, 220) / plain - g) < 0.01 && std::fabs(tone(a, 110) / plain - g / 2) < 0.01 && std::fabs(tone(a, 330) / plain - g / 2) < 0.01, t);
        const Buf s = play([&](Engine& e) { o1(e); fx(o1, 0, 80, 0)(e); e.params[pOscLevel] = -60; e.params[pSubLevel] = -6; }, 1), s0 = play([&](Engine& e) { o1(e); e.params[pOscLevel] = -60; e.params[pSubLevel] = -6; }, 1); report("xmod_leaves_the_sub", diff(s, s0) < 1e-3);
    }
    // the pitch stays: an octave apart, everything still repeats with osc 1, at any depth, with every shape
    for (int w = 0; w < kWaveTotal; ++w)
    {
        const bool noisy = w >= kWaveCount && w < kWaveSfz && !PlaitsOsc::steady(w - kWaveCount);
        if (noisy || w == kWaveCount + 16 || w == kWaveCount + 14 || w == kWaveCount + 6 || w == kWaveCount + 10 || w == kWave808Sine) continue;
        double worst_ = 0, change = 1e9, wx = 0; const bool stream = w >= kWaveCount;
        for (float amt : { 25.0f, 60.0f, 100.0f }) for (int sync = 0; sync < 2; ++sync)
        {
            const Set b = with(w, -12, 12, 0, sync); const Buf still = play(b, 1.2);
            const Buf y = play(fx(b, amt, 0, 0), 1.2), z = play(fx(b, 0, amt, 0), 1.2);
            worst_ = std::max(worst_, unrepeated(y)); if (!sync) wx = std::max(wx, unrepeated(z));      // X-MOD with hard sync is a loop, and may never repeat
            change = std::min({ change, rmsDiff(y, still, 1), rmsDiff(z, still, 1) });
        }
        std::snprintf(t, sizeof t, "wave %d: left over %.4f, with X-MOD %.4f, changes by %.2f or more", w, worst_, wx, change); if (std::max(worst_, wx) > (stream ? 0.35 : 0.12) || change < 0.02) report("fm_keeps_the_pitch", false, t); else if (!w) report("fm_keeps_the_pitch", true, t);
    }
    // everything up, both ways at once, with unison, in Poly, while it is modulated: in range, and gone without a trace when it is turned down
    {
        double top2 = 0, back = 0;
        for (int w = 0; w < kWaveTotal; ++w)
        {
            const Set all = [=](Engine& e) { with(w, -12, 7, 0, w & 1, w % kUniModeCount)(e); e.params[pO2Fm] = e.params[pO2Xmod] = e.params[pO2Am] = 100; e.params[pPlayMode] = w % 3 ? 0 : 2; e.params[pOscPhase] = float(w & 1); };
            top2 = std::max(top2, peak(play(all, 0.15, { 33, 52, 90 }, [](Engine& e) { e.params[pWave] = float((int(e.params[pWave]) + 5) % kWaveTotal); e.params[pO2Sync] = !e.params[pO2Sync]; })));
        }
        const Set b = with(kWavePolySaw, -12, 12); const Buf y = play(fx(b, 90, 90, 90), 2, { 45 }, [](Engine& e) { e.params[pO2Fm] = e.params[pO2Xmod] = e.params[pO2Am] = 0; }), z = play(b, 2); for (size_t i = y.size() - 4800; i < y.size(); ++i) back = std::max(back, std::fabs(double(y[i]) - z[i]));
        std::snprintf(t, sizeof t, "peak %.2f, after turning them down off by %.5f", top2, back); report("all_at_once", top2 < 6 && back < 0.01, t);
        const Buf q = play(fx(with(kWavePolySaw, -60, 5), 100, 0, 100), 0.4); report("fm_and_am_need_osc_2", diff(q, play(with(kWavePolySaw, -60), 0.4)) == 0);
    }
    printf("%s\n", failures ? "FAILED" : "all passed"); return failures != 0;
}
