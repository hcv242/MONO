// SPDX-License-Identifier: GPL-3.0-only
// Scale snap: the scales themselves, the nearest note, and that the cutoff only stands on notes of the scale whatever moves it.
#include "../plugins/MONO/MonoDSP.hpp"
#include <cstdio>
#include <functional>
#include <set>
#include <string>
using namespace mono;
static int failures = 0;
static void report(const std::string& n, bool ok, const std::string& more = "") { std::printf("%-34s %s  %s\n", n.c_str(), more.c_str(), ok ? "ok" : "FAIL"); if (!ok) ++failures; }
static const int sr = 48000;
static bool in(int scale, int key, int note) { return kScales[scale].notes >> ((note - key + 240) % 12) & 1; }
// the cutoff the meters show for filter f, as a MIDI note, every ms of a note
static std::vector<double> notes(int f, const std::function<void(Engine&)>& set, int note = 43, int vel = 90)
{
    Engine e; e.setSampleRate(sr); e.params[pOscPhase] = 1; e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterEnvAmt] = 0; e.params[pCutoffHz] = 300; e.params[pF2Cutoff] = 700; e.params[pF2Mode] = 1; e.params[pFilterMode] = 1; set(e);
    std::vector<double> r; std::vector<float> x(48); float at[2 * kMeterPairs]; const int p = f ? pF2Cutoff : pCutoffHz; int i = 0; while (kMeters[i].param != p) ++i;
    for (int b = 0; b < 1000; ++b)
    {
        e.setTransport(true, b * 0.002, 120.0); if (b == 0) e.noteOn(note, vel);
        e.render(x.data(), 48); e.meters(at); if (at[i] < 0) continue;
        const float lo = f ? 20.0f : 5.0f; const double hz = lo + (20000.0 - lo) * std::pow(double(at[i]), 4.0);
        if (hz < 19000) r.push_back(69 + 12 * std::log2(hz / 440.0));
    }
    return r;
}
static std::vector<float> play(const std::function<void(Engine&)>& set, int n = sr)
{
    Engine e; e.setSampleRate(sr); e.params[pOscPhase] = 1; e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterEnvAmt] = 0; e.params[pFilterMode] = 1; set(e);
    std::vector<float> x(static_cast<size_t>(n)); for (int p = 0; p < n; p += 64) { e.setTransport(true, p / double(sr) * 2, 120); if (!p) e.noteOn(43, 90); e.render(&x[size_t(p)], uint32_t(std::min(64, n - p))); } return x;
}
static double diff(const std::vector<float>& a, const std::vector<float>& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, double(std::fabs(a[i] - b[i]))); return d; }

