// Offline test of the mod matrix: sources, destinations, and no change while nothing is routed.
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
    e.params[pOscPhase] = 1;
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

    // half-filled slots leave the sound exactly as it is
    report("nothing_routed", diff(base, play([](Engine& e) {
        route(e, 0, kSrcRandom, kDstOff, 100); route(e, 1, kSrcOff, kDstCutoff, 100); route(e, 2, kSrcVelocity, kDstPitch, 0); })) == 0.0);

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
        Engine e; e.setSampleRate(sr); e.params[pOscPhase] = 1; route(e, 0, kSrcRandom, kDstVolume, 100);
        for (int i = 0; i < 6; ++i)
        {
            Buf x(size_t(sr / 4)); e.noteOn(43, 127); e.render(x.data(), uint32_t(x.size())); e.noteOff(43);
            lv[i] = rms(x, 0.05, 0.2);
            for (int k = 0; k < i; ++k) if (std::fabs(lv[k] - lv[i]) < 1e-4) differ = false;
        }
        snprintf(t, sizeof t, "levels %.2f %.2f %.2f %.2f %.2f %.2f", lv[0], lv[1], lv[2], lv[3], lv[4], lv[5]);
        report("random_per_note", differ, t);
    }
    {   // Wave: as if the shape was chosen in the menu, for the note
        auto by = [&](int from, float amt) { return play([&](Engine& e) { e.params[pWave] = float(from); route(e, 0, kSrcVelocity, kDstWave, amt); }, sr / 4, 43, 127); };
        auto menu = [&](int w) { return play([&](Engine& e) { e.params[pWave] = float(w); }, sr / 4, 43, 127); };
        double worst = 0; for (int to : { 1, 4, 10, 12, 20, 22, 26, 33 }) worst = std::max(worst, diff(by(0, float(to) / 36 * 100), menu(to)));
        worst = std::max({ worst, diff(by(22, -100), menu(0)), diff(by(30, -20.0f / 36 * 100), menu(10)) });
        snprintf(t, sizeof t, "%.5f apart", worst); report("wave_as_from_the_menu", worst < 1e-4, t);
        // LFO 4 follows the wave the note has: morph in a Plaits wave, though the menu shows one of MONO's
        auto lfo4 = [&](int from, float amt) { return play([&](Engine& e) { e.params[pWave] = float(from); route(e, 0, kSrcVelocity, kDstWave, amt); e.params[lfoAmount(kLfoMorph, 0)] = 30; for (int k = 0; k < 2; ++k) e.params[lfoPoint(kLfoMorph, k)] = float(lfoPack(k * 768, 100, 0)); }, sr / 4, 43, 127); };
        snprintf(t, sizeof t, "%.5f, against no LFO %.3f", diff(lfo4(0, 2200.0f / 36), lfo4(22, 0)), diff(lfo4(22, 0), menu(22))); report("wave_and_lfo_4", diff(lfo4(0, 2200.0f / 36), lfo4(22, 0)) < 1e-3 && diff(lfo4(22, 0), menu(22)) > 0.02, t);
        // an envelope that goes through the whole list during a note, with unison and in Poly: no jumps beyond the waves' own, nothing breaks
        for (int poly = 0; poly < 2; ++poly)
        {
            Engine e; e.setSampleRate(sr); e.params[pWave] = 0; e.params[pMAttack] = 900; e.params[pMSustain] = 0; e.params[pMDecay] = 900; e.params[pMDst] = kDstWave; e.params[pMAmt] = 100; e.params[pUniMode] = kUniDetune; e.params[pAmpDecay] = kAmpDecayInf;
            if (poly) { e.params[pPlayMode] = kPlayPoly; e.params[pPolyVoices] = 4; route(e, 0, kSrcRandom, kDstWave, 100); }
            Buf x(480); bool finite = true; double peak = 0; for (int i = 0; i < 300; ++i) { if (i % 60 == 0) e.noteOn(40 + i / 30, 100); if (i % 60 == 50 && poly) e.noteOff(40 + i / 30 - 1); e.render(x.data(), 480); for (float v : x) { finite = finite && std::isfinite(v); peak = std::max(peak, double(std::fabs(v))); } }
            snprintf(t, sizeof t, "peak %.2f", peak); report(poly ? "wave_sweep_poly" : "wave_sweep", finite && peak < 8, t);
        }
        {   // Random: each note its own, two at once in Poly
            Engine e; e.setSampleRate(sr); e.params[pWave] = 6; e.params[pPlayMode] = kPlayPoly; route(e, 0, kSrcRandom, kDstWave, 15); Buf x(4800), y(4800), z(4800); e.params[pOscPhase] = 1;
            e.noteOn(43, 100); e.render(x.data(), 4800); e.allNotesOff(); e.render(z.data(), 4800); e.noteOn(43, 100); e.render(y.data(), 4800); report("wave_random_per_note", diff(x, y) > 0.05);
        }
    }
    // every destination changes the sound in both directions, and stays finite and near the level the knobs alone can reach with every filter and type
    for (int dst = 1; dst < kModDstCount; ++dst)
    {
        if (dst == kDstGlide || (dst >= kDstAmpSustain && dst <= kDstSpread) || dst >= kDstAmpRCurve) continue;    // need more than one held note: lfo_test.cpp, voice_test.cpp (Spread)
        const bool plaits = dst >= kDstO1Harm && dst <= kDstO1Aux, late = dst > kDstSpread;
        double least = 1e9, peak = 0, knob = 0; bool finite = true;
        for (float amt : { -100.0f, 100.0f })
            for (int m = 1; m < kFilterTotal; ++m)     // not Off
            {
                auto f = [&](bool on) { return play([&](Engine& e) {
                    e.params[pFilterMode] = float(m); if (plaits) for (int o = 0; o < 1; ++o) e.params[oscParam(o, kOscWave)] = kWaveCount + 10; else if (dst >= kDstUniPhase && !late) { e.params[pUniMode] = kUniDetune; e.params[pUniBlend] = 50; } if (dst >= kDstPitchAttack && !late) { e.params[pPitchDepth] = 12; e.params[pPAttack] = 20; } for (int o = 0; o < 1; ++o) e.params[oscParam(o, kOscSubLevel)] = -6; if (dst >= kDstCutoff2) { e.params[pF2Mode] = float(m); e.params[pFilterMode] = kFiltBypass; e.params[pF2Env] = 40; e.params[pF2Cutoff] = 300; e.params[pF2Key] = 50; e.params[pF2Vel] = 50; e.params[pF2Resonance] = 50; e.params[pF2Drive] = 10; } e.params[pDrive] = 10;
                    e.params[pFilterDrive] = 10; e.params[pAmpDecay] = dst == kDstAmpDecay || dst == kDstAmpDCurve ? 100 : 600;
                    if (dst == kDstWave) e.params[pWave] = 11; if (dst >= kDstO2Level) { e.params[pO2Level] = -6; e.params[pO2Semi] = 5; if (dst >= kDstO2Fm) e.params[dst - kDstO2Fm + pO2Fm] = 40; }                      // room on both sides
                    if (dst == kDstOsc1Phase) e.params[pOscPhase] = 181;            // from 0 or 1 degrees down there is only "free"
                    if (dst == kDstDriveTone && !on) e.params[pDriveTone] = amt;    // the knob itself at its ends
                    for (int o = 0; o < 1; ++o) e.params[oscParam(o, kOscAux)] = 50; e.params[pFilterKeyTrack] = 50; e.params[pFilterVel] = 50; e.params[pBellGain] = -12;
                    if (on) route(e, 0, kSrcVelocity, dst, amt); }, sr / 8); };
                const Buf x = f(true);
                const Buf y = f(false);
                // a short attack is over before a held sample or an empty delay line lets it be heard; fewer bits are a small change
                const bool slow = (dst == kDstAmpACurve || dst == kDstFilterACurve) && m >= kFiltFx, bits = m == kFiltFx + kFxCrush && (dst == kDstResonance || dst == kDstResonance2);
                if (!slow) least = std::min(least, diff(x, y) * (bits ? 2.0 : 1.0));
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
    {   // Decapitator against the chain of the DRIVE_Decapitator device, object by object: DRIVE 10..100 there is 3.6..36 dB here
        double worst = -200; const auto t2 = [](double a) { return a + std::fabs(a); };
        for (double D : { 10., 25., 50., 75., 100. }) for (double hz : { 55., 220. }) for (double amp : { .1, .8 })
        {
            const double g = std::pow(10, (-2.12476476 + .3716431 * D + .01044788 * t2(D - 25) - .10140034 * t2(D - 50)) / 20), b = -.219 - .00104 * D - .00282 * t2(D - 25) + .00974 * t2(D - 50), l = .809 - .00264 * D + .00006 * t2(D - 25) + .0009 * t2(D - 50);
            Saturator s; double x1 = 0, y1 = 0, u1 = 0, v1 = 0, e = 0, p = 0;
            for (int i = 0; i < 48000; ++i)
            {
                const double x = amp * std::sin(2 * kPi * hz * i / 48000); y1 = x - x1 + .99633087 * y1; x1 = x; const double u = std::tanh(y1 * g + b); v1 = u - u1 + .9977372 * v1; u1 = u;
                const double q = s.process(float(x), float(D * .36), kDrvDecapitator, 48000); if (i > 24000) { e += (q - l * v1) * (q - l * v1); p += l * l * v1 * v1; }
            }
            worst = std::max(worst, 10 * std::log10(e / p));
        }
        printf("Decapitator: at most %.1f dB from the device\n", worst); report("decapitator", worst < -50);
    }
    {   // the device's presets: written while the sound goes on, called with one value
        auto d = std::make_unique<DevicePresets>(); float p[kParamCount]; for (int i = 0; i < kParamCount; ++i) p[i] = 7; p[pSongDelay] = 3; bool ok = d->load(1, p) == -1 && p[pCutoffHz] == 7 && !d->take(pCutoffHz, 500);
        d->write(1); ok = ok && d->take(pCutoffHz, 500) && d->take(pSfzFirst, 9) && !d->take(pSongDelay, 5); const auto all = d->write(66); d->take(pCutoffHz, 900); const auto one = d->write(2 + 4); d->take(pCutoffHz, 901); d->write(34 + 5); d->write(34 + 5); d->write(0);
        ok = ok && all.first == 0 && all.second == kPresetCount && one.first == 4 && one.second == 5 && !d->take(pCutoffHz, 1); report("device_presets_written", ok);
        ok = d->load(1 + 32, p) == 0 && p[pCutoffHz] == 500 && p[pSfzFirst] == 7 && p[pSongDelay] == 3; ok = ok && d->load(5, p) == 4 && p[pCutoffHz] == 900 && p[pSfzFirst] == 7; p[pCutoffHz] = 1;
        ok = ok && d->load(5, p) == -1 && p[pCutoffHz] == 1 && d->load(5 + 32, p) == 4 && p[pCutoffHz] == 900 && d->load(0, p) == -1 && d->load(6, p) == 5 && p[pCutoffHz] == 901 && p[pSfzFirst] == 9; report("device_presets_called", ok);
        d->write(1); d->passed(2); ok = d->hold; d->write(2); d->passed(2); ok = ok && d->hold; d->take(pCutoffHz, 2); d->passed(1); d->write(1); d->take(pCutoffHz, 77); d->write(66); ok = ok && d->slots[4][pCutoffHz] == 900; d->write(0); report("device_presets_give_up", ok && !d->hold && !d->take(pCutoffHz, 1));
    }
    {   // a plugin preset saved before the matrix existed loads with it off, and a saved matrix comes back
        PresetBank bank; float p[kParamCount]; for (int i = 0; i < kParamCount; ++i) p[i] = 77;
        bank.deserialize("3 cutoff=40\n"); bank.recall(2, p);
        bool ok = p[pCutoff] == 40; for (int i = pMod1Src; i <= pMod6Amt; ++i) ok = ok && p[i] == kParamInfo[i].def; for (int i = pMAttack; i < kParamCount; ++i) ok = ok && (!isPresetParam(i) || p[i] == kParamInfo[i].def);
        p[pMod4Src] = 3; p[pMod4Amt] = -55; bank.store(9, p);
        bank.deserialize("5 filter_mode=2 filter_type=2 cutoff=30\n6 filter_type=1 filter_mode=8\n7 filter_mode=20\n");
        float q[kParamCount] = {}; bank.recall(4, q); const bool a = q[pFilterMode] == 21 && q[pUniMode] == 0;
        bank.recall(5, q); const bool b = q[pFilterMode] == 18; bank.recall(6, q);
        report("plugin_presets_filter_type", a && b && q[pFilterMode] == 21);
        bank.clear(); bank.store(9, p);
        PresetBank again; again.deserialize(bank.serialize().c_str()); again.recall(9, p);
        // the lists of 1.8.0: every destination and filter that is still there keeps its name
        static const char* const was[] = { "Off", "Pitch", "Osc Level", "", "Sub Level", "Cutoff", "Resonance", "Filter Drive", "Filter Env", "Filter Decay", "Drive", "Drive Tone", "Amp Decay", "Volume", "Uni Phase", "Uni Detune", "Uni Blend", "",
            "Harmonics", "Timbre", "Morph", "", "", "", "Aux", "", "", "Glide", "Filter Key", "Filter Vel", "Mud", "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth", "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve",
            "Amp Sustain", "Amp Release", "Flt Sustain", "Flt Release", "Pit Sustain", "Pit Release", "Spread", "", "Osc Phase", "", "", "", "", "", "", "", "", "", "Cutoff 2", "Resonance 2", "Flt 2 Drive", "Flt 2 Env", "Flt 2 Key", "Flt 2 Vel" };
        bool lists = sizeof was / sizeof *was == 66;
        for (int i = 0; i < 66; ++i) lists = lists && std::string(kModDstNames[newDest(i)]) == (*was[i] ? was[i] : "Off");
        bank.deserialize("1 mod2_dst=24 menv_dst=65 f2_mode=27 filter_mode=0\n2 mod2_to=24 filter_model=0 f2_model=40\n"); bank.recall(0, q);
        lists = lists && q[pMod2Dst] == kDstO1Aux && q[pMDst] == kDstFilter2Vel && q[pF2Mode] == kFiltBypass && q[pFilterMode] == kFiltFat12; bank.recall(1, q);
        report("lists_of_1_8", lists && q[pMod2Dst] == 24 && q[pFilterMode] == 0 && q[pF2Mode] == 40);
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
