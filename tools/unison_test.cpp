// Offline test of the unison: phase lock, Uni Phase, the moving modes, level, and no change while it is off.
#include "../plugins/MONO/MonoDSP.hpp"
#include <chrono>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>
using namespace mono;

static const int sr = 48000;
static int failures = 0;
static void report(const std::string& name, bool ok, const char* text = "")
{
    if (!ok) ++failures;
    printf("%-32s %s  %s\n", name.c_str(), text, ok ? "ok" : "FAIL");
}
typedef std::vector<float> Buf;
typedef std::function<void(Engine&)> Set;
static Buf play(const Set& set, double seconds = 0.5, int note = 45, bool song = false, int block = 64)   // note 45 = 110 Hz
{
    Engine e; e.setSampleRate(sr);
    e.params[pPhaseReset] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pAmpAttack] = 0;
    set(e);
    Buf x(size_t(seconds * sr));
    for (size_t p = 0; p < x.size(); p += size_t(block))
    {
        e.setTransport(song, p / double(sr) * 2.0, 120.0);
        if (p == 0) e.noteOn(note, 127);
        e.render(&x[p], uint32_t(std::min(size_t(block), x.size() - p)));
    }
    return x;
}
static double diff(const Buf& a, const Buf& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, double(std::fabs(a[i] - b[i]))); return d; }
// level of one frequency between two times
static double tone(const Buf& x, double hz, double t0, double t1)
{
    double re = 0, im = 0; const size_t a = size_t(t0 * sr), b = size_t(t1 * sr);
    for (size_t i = a; i < b; ++i) { const double w = 2 * kPi * hz * double(i) / sr; re += x[i] * std::sin(w); im += x[i] * std::cos(w); }
    return 2 * std::hypot(re, im) / double(b - a);
}
static double rms(const Buf& x, double t0, double t1)
{
    double s = 0; const size_t a = size_t(t0 * sr), b = size_t(t1 * sr);
    for (size_t i = a; i < b; ++i) s += double(x[i]) * x[i];
    return std::sqrt(s / double(b - a));
}
static Set uni(int mode, int voices, float phase, float detune = 12, float blend = 100, int wave = kWaveSine)
{
    return [=](Engine& e) { e.params[pUniMode] = float(mode); e.params[pUniVoices] = float(voices); e.params[pUniPhase] = phase;
                            e.params[pUniDetune] = detune; e.params[pUniBlend] = blend; e.params[pWave] = float(wave); };
}

