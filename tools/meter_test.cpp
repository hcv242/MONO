// Offline test of the meters: where the modulated knobs are, as the device shows it.
#include "../plugins/MONO/MonoDSP.hpp"
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
using namespace mono;
static int failures = 0;
static void report(const std::string& name, bool ok, const char* text = "") { if (!ok) ++failures; printf("%-30s %s  %s\n", name.c_str(), text, ok ? "ok" : "FAIL"); }
static int of(int dst) { for (int i = 0; i < kMeterCount; ++i) if (kMeters[i].dst == dst) return i; return -1; }
struct Run { std::unique_ptr<Engine> e{new Engine()}; float at[2 * kMeterPairs]; float x[4800], y[4800];
    Run(const std::function<void(Engine&)>& set, int frames = 2400, bool note = true) { e->setSampleRate(48000); e->params[pAmpDecay] = kAmpDecayInf; e->params[pFilterEnvAmt] = 0; set(*e); e->render(x, 64, y); if (note) e->noteOn(kRootNote, 127); more(frames); }
    void more(int frames) { for (int n = frames; n > 0; n -= 4800) e->render(x, uint32_t(std::min(n, 4800)), y); for (float& a : at) a = -1; e->meters(at); }
    int seen() const { int n = 0; for (float a : at) n += a >= 0; return n; } };