int main()
{
    std::set<int> bits; std::set<std::string> names; bool ok = true;
    for (int s = 1; s < kScaleCount; ++s) { ok &= (kScales[s].notes & 1) && kScales[s].notes < 4096; bits.insert(kScales[s].notes); names.insert(kScales[s].name); }
    report("scales_differ", ok && int(bits.size()) == kScaleCount - 1 && int(names.size()) == kScaleCount - 1, std::to_string(kScaleCount - 1));

    ok = true;                                       // against looking at every note
    for (int s = 1; s < kScaleCount; ++s) for (int k = 0; k < 12; ++k)
    {
        ScaleSnap z; z.set(s, k);
        for (double x = -10.03; x < 140; x += 0.37)
        {
            double best = 1e9; for (int n = -30; n < 170; ++n) if (in(s, k, n)) best = std::min(best, std::fabs(n - x));
            const double y = z.note(x); if (y != std::floor(y) || !in(s, k, int(y)) || std::fabs(std::fabs(y - x) - best) > 1e-9) ok = false;
        }
    }
    report("nearest_note", ok);
    { ScaleSnap z; z.set(1, 0); report("a_440_stays", std::fabs(std::exp2(z.octaves(std::log2(440.0))) - 440.0) < 1e-6 && std::fabs(std::exp2(z.octaves(std::log2(231.0))) - 233.0819) < 1e-3); }

    const auto find = [](const char* n) { for (int s = 0; s < kScaleCount; ++s) if (std::string(kScales[s].name) == n) return s; return -1; };
    struct Way { const char* name; std::function<void(Engine&)> set; };
    const Way ways[] = {
        { "envelope", [](Engine& e) { e.params[pFilterEnvAmt] = e.params[pF2Env] = 48; e.params[pFAttack] = 200; e.params[pFDecay] = 700; } },
        { "lfo", [](Engine& e) { e.params[lfoAmount(kLfoCutoff, 0)] = 30; e.params[lfoParam(kLfoCutoff, kLfoRate)] = 8; e.params[pMod1Src] = kSrcModEnv; e.params[pMod1Dst] = kDstCutoff2; e.params[pMod1Amt] = 60; } },
        { "matrix", [](Engine& e) { e.params[pMod1Src] = kSrcFilterEnv; e.params[pMod1Dst] = kDstCutoff; e.params[pMod1Amt] = 70; e.params[pMod2Src] = kSrcAmpEnv; e.params[pMod2Dst] = kDstCutoff2; e.params[pMod2Amt] = -37; e.params[pAmpAttack] = 500; } },
        { "key_velocity", [](Engine& e) { e.params[pFilterKeyTrack] = e.params[pF2Key] = 63; e.params[pFilterVel] = e.params[pF2Vel] = 41; } },
        { "all_at_once", [](Engine& e) { e.params[pFilterEnvAmt] = e.params[pF2Env] = 33; e.params[lfoAmount(kLfoCutoff, 0)] = -25; e.params[pFilterKeyTrack] = e.params[pF2Key] = 100; e.params[pFilterVel] = 30; } } };
    for (const Way& w : ways) for (int f = 0; f < 2; ++f)
    {
        const int scale = find(f ? "Altered" : "Bebop Dominant"), key = f ? 9 : 4;
        const auto with = [&](Engine& e) { w.set(e); e.params[pScaleKey] = float(key); e.params[f ? pF2Scale : pF1Scale] = float(scale); };
        const auto a = notes(f, with), b = notes(f, w.set); double off = 0; std::set<int> seen;
        for (double x : a) { const int n = int(std::floor(x + 0.5)); off = std::max(off, in(scale, key, n) ? std::fabs(x - n) : 9.0); seen.insert(n); }
        double loose = 0; for (double x : b) loose = std::max(loose, std::fabs(x - std::floor(x + 0.5)));
        char t[100]; std::snprintf(t, sizeof t, "filter %d: %d notes, %.3f st off (without: %.2f)", f + 1, int(seen.size()), off, loose);
        report(w.name, !a.empty() && a.size() == b.size() && off < 0.02 && loose > 0.05 && (std::string(w.name) == "key_velocity" || seen.size() > 4), t);
    }
    // what is heard: a cutoff between two notes sounds as one on the note; a sweep differs, and has no clicks
    const auto at = [](float hz, int scale) { return [=](Engine& e) { e.params[pCutoffHz] = hz; e.params[pF1Scale] = float(scale); }; };
    report("sounds_as_the_note", diff(play(at(452, 1)), play(at(440, 0))) < 1e-3 && diff(play(at(452, 0)), play(at(440, 0))) > 2e-3);
    report("off_changes_nothing", diff(play([](Engine& e) { e.params[pScaleKey] = 5; e.params[pFilterEnvAmt] = 40; }), play([](Engine& e) { e.params[pFilterEnvAmt] = 40; })) == 0);
    {   // a sine through a low pass whose cutoff jumps by octaves: the largest bend of the wave, against the same sweep without steps
        const auto bend = [&](int scale) { const auto x = play([=](Engine& e) { e.params[pWave] = kWaveSine; e.params[pTune] = 12; e.params[pCutoffHz] = 60; e.params[pResonance] = 20; e.params[pFilterEnvAmt] = 60; e.params[pFAttack] = 1000; e.params[pFDecay] = 5000; e.params[pF1Scale] = float(scale); });
            double m = 0; for (size_t i = 4802; i < x.size(); ++i) m = std::max(m, double(std::fabs(x[i] - 2 * x[i - 1] + x[i - 2]))); return m; };
        const double s = bend(find("Octaves")), p = bend(0); report("no_clicks", s < 4 * p, std::to_string(s / p)); }
    std::printf("%d FAILED\n", failures);
    return failures != 0;
}
