// Offline test of the mod matrix and its LFOs: sources, destinations, tempo sync, and no change while nothing is routed.
#include "../plugins/MONO/MonoDSP.hpp"
#include "../plugins/MONO/MonoPresets.hpp"
#include <chrono>
#include <cstdio>
#include <functional>
#include <vector>
using namespace mono;

static const int sr = 48000;
static int failures = 0;
static void report(const char* name, bool ok, const char* text = "")
{
    if (!ok) ++failures;
    printf("%-34s %s  %s\n", name, text, ok ? "ok" : "FAIL");
}
static void route(Engine& e, int slot, int src, int dst, float amt)
{
    e.params[pMod1Src + 3 * slot] = float(src); e.params[pMod1Dst + 3 * slot] = float(dst); e.params[pMod1Amt + 3 * slot] = amt;
}
typedef std::vector<float> Buf;
static Buf play(const std::function<void(Engine&)>& set, int samples = sr / 2, int note = 43, int vel = 90, int block = 64, bool song = false)
{
    Engine e; e.setSampleRate(sr);
    e.params[pPhaseReset] = 1;
    set(e);
    Buf x(static_cast<size_t>(samples));
    for (int p = 0; p < samples; p += block)
    {
        e.setTransport(song, p / double(sr) * 2.0, 120.0);
        if (p == 0) e.noteOn(note, vel);
        e.render(&x[p], uint32_t(std::min(block, samples - p)));
    }
    return x;
}
static double diff(const Buf& a, const Buf& b)
{
    double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, double(std::fabs(a[i] - b[i]))); return d;
}
static double rms(const Buf& x, double t0, double t1)
{
    double s = 0; const size_t a = size_t(t0 * sr), b = size_t(t1 * sr);
    for (size_t i = a; i < b; ++i) s += double(x[i]) * x[i];
    return std::sqrt(s / double(b - a));
}
static double hz(const Buf& x, double t0, double t1)
{
    int c = 0; double first = 0, last = 0;
    for (size_t i = size_t(t0 * sr) + 1; i < size_t(t1 * sr); ++i)
        if (x[i - 1] <= 0 && x[i] > 0) { const double t = i - x[i] / double(x[i] - x[i - 1]); if (!c) first = t; last = t; ++c; }
    return c > 1 ? sr * (c - 1) / (last - first) : 0;
}