int main()
{
    char t[160];
    report("nothing_modulated", Run([](Engine&) {}).seen() == 0);
    report("nothing_without_a_note", Run([](Engine& e) { e.params[pFilterEnvAmt] = 48; e.params[pMod1Src] = kSrcVelocity; e.params[pMod1Dst] = kDstDrive; e.params[pMod1Amt] = 50; }, 2400, false).seen() == 0);
    // every meter: the knob turned by hand and the same knob moved by the matrix read alike, and only that one is seen
    int wrong = 0, others = 0;
    for (int i = 0; i < kMeterCount; ++i)
    {
        const int dst = kMeters[i].dst, p = kMeters[i].param; const ParamInfo& q = kParamInfo[p];
        const auto base = [&](Engine& e) { e.params[pF2Mode] = kFiltFat24; if (p == pPitchDepth) return; if (dst == kDstPitch) return; e.params[p] = p == pCutoffHz || p == pF2Cutoff ? 200.0f : q.taper < 0 ? -20.0f : q.min + 0.25f * (q.max - q.min); };
        Run r([&](Engine& e) { base(e); e.params[pMod1Src] = kSrcVelocity; e.params[pMod1Dst] = float(dst); e.params[pMod1Amt] = 10; });
        Engine still; base(still); const float at = meterPlace(i, still.params[p]);
        if (!(r.at[i] > at + 0.002f && r.at[i] <= 1.0f)) { ++wrong; printf("  %s: %.3f, the knob %.3f\n", kModDstNames[dst], r.at[i], at); }
        int more = r.seen() - 1; if (dst == kDstFilterEnv || dst == kDstFilterKey || dst == kDstFilterVel || dst == kDstFilter2Env || dst == kDstFilter2Key || dst == kDstFilter2Vel) --more;     // the cutoff moves too
        if (dst == kDstPitchDepth) --more;
        if (more) { ++others; printf("  %s: %d others are seen\n", kModDstNames[dst], more); }
    }
    std::snprintf(t, sizeof t, "%d meters, %d wrong, %d with others", kMeterCount, wrong, others); report("every_meter", !wrong && !others, t);
    {   // Env Time shows on the six knobs it moves, in its source's colour
        Run r([](Engine& e) { e.params[pAmpDecay] = 500; e.params[pMod1Src] = kSrcModEnv; e.params[pMod1Dst] = kDstEnvTime; e.params[pMod1Amt] = 50; e.params[pMSustain] = 100; });
        bool ok = r.seen() == 6; for (int d : { kDstAmpDecay, kDstFilterDecay, kDstPitchDecay, kDstAmpRelease, kDstFilterRelease, kDstPitchRelease }) ok = ok && r.at[of(d)] > meterPlace(of(d), r.e->params[kMeters[of(d)].param]) && r.e->hue(d) == kHueModEnv;
        report("env_time_on_six_knobs", ok);
    }
    {   // the cutoff follows the filter envelope, and the LFO moves its knob up and down
        Run r([](Engine& e) { e.params[pFilterEnvAmt] = 48; e.params[pFDecay] = 300; e.params[pCutoffHz] = 200; }, 480); const float a = r.at[of(kDstCutoff)]; r.more(4800); const float b = r.at[of(kDstCutoff)]; r.more(24000); const float c = r.at[of(kDstCutoff)];
        std::snprintf(t, sizeof t, "%.3f, %.3f, %.3f, the knob %.3f", a, b, c, meterPlace(of(kDstCutoff), 200)); report("cutoff_follows_the_envelope", a > b && b > c && std::fabs(c - meterPlace(of(kDstCutoff), 200)) < 0.01, t);
        Run l([](Engine& e) { e.params[lfoAmount(kLfoRes, 0)] = 100; e.params[pResonance] = 0; e.params[lfoParam(kLfoRes, kLfoRate)] = 20; e.params[lfoParam(kLfoRes, kLfoMode)] = kLfoRetrig; }, 480); float lo = 1, hi = 0; for (int k = 0; k < 60; ++k) { l.more(960); lo = std::min(lo, l.at[of(kDstResonance)]); hi = std::max(hi, l.at[of(kDstResonance)]); }
        std::snprintf(t, sizeof t, "%.2f .. %.2f", lo, hi); report("the_lfo_moves_its_knob", lo < 0.1 && hi > 0.9, t);
        l.e->noteOff(kRootNote); l.more(48000); report("gone_after_the_note", l.seen() == 0);
    }
    {   // whose colour: every LFO and envelope its own, the deepest one if there are more, and orange for the rest
        const auto hue = [](int dst, const std::function<void(Engine&)>& set, bool note = true) { return Run(set, 2400, note).e->hue(dst); };
        const auto route = [](Engine& e, int slot, int src, int dst, float amt) { e.params[pMod1Src + 3 * slot] = float(src); e.params[pMod1Dst + 3 * slot] = float(dst); e.params[pMod1Amt + 3 * slot] = amt; };
        bool ok = true;
        for (int l = 0; l < kLfos; ++l) for (bool note : { true, false }) { const int dst = l == kLfoMorph ? int(kDstOsc1Phase) : kLfoWires[l].dst; ok = ok && hue(dst, [&](Engine& e) { e.params[lfoAmount(l, 0)] = -30; }, note) == kHueLfo1 + l; }
        report("lfo_colours", ok); ok = true;
        const int env[4][2] = { { kSrcAmpEnv, kHueAmpEnv }, { kSrcFilterEnv, kHueFilterEnv }, { kSrcPitchEnv, kHuePitchEnv }, { kSrcModEnv, kHueModEnv } };
        for (const auto& s : env) ok = ok && hue(kDstDrive, [&](Engine& e) { route(e, 2, s[0], kDstDrive, 40); }) == s[1];
        ok = ok && hue(kDstDrive, [&](Engine& e) { route(e, 2, kSrcVelocity, kDstDrive, 40); }) == kHueOther && hue(kDstDrive, [&](Engine& e) { e.params[pMDst] = kDstDrive; e.params[pMAmt] = 20; }) == kHueModEnv;
        ok = ok && hue(kDstCutoff, [](Engine& e) { e.params[pFilterEnvAmt] = 48; }) == kHueFilterEnv && hue(kDstPitch, [](Engine& e) { e.params[pPitchDepth] = -12; }) == kHuePitchEnv;
        ok = ok && hue(kDstO2Level, [](Engine& e) { e.params[lfoAmount(kLfoLevel, 0)] = 50; }) == kHueLfo1 + kLfoLevel;
        report("envelope_colours", ok);
        const auto both = [&](float env_, float lfo, float vel) { return hue(kDstCutoff, [&](Engine& e) { e.params[pFilterEnvAmt] = env_; e.params[lfoAmount(kLfoCutoff, 0)] = lfo; e.params[pFilterVel] = vel; }); };
        report("the_deepest_has_the_colour", both(48, 24, 0) == kHueFilterEnv && both(12, 24, 0) == kHueLfo1 + kLfoCutoff && both(6, 0, 100) == kHueOther);
        Engine e; Meters m; float p[kParamCount]; Run r([&](Engine& q) { q.params[lfoAmount(kLfoRes, 0)] = 40; route(q, 0, kSrcAmpEnv, kDstO2Am, 50); }); m.now(*r.e, p); ok = true;
        for (int i = 0; i < 3 * kMeterHues; ++i) { const int v = int(p[pMeterFirst + kMeterPairs + kMeterMasks + i / 3]), n = v % kMeterRoom, h = i % 3 == 0 ? n / 169 : i % 3 == 1 ? n / 13 % 13 : n % 13;
            ok = ok && v / kMeterRoom == kMeterPairs + kMeterMasks + i / 3 && h == (i == of(kDstResonance) ? kHueLfo1 + kLfoRes : i == of(kDstO2Am) ? int(kHueAmpEnv) : i == of(kDstCutoff) && r.e->params[pFilterEnvAmt] != 0 ? int(kHueFilterEnv) : 0); }
        report("colours_to_the_device", ok);
    }
    {   // on the way to the device: a pair and its number in one value, exact in the 0..1 of the host
        Engine e; Meters m; float p[kParamCount]; bool ok = true; for (int i = 0; i < kParamCount; ++i) p[i] = kParamInfo[i].def;
        for (int g = 0; g < kMeterPairs; ++g) ok = ok && p[pMeterFirst + g] == float(g * kMeterRoom + kMeterRoom - 1);
        Run r([](Engine& q) { q.params[pMod1Src] = kSrcVelocity; q.params[pMod1Dst] = kDstVolume; q.params[pMod1Amt] = -50; });
        m.now(*r.e, p); const int i = of(kDstVolume), v = int(p[pMeterFirst + i / 2]) % kMeterRoom, mine = i % 2 ? v % 101 : v / 101; ok = ok && mine == int(r.at[i] * 99 + 0.5f);
        for (int k = 0; k < kMeterMasks; ++k) ok = ok && int(p[pMeterFirst + kMeterPairs + k]) == (kMeterPairs + k) * kMeterRoom + (i / 2 / 8 == k ? 1 << (i / 2 % 8) : 0);
        for (int x = 0; x <= kMeterMax; ++x) { const float n = float(x) / float(kMeterMax); if (int(double(n) * kMeterMax + 0.5) != x) { ok = false; break; } }
        r.e->allNotesOff(); r.more(4800); m.now(*r.e, p); const bool stays = int(p[pMeterFirst + kMeterPairs + i / 16]) % kMeterRoom != 0; for (int k = 0; k < 30; ++k) m.now(*r.e, p);
        report("to_the_device", ok && stays && int(p[pMeterFirst + kMeterPairs + i / 16]) % kMeterRoom == 0);
    }
    printf("%s\n", failures ? "FAILED" : "all passed"); return failures != 0;
}