int main()
{
    char t[200];
    const Buf plain = play(uni(kUniOff, 8, 90));
    report("off_ignores_its_knobs", diff(plain, play([](Engine& e) { e.params[pWave] = kWaveSine; })) == 0);

    // Phase Lock: n equal sines, each one Uni Phase after the one before, add up to a known level that never changes
    struct Lock { int voices; float phase; };
    for (const Lock& l : { Lock{2, 0}, Lock{2, 90}, Lock{2, 180}, Lock{3, 60}, Lock{3, 120}, Lock{8, 20}, Lock{8, 360} })
    {
        const Buf x = play(uni(kUniLock, l.voices, l.phase), 4.0);
        double re = 0, im = 0;
        for (int i = 0; i < l.voices; ++i) { re += std::cos(i * l.phase * kPi / 180); im += std::sin(i * l.phase * kPi / 180); }
        const double want = std::hypot(re, im) / std::sqrt(double(l.voices)) * tone(plain, 110, 0.1, 0.4);
        const double a = tone(x, 110, 0.1, 0.4), b = tone(x, 110, 3.6, 3.9);
        snprintf(t, sizeof t, "level %.4f, after 3.6 s %.4f (want %.4f)", a, b, want);
        report("lock_" + std::to_string(l.voices) + "_voices_" + std::to_string(int(l.phase)) + "_deg", std::fabs(a - want) < 0.004 && std::fabs(b - want) < 0.004, t);
    }
    {   // the lock holds through glide, bend and the pitch envelope: two copies at 180 degrees keep cancelling
        Engine e; e.setSampleRate(sr); e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pGlide] = 200;
        e.params[pPitchDepth] = 12; e.params[pPDecay] = 300; uni(kUniLock, 2, 180)(e);
        Buf x(static_cast<size_t>(sr)); e.noteOn(45, 127, 1); e.render(x.data(), sr / 4); e.pitchBend(1, 9000); e.render(&x[sr / 4], sr / 4);
        e.noteOn(57, 127, 1); e.render(&x[sr / 2], sr / 2);
        snprintf(t, sizeof t, "left over %.6f", rms(x, 0.05, 1.0)); report("lock_through_glide_and_bend", rms(x, 0.05, 1.0) < 1e-4, t);
    }
    {   // saws half a cycle apart: the odd harmonics go, which is a saw one octave up
        const Buf x = play(uni(kUniLock, 2, 180, 0, 100, kWavePolySaw));
        snprintf(t, sizeof t, "110 Hz %.4f, 220 Hz %.3f", tone(x, 110, 0.1, 0.4), tone(x, 220, 0.1, 0.4));
        report("lock_saw_180", tone(x, 110, 0.1, 0.4) < 1e-3 && tone(x, 220, 0.1, 0.4) > 0.2, t);
    }
    {   // the exact ratios
        struct R { int mode; double hz[3]; };
        for (const R& r : { R{kUniOctaves, {220, 55, 440}}, R{kUniFifths, {165, 55, 220}}, R{kUniHarmonics, {220, 330, 440}} })
        {
            const Buf x = play(uni(r.mode, 4, 0), 1.2); double least = 1; double total = std::pow(tone(x, 110, 0.1, 1.1), 2);
            for (double h : r.hz) { least = std::min(least, tone(x, h, 0.1, 1.1)); total += std::pow(tone(x, h, 0.1, 1.1), 2); }
            const double stray = std::fabs(total / 2 - std::pow(rms(x, 0.1, 1.1), 2));
            snprintf(t, sizeof t, "weakest %.3f, outside those pitches %.6f", least, stray);
            report(std::string("ratios_") + kUniModeNames[r.mode], least > 0.15 && stray < 1e-4, t);
        }
    }
    {   // Detune: two voices, 12 cents apart, beat at 110 * (2^(12/1200) - 1) = 0.765 Hz. Uni Phase sets where they start.
        const Buf x = play(uni(kUniDetune, 2, 0), 1.4), y = play(uni(kUniDetune, 2, 180), 1.4);
        const double half = 0.5 / 0.7652;
        snprintf(t, sizeof t, "in phase %.3f -> %.3f, from 180 deg %.3f -> %.3f", tone(x, 110, 0, 0.05), rms(x, half - 0.02, half + 0.02), rms(y, 0.005, 0.03), rms(y, half - 0.02, half + 0.02));
        report("detune_12_cents", rms(x, half - 0.02, half + 0.02) < 0.06 && tone(x, 110, 0, 0.05) > 0.9 && rms(y, 0.005, 0.03) < 0.1 && rms(y, half - 0.02, half + 0.02) > 0.6, t);
    }
    {   // Beat Sync at 1/2 (1 s at 120 bpm): loudest on the grid, quietest in between, the same for every pitch, exact repeat
        for (int note : { 33, 45, 57 })
        {
            auto s = [](Engine& e) { uni(kUniBeat, 2, 0)(e); e.params[pUniRate] = 4; };
            const Buf x = play(s, 3.2, note, true);
            const double on = rms(x, 0.98, 1.02), off = rms(x, 1.48, 1.52), on2 = rms(x, 2.98, 3.02);
            snprintf(t, sizeof t, "on the beat %.3f, half way %.3f, 2 s later %.3f", on, off, on2);
            report("beat_sync_note_" + std::to_string(note), on > 0.6 && off < 0.08 && std::fabs(on - on2) < 0.02, t);
        }
    }
    {   // Drift: the level moves, and never repeats exactly
        const Buf x = play(uni(kUniDrift, 3, 0, 50), 6.0); double lo = 9, hi = 0;
        for (double p = 0.1; p < 5.8; p += 0.05) { const double r = rms(x, p, p + 0.03); lo = std::min(lo, r); hi = std::max(hi, r); }
        snprintf(t, sizeof t, "level %.3f .. %.3f", lo, hi); report("drift_moves", hi > 1.5 * lo, t);
    }
    {   // free running: detuned copies go on from where they were; with RESET every note is the same
        for (int reset = 0; reset < 2; ++reset)
        {
            Engine e; e.setSampleRate(sr); e.params[pFilterMode] = kFiltBypass; e.params[pPhaseReset] = float(reset); uni(kUniDetune, 2, 0, 30)(e);
            Buf a(size_t(sr / 5)), b(a); e.noteOn(45, 127); e.render(a.data(), uint32_t(a.size())); e.noteOff(45); Buf g(size_t(sr / 10)); e.render(g.data(), uint32_t(g.size()));
            e.noteOn(45, 127); e.render(b.data(), uint32_t(b.size()));
            const double la = rms(a, 0.01, 0.03), lb = rms(b, 0.01, 0.03);
            snprintf(t, sizeof t, "level at the start of note 1 %.3f, note 2 %.3f", la, lb);
            report(reset ? "reset_repeats" : "free_running_goes_on", reset ? diff(a, b) < 1e-4 : std::fabs(la - lb) > 0.01, t);
        }
    }
    // switching mode, voices, phase and blend during a note: no click, and Phase Lock really locks after Detune
    {
        Engine e; e.setSampleRate(sr); e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pWave] = kWaveSine;
        Buf x(size_t(4 * sr)); e.noteOn(45, 127);
        for (int k = 0; k < 40; ++k)
        {
            uni(k % kUniModeCount, 2 + (k * 3) % 7, float((k * 77) % 361), 20, float(100 - (k % 3) * 40))(e);
            if (k >= 38) uni(k == 38 ? kUniDetune : kUniLock, 2, 180, 50)(e);
            e.render(&x[size_t(k * sr / 10)], uint32_t(sr / 10));
        }
        double step = 0; for (size_t i = 100; i < x.size(); ++i) step = std::max(step, double(std::fabs(x[i] - x[i - 1])));
        snprintf(t, sizeof t, "largest step %.3f, left over in lock %.5f", step, rms(x, 3.98, 4.0));
        report("changes_during_a_note", step < 0.25 && rms(x, 3.98, 4.0) < 1e-3, t);
    }
    // every mode with every wave: finite, sane level, close to the level without unison; block size doesn't matter
    for (int mode = 1; mode < kUniModeCount; ++mode)
    {
        double peak = 0, lo = 99, hi = -99, bs = 0; bool finite = true;
        for (int wave = 0; wave < kWaveCount; ++wave)
        {
            const Buf x = play(uni(mode, 8, 47, 25, 100, wave), 0.4, 40, true);
            for (float v : x) { if (!std::isfinite(v)) finite = false; peak = std::max(peak, double(std::fabs(v))); }
            const double db = 20 * std::log10(rms(x, 0.05, 0.4) / rms(play(uni(kUniOff, 2, 0, 0, 0, wave), 0.4, 40), 0.05, 0.4));
            lo = std::min(lo, db); hi = std::max(hi, db);
            if (wave == 0) bs = diff(x, play(uni(mode, 8, 47, 25, 100, wave), 0.4, 40, true, 512));
        }
        snprintf(t, sizeof t, "peak %.2f, level %+.1f .. %+.1f dB, block size %.5f", peak, lo, hi, bs);
        report(std::string("waves_") + kUniModeNames[mode], finite && peak < 4 && hi < 6 && bs < 0.02, t);
    }
    for (int n : { 0, 3, 8 })
    {
        const auto t0 = std::chrono::steady_clock::now();
        play([&](Engine& e) { uni(n ? kUniDetune : kUniOff, std::max(n, 2), 60, 12, 100, kWaveFatSaw)(e); e.params[pFilterMode] = 0; }, 3.0);
        printf("one second of audio with %d unison voices takes %.1f ms\n", n, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / 3);
    }
    printf(failures ? "FAILURES: %d\n" : "all ok\n", failures);
    return failures ? 1 : 0;
}