int main()
{
    char t[160];
    auto plain = [](Engine&) {};
    const Buf base = play(plain);

    // half-filled slots and unused LFO settings leave the sound exactly as it is
    report("nothing_routed", diff(base, play([](Engine& e) {
        route(e, 0, kSrcLfo1, kDstOff, 100); route(e, 1, kSrcOff, kDstCutoff, 100); route(e, 2, kSrcLfo2, kDstPitch, 0);
        e.params[pLfo1Rate] = 20; e.params[pLfo2Shape] = 3; })) == 0.0);

    // the same thing done by a dedicated knob and by the matrix
    auto same = [&](const char* name, const Buf& a, const Buf& b, double tol) {
        const double d = diff(a, b), away = diff(a, base);
        snprintf(t, sizeof t, "differs by %.5f (from the plain sound: %.3f)", d, away); report(name, d < tol && away > 20 * tol, t); };
    auto noEnv = [](Engine& e) { e.params[pFilterEnvAmt] = 0; };
    same("filter_env_to_cutoff", play([](Engine& e) { e.params[pFilterEnvAmt] = 60; e.params[pFAttack] = 20; }),
         play([&](Engine& e) { noEnv(e); e.params[pFAttack] = 20; route(e, 5, kSrcFilterEnv, kDstCutoff, 100); }), 0.01);
    same("key_to_cutoff_tracks_1:1", play([](Engine& e) { e.params[pFilterKeyTrack] = 100; }, sr / 2, 55),
         play([](Engine& e) { route(e, 0, kSrcKey, kDstCutoff, 100); }, sr / 2, 55), 0.002);
    same("pitch_env_to_pitch", play([](Engine& e) { e.params[pPitchDepth] = 12; e.params[pPAttack] = 20; e.params[pPDecay] = 300; }),
         play([](Engine& e) { e.params[pPAttack] = 20; e.params[pPDecay] = 300; route(e, 0, kSrcPitchEnv, kDstPitch, 100); }), 0.05);
    {
        Buf a = play([](Engine& e) { e.params[pVelSens] = 100; }, sr / 2, 43, 64), b = play([](Engine& e) {
            e.params[pVelSens] = 0; e.params[pOutput] = 0; route(e, 0, kSrcVelocity, kDstVolume, 100); }, sr / 2, 43, 64);
        for (float& v : b) v *= float((64 / 127.0) / (1 + 64 / 127.0));
        same("velocity_to_volume", a, b, 0.001);
    }
    // LFO -> pitch: a square LFO at 1/4, 120 bpm: +12 st, then -12 st, each 250 ms long; locked to the song
    for (int mode = 0; mode < 3; ++mode)
    {
        const Buf x = play([&](Engine& e) {
            e.params[pWave] = kWave808Sine; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf;
            e.params[pLfo2Shape] = kLfoSquare; e.params[pLfo2Rate] = mode == 2 ? 21 : 8; e.params[pLfo2Retrig] = mode == 1;
            route(e, 3, kSrcLfo2, kDstPitch, 100); }, sr, 57, 127, 64, mode == 0);   // A3 = 220 Hz
        const double a = hz(x, 0.65, 0.74), b = hz(x, 0.8, 0.95);
        snprintf(t, sizeof t, "%.1f / %.1f Hz (want 440 / 110)", a, b);
        report(mode == 0 ? "lfo_synced_to_song" : mode == 1 ? "lfo_retrig_synced_rate" : "lfo_free_2_hz", std::fabs(a - 440) < 3 && std::fabs(b - 110) < 2, t);
    }
    // block size makes no difference, song position included; Random gives the same steps every time the song plays
    for (int shape = 0; shape < kLfoShapeCount; ++shape)
    {
        auto f = [&](Engine& e) { e.params[pLfo1Shape] = float(shape); e.params[pLfo1Rate] = 14; route(e, 0, kSrcLfo1, kDstCutoff, 50); };
        const double d = diff(play(f, sr / 2, 43, 90, 64, true), play(f, sr / 2, 43, 90, 480, true));
        snprintf(t, sizeof t, "differs by %.5f", d);
        report((std::string("lfo_block_size_") + kLfoShapeNames[shape]).c_str(), d < 0.01 && diff(play(f, sr / 2, 43, 90, 64, true), base) > 0.05, t);
    }
    // controllers: per note with MPE (channel 3 plays), the master channel counts too, other channels don't
    struct Ctl { const char* name; int src; std::function<void(Engine&, int)> move; };
    for (const Ctl& c : { Ctl{"wheel", kSrcWheel, [](Engine& e, int ch) { e.controlChange(ch, 1, 127); }},
                          Ctl{"pressure", kSrcPressure, [](Engine& e, int ch) { e.pressure(ch, 127); }},
                          Ctl{"slide", kSrcSlide, [](Engine& e, int ch) { e.controlChange(ch, 74, 127); }} })
    {
        double level[4];
        for (int k = 0; k < 4; ++k)
        {
            Engine e; e.setSampleRate(sr); route(e, 0, c.src, kDstVolume, -100);
            Buf x(size_t(sr / 2)); e.noteOn(43, 127, 2);
            if (k) c.move(e, k == 1 ? 2 : k == 2 ? 0 : 5);
            e.render(x.data(), uint32_t(x.size())); level[k] = rms(x, 0.2, 0.4);
        }
        snprintf(t, sizeof t, "%.3f, own channel %.3f, master %.3f, other channel %.3f", level[0], level[1], level[2], level[3]);
        report(c.name, level[1] < 1e-3 && level[2] < 1e-3 && level[3] == level[0] && level[0] > 0.05, t);
    }
    {   // Random: a new value for each note
        double lv[6]; bool differ = true;
        Engine e; e.setSampleRate(sr); e.params[pPhaseReset] = 1; route(e, 0, kSrcRandom, kDstVolume, 100);
        for (int i = 0; i < 6; ++i)
        {
            Buf x(size_t(sr / 4)); e.noteOn(43, 127); e.render(x.data(), uint32_t(x.size())); e.noteOff(43);
            lv[i] = rms(x, 0.05, 0.2);
            for (int k = 0; k < i; ++k) if (std::fabs(lv[k] - lv[i]) < 1e-4) differ = false;
        }
        snprintf(t, sizeof t, "levels %.2f %.2f %.2f %.2f %.2f %.2f", lv[0], lv[1], lv[2], lv[3], lv[4], lv[5]);
        report("random_per_note", differ, t);
    }
    // every destination changes the sound in both directions, and stays finite and near the level the knobs alone can reach with every filter and type
    for (int dst = 1; dst < kModDstCount; ++dst)
    {
        if (dst == kDstGlide || dst >= kDstAmpSustain) continue;               // need more than one held note: lane_test.cpp, voice_test.cpp (Spread)
        double least = 1e9, peak = 0, knob = 0; bool finite = true;
        for (float amt : { -100.0f, 100.0f })
            for (int m = 0; m < kFilterCount; ++m)
            {
                auto f = [&](bool on) { return play([&](Engine& e) {
                    e.params[pFilterMode] = float(m); if (dst >= kDstO1Harm && dst <= kDstO2Aux) { e.params[pWave] = kWaveCount + 10; e.params[pOsc2Wave] = 1 + kWaveCount + 10; } else if (dst >= kDstUniPhase) { e.params[pUniMode] = kUniDetune; e.params[pUniBlend] = 50; } if (dst >= kDstPitchAttack) { e.params[pPitchDepth] = 12; e.params[pPAttack] = 20; } e.params[pOsc2Level] = -6; e.params[pSubLevel] = -6; e.params[pDrive] = 10;
                    e.params[pFilterDrive] = 10; e.params[pAmpDecay] = 600; e.params[pLfo1Rate] = 14; e.params[pLfo1Shape] = kLfoSquare;
                    if (dst == kDstDriveTone && !on) e.params[pDriveTone] = amt;    // the knob itself at its ends
                    if (on) route(e, 0, kSrcLfo1, dst, amt); }, sr / 8); };
                const Buf x = f(true);
                const Buf y = f(false);
                least = std::min(least, diff(x, y));
                for (float v : y) knob = std::max(knob, double(std::fabs(v)));
                for (float v : x) { if (!std::isfinite(v)) finite = false; peak = std::max(peak, double(std::fabs(v))); }
            }
        snprintf(t, sizeof t, "changes the sound by %.3f or more, peak %.2f (without it %.2f)", least, peak, knob);
        report((std::string("to_") + kModDstNames[dst]).c_str(), finite && least > 0.02 && peak < std::max(4.0, 1.25 * knob), t);
    }
    {   // an endless amp decay stays endless
        const Buf x = play([](Engine& e) { e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterEnvAmt] = 0; route(e, 0, kSrcVelocity, kDstAmpDecay, -100); }, 2 * sr);
        report("inf_decay_stays", rms(x, 1.8, 2.0) > 0.9 * rms(x, 0.2, 0.4));
        const Buf y = play([](Engine& e) { route(e, 0, kSrcVelocity, kDstAmpDecay, -100); }, sr);
        report("short_decay_ends", rms(y, 0.8, 1.0) < 1e-3 && rms(base, 0.3, 0.5) > 0.02);
    }
    {   // a plugin preset saved before the matrix existed loads with it off, and a saved matrix comes back
        PresetBank bank; float p[kParamCount]; for (int i = 0; i < kParamCount; ++i) p[i] = 77;
        bank.deserialize("3 cutoff=40\n"); bank.recall(2, p);
        bool ok = p[pCutoff] == 40; for (int i = pLfo1Shape; i <= pMod6Amt; ++i) ok = ok && p[i] == kParamInfo[i].def;
        p[pMod4Src] = 3; p[pMod4Amt] = -55; bank.store(9, p);
        bank.deserialize("5 filter_mode=2 filter_type=2 cutoff=30\n6 filter_type=1 filter_mode=8\n7 filter_mode=20\n");
        float q[kParamCount] = {}; bank.recall(4, q); const bool a = q[pFilterMode] == 20 && q[pUniMode] == 0;
        bank.recall(5, q); const bool b = q[pFilterMode] == 17; bank.recall(6, q);
        report("plugin_presets_filter_type", a && b && q[pFilterMode] == 20);
        bank.clear(); bank.store(9, p);
        PresetBank again; again.deserialize(bank.serialize().c_str()); again.recall(9, p);
        report("plugin_presets", ok && p[pMod4Src] == 3 && p[pMod4Amt] == -55);
    }
    {   // cost of six slots in use (information only)
        double ms[2];
        for (int on = 0; on < 2; ++on)
        {
            const auto t0 = std::chrono::steady_clock::now();
            play([&](Engine& e) { e.params[pAmpDecay] = kAmpDecayInf; if (on) for (int i = 0; i < 6; ++i) route(e, i, 1 + i, 1 + 2 * i, 30); }, 4 * sr);
            ms[on] = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / 4;
        }
        printf("one second of audio takes %.1f ms, with six slots in use %.1f ms\n", ms[0], ms[1]);
    }
    printf(failures ? "FAILURES: %d\n" : "all ok\n", failures);
    return failures ? 1 : 0;
}
