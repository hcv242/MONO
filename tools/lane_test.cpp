// Offline test of the lanes (multi-point envelopes): curve shapes, tempo sync, modes, gating, and every destination.
#include "../plugins/MONO/MonoDSP.hpp"
#include "../plugins/MONO/MonoPresets.hpp"
#include <array>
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
typedef std::vector<float> Buf;
struct Note { double beat; int note; bool on; };
static Buf play(const std::function<void(Engine&)>& set, double seconds = 1, int block = 64, bool song = true, std::vector<Note> notes = {{0, 43, true}})
{
    Engine e; e.setSampleRate(sr);
    e.params[pPhaseReset] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pWave] = kWaveSine; e.params[pAmpDecay] = kAmpDecayInf; e.params[pVelSens] = 0;
    set(e);
    Buf x(size_t(seconds * sr)); size_t next = 0;
    for (int p = 0; p < int(x.size()); p += block)
    {
        e.setTransport(song, p / double(sr) * 2.0, 120.0);
        for (; next < notes.size() && notes[next].beat * 0.5 * sr < p + block; ++next)
            if (notes[next].on) e.noteOn(notes[next].note, 100); else e.noteOff(notes[next].note);
        e.render(&x[p], uint32_t(std::min(block, int(x.size()) - p)));
    }
    return x;
}
static double diff(const Buf& a, const Buf& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, double(std::fabs(a[i] - b[i]))); return d; }
static double rms(const Buf& x, double t0, double t1)
{
    double s = 0; const size_t a = size_t(t0 * sr), b = size_t(t1 * sr);
    for (size_t i = a; i < b; ++i) s += double(x[i]) * x[i];
    return std::sqrt(s / double(b - a));
}
static void lane(Engine& e, int l, int dst, float amt, int rate, int mode, std::vector<std::array<float, 3>> pts)
{
    e.params[laneParam(l, 0)] = float(dst); e.params[laneParam(l, 1)] = amt; e.params[laneParam(l, 2)] = float(rate); e.params[laneParam(l, 3)] = float(mode);
    for (int k = 0; k < kLanePoints; ++k)
        for (int f = 0; f < 3; ++f) e.params[lanePoint(l, k, f)] = k < int(pts.size()) ? pts[size_t(k)][size_t(f)] : f ? 0.0f : -1.0f;
}

int main()
{
    char t[160];
    // the parameters sit where the helpers look for them
    bool names = true;
    for (int l = 0; l < kLanes; ++l)
        for (int k = 0; k < kLanePoints; ++k)
        {
            char n[16]; std::snprintf(n, sizeof n, "L%d P%02d C", l + 1, k + 1);
            names = names && std::string(n) == kParamInfo[lanePoint(l, k, 2)].name;
        }
    report("parameter_names", names && std::string("Lane3 Mode") == kParamInfo[laneParam(2, 3)].name);

    // Max's function object: half way through a line from 0 to 1 with curve 0.5 it gives 0.196434
    LaneShape s; float all[kParamCount] = {}; float* const p = all + lanePoint(0, 0, 0);
    for (int i = 0; i < kLanePoints; ++i) all[lanePoint(0, i, 0)] = -1.0f;
    s.set(all, 0, 16); report("no_points_is_zero", s.at(0.3) == 0.0);
    p[0] = 0; p[1] = 0; p[3] = 16; p[4] = 1; p[5] = 0.5f; s.set(all, 0, 16);
    std::snprintf(t, sizeof t, "%.4f", s.at(0.5)); report("curve_matches_max", std::fabs(s.at(0.5) - 0.196434) < 2e-3, t);
    p[5] = -0.5f; s.set(all, 0, 16); report("curve_negative_mirrors", std::fabs(s.at(0.5) - (1 - 0.196434)) < 2e-3);
    p[1] = 1; p[4] = 0; s.set(all, 0, 16); report("curve_falling", std::fabs(s.at(0.5) - 0.196434) < 2e-3);
    bool ends = true;
    for (float c : {-1.0f, -0.3f, 0.0f, 0.3f, 1.0f}) { p[5] = c; s.set(all, 0, 16); ends = ends && std::fabs(s.at(0) - 1) < 1e-9 && std::fabs(s.at(1 - 1e-9)) < 1e-4 && s.at(1) == 0 && std::isfinite(s.at(0.5)); }
    report("curve_reaches_both_ends", ends);

    // 32 steps: the point in step 25 (one of points 17..32) counts there and is left out with 16 steps
    p[0] = 0; p[1] = 1; p[3] = 8; p[4] = 1; p[5] = 0; const int q = lanePoint(0, 20, 0); all[q] = 24; all[q + 1] = 0;
    s.set(all, 0, 32); const bool wide = std::fabs(s.at(20 / 32.0) - 0.25) < 1e-9 && s.at(30 / 32.0) == 0.0 && s.at(4 / 32.0) == 1.0;
    s.set(all, 0, 16); report("points_beyond_the_steps", s.at(0.9) == 1.0 && s.n == 2 && wide);

    // settings without a destination change nothing
    auto plain = [](Engine&) {};
    const Buf base = play(plain);
    report("unused_lanes_change_nothing", diff(base, play([](Engine& e) { lane(e, 0, kDstOff, 100, 8, 1, {{0, 1, 0}, {8, 0, -0.5f}, {16, 1, 0}}); })) == 0.0);

    // gate on Volume, one beat (0.5 s) long, first half open. Loop follows the song position, whatever the block size
    const std::vector<std::array<float, 3>> gate = {{0, 1, 0}, {8, 1, 0}, {8.01f, 0, 0}, {15.99f, 0, 0}};
    auto gated = [&](Engine& e) { lane(e, 0, kDstVolume, 100, 8, kLaneLoop, gate); };
    const Buf g = play(gated, 2);
    const double open = rms(g, 0.52, 0.74), shut = rms(g, 0.77, 0.99), full = rms(base, 0.52, 0.74);
    std::snprintf(t, sizeof t, "open %.3f of %.3f, shut %.6f", open, full, shut);
    report("gate_on_volume", std::fabs(open / full - 1) < 0.01 && shut < 1e-3 * full, t);
    const Buf g1 = play(gated, 2, 37);
    std::snprintf(t, sizeof t, "%.5f", diff(g, g1)); report("same_for_any_block_size", diff(g, g1) < 0.02, t);
    const Buf duck = play([&](Engine& e) { lane(e, 1, kDstVolume, -100, 8, kLaneLoop, gate); }, 2);
    report("negative_amount_ducks", rms(duck, 0.52, 0.74) < 1e-3 * full && std::fabs(rms(duck, 0.77, 0.99) / full - 1) < 0.01);
    const Buf viaMatrix = play([&](Engine& e) { lane(e, 2, kDstOff, 0, 8, kLaneLoop, gate); e.params[pMod1Src] = kSrcLane3; e.params[pMod1Dst] = kDstVolume; e.params[pMod1Amt] = 100; }, 2);
    report("source_in_the_mod_matrix", diff(viaMatrix, g) < 1e-6);

    // Seq: as long as the phase sequencer's steps, on or off
    const Buf sq = play([&](Engine& e) { lane(e, 0, kDstVolume, 100, kLaneRateSeq, kLaneLoop, {{0, 1, 0}, {1, 1, 0}, {1.00125f, 0, 0}, {1.99875f, 0, 0}}); e.params[pSeqRate] = 9; e.params[pSeqSteps] = 2; }, 2);
    report("length_of_the_sequencer", diff(sq, g) < 1e-6 && kLaneRateSeq == kLfoRateCount);          // 2 x 1/8 = 1/4
    const Buf s32 = play([&](Engine& e) { lane(e, 0, kDstVolume, 100, kLaneRateSeq, kLaneLoop, {{0, 1, 0}, {16, 1, 0}, {16.02f, 0, 0}, {31.98f, 0, 0}}); e.params[pSeqRate] = 15; e.params[pSeqSteps] = 32; }, 2);
    report("32_steps_long", std::fabs(rms(s32, 0.02, 0.48) / full - 1) < 0.01 && rms(s32, 0.52, 0.98) < 1e-3 * full && rms(s32, 1.02, 1.48) > 0.99 * full);   // 32 x 1/64 = 2 beats, 1 s

    // a note on beat 0.5: Loop is shut there, Retrig opens with the note; Once plays a single time
    const std::vector<Note> late = {{0.5, 43, true}};
    const Buf lo = play(gated, 2, 64, true, late);
    const Buf re = play([&](Engine& e) { lane(e, 0, kDstVolume, 100, 8, kLaneRetrig, gate); }, 2, 64, true, late);
    const Buf on = play([&](Engine& e) { lane(e, 0, kDstVolume, 100, 8, kLaneOnce, gate); }, 2, 64, true, late);
    report("loop_ignores_the_note", rms(lo, 0.27, 0.49) < 1e-3 && rms(lo, 0.52, 0.74) > 0.9 * full);
    report("retrig_starts_with_the_note", rms(re, 0.27, 0.49) > 0.9 * full && rms(re, 0.52, 0.74) < 1e-3 && rms(re, 0.77, 0.99) > 0.9 * full);
    report("once_plays_once", rms(on, 0.27, 0.49) > 0.9 * full && rms(on, 0.52, 1.9) < 1e-3);
    // hard edges are rounded: no step bigger than the wave's own by much
    double step = 0, own = 0;
    for (size_t i = 1; i < g.size(); ++i) step = std::max(step, double(std::fabs(g[i] - g[i - 1])));
    for (size_t i = 1; i < base.size(); ++i) own = std::max(own, double(std::fabs(base[i] - base[i - 1])));
    std::snprintf(t, sizeof t, "%.4f, wave itself %.4f", step, own); report("edges_do_not_click", step < own + 0.04, t);

    // every destination does something and stays finite, at both ends of the amount
    int dead = 0, bad = 0;
    for (int d = 1; d < kDstSpread; ++d)                  // Spread needs a chord: voice_test.cpp
        for (float amt : {100.0f, -100.0f})
        {
            const bool plaits = (d >= kDstO1Harm && d <= kDstO2Morph) || d == kDstO1Aux || d == kDstO2Aux;
            auto sound = [&](Engine& e) {
                e.params[pWave] = plaits ? float(kWaveCount) : float(kWavePolySaw); e.params[pOsc2Wave] = plaits ? float(kWaveCount + 1) : 0.0f;
                e.params[pOscLevel] = e.params[pOsc2Level] = e.params[pSubLevel] = -9; e.params[pOsc2Detune] = 8;
                e.params[pFilterMode] = kFiltFat24; e.params[pCutoff] = 50; e.params[pFilterDrive] = 6; e.params[pDrive] = 12; e.params[pBellGain] = -12;
                e.params[pUniMode] = kUniDetune; e.params[pUniBlend] = 50; e.params[pGlide] = 100; e.params[pFilterKeyTrack] = 50; e.params[pFilterVel] = 50;
                e.params[pAmpAttack] = e.params[pFAttack] = e.params[pPAttack] = 50; e.params[pPDecay] = 100; e.params[pPitchDepth] = 12; e.params[pAmpDecay] = 500;
                if (d >= kDstAmpSustain) { e.params[pFDecay] = 60; e.params[pPDecay] = 60; e.params[pAmpDecay] = 60; e.params[pAmpAttack] = e.params[pFAttack] = e.params[pPAttack] = 5;
                    e.params[pAmpSustain] = e.params[pFSustain] = e.params[pPSustain] = 50; e.params[pAmpRelease] = 200; e.params[pFRelease] = 100; e.params[pPRelease] = 100; }
                e.params[pO1Aux] = e.params[pO2Aux] = 50;
                if (d >= kDstUniPhase && d <= kDstUniBlend) e.params[pUniMode] = d == kDstUniPhase ? kUniLock : kUniDetune;
            };
            const std::vector<Note> two = d >= kDstAmpSustain ? std::vector<Note>{{0, 43, true}, {0.7, 43, false}, {1, 48, true}, {1.6, 48, false}}
                                                                 : std::vector<Note>{{0, 43, true}, {0.5, 55, true}, {1, 48, true}};
            const Buf a = play(sound, 1, 64, true, two);
            const Buf b = play([&](Engine& e) { sound(e); lane(e, 0, d, amt, 8, kLaneLoop, {{0, 0, 0}, {8, 1, 0.3f}, {16, 0, -0.3f}}); }, 1, 64, true, two);
            for (float x : b) if (!std::isfinite(x) || std::fabs(x) > 20) { ++bad; break; }
            if (diff(a, b) < 1e-3) { ++dead; printf("  no effect: %s %+.0f\n", kModDstNames[d], amt); }
        }
    std::snprintf(t, sizeof t, "%d destinations, %d without effect, %d broken", kDstSpread - 1, dead, bad);
    report("every_destination", dead == 0 && bad == 0, t);

    // ---- ADSR
    auto level = [&](double from, double to, const Buf& x) { return rms(x, from, to) / full; };
    auto adsr = [&](float sus, float rel, bool oneShot, std::vector<Note> n, float decay = 100) { return play([&](Engine& e) {
        e.params[pAmpAttack] = 0; e.params[pAmpDecay] = decay; e.params[pAmpDecayCurve] = 0; e.params[pAmpSustain] = sus; e.params[pAmpRelease] = rel; e.params[pIgnoreNoteOff] = oneShot; }, 2, 64, true, n); };
    const std::vector<Note> held = {{0, 43, true}, {1, 43, false}};              // key down for 0.5 s
    Buf x = adsr(50, 400, false, held);
    std::snprintf(t, sizeof t, "sustain %.3f, half way through the release %.3f, after %.4f", level(0.2, 0.48, x), level(0.68, 0.72, x), level(0.95, 1.9, x));
    report("adsr_sustain_and_release", std::fabs(level(0.2, 0.48, x) - 0.5) < 0.01 && std::fabs(level(0.68, 0.72, x) - 0.25) < 0.02 && level(0.95, 1.9, x) < 1e-3, t);
    x = adsr(50, 0, false, held); report("adsr_no_release_ends_at_once", level(0.2, 0.48, x) > 0.49 && level(0.505, 1.9, x) < 1e-3);
    x = adsr(0, 400, false, {{0, 43, true}, {0.1, 43, false}}); report("adsr_release_during_decay", level(0.2, 0.25, x) > 0.1 && level(0.6, 1.9, x) < 1e-3);
    x = adsr(50, 200, true, held); report("adsr_one_shot_releases_itself", level(0.11, 0.13, x) > 0.4 && level(0.35, 1.9, x) < 1e-3);
    x = adsr(50, 400, false, held, kAmpDecayInf); report("adsr_endless_decay_releases", level(0.2, 0.48, x) > 0.99 && level(0.68, 0.72, x) > 0.4 && level(0.95, 1.9, x) < 1e-3);
    x = adsr(80, 1000, false, {{0, 43, true}, {0.5, 43, false}, {0.6, 50, true}, {1.6, 50, false}});
    report("adsr_new_note_during_release", level(0.45, 0.78, x) > 0.79 && level(0.45, 0.78, x) < 0.81);
    x = adsr(80, 1000, false, {{0, 43, true}, {0.5, 50, true}, {0.8, 50, false}, {2, 43, false}});     // legato: back to the held key, no release yet
    report("adsr_legato_keeps_sustain", std::fabs(level(0.5, 0.98, x) - 0.8) < 0.01);

    // the mod envelope: the same as the filter envelope with the same settings, on its own destination and in the matrix
    const std::vector<Note> key1s = {{0, 43, true}, {1, 43, false}};
    const auto envs = [&](Engine& e, int from) { const int f[] = { pFAttack, pFDecay, pFSustain, pFRelease, pFAttackCurve, pFDecayCurve }, m[] = { pMAttack, pMDecay, pMSustain, pMRelease, pMAttackCurve, pMDecayCurve };
        const float v[] = { 30, 200, 40, 300, 20, 60 }; for (int i = 0; i < 6; ++i) e.params[(from ? m : f)[i]] = v[i];
        e.params[pAmpSustain] = 100; e.params[pAmpRelease] = 400; e.params[pMod1Dst] = kDstVolume; e.params[pMod1Amt] = -80; };
    const Buf viaF = play([&](Engine& e) { envs(e, 0); e.params[pMod1Src] = kSrcFilterEnv; }, 1.2, 64, false, key1s);
    const Buf viaM = play([&](Engine& e) { envs(e, 1); e.params[pMod1Src] = kSrcModEnv; }, 1.2, 64, false, key1s);
    const Buf own1 = play([&](Engine& e) { envs(e, 1); e.params[pMDst] = kDstVolume; e.params[pMAmt] = -80; }, 1.2, 64, false, key1s);
    std::snprintf(t, sizeof t, "against the filter envelope %.4f", diff(viaF, viaM));
    report("mod_env_shape", diff(viaF, viaM) < 0.01, t);
    report("mod_env_own_destination", diff(viaM, own1) < 1e-6 && diff(viaM, play([&](Engine& e) { envs(e, 1); }, 1.2, 64, false, key1s)) > 0.1);
    const int plaitsDst[] = { kDstO1Harm, kDstO1Timbre, kDstO1Morph, kDstO1Aux, kDstO2Harm, kDstO2Timbre, kDstO2Morph, kDstO2Aux };
    bool moves = true;
    for (int d : plaitsDst)
    {
        const auto on = [&](bool route) { return play([&](Engine& e) { e.params[pWave] = kWaveCount + 10; e.params[pOsc2Wave] = 1 + kWaveCount + 10; e.params[pOsc2Level] = 0; e.params[pMDst] = route ? float(d) : 0.0f; e.params[pMAmt] = 50; }, 0.4); };
        const Buf a = on(false), b = on(true); bool fin = true; for (float v : b) fin = fin && std::isfinite(v);
        moves = moves && fin && diff(a, b) > 0.01;
    }
    report("mod_env_on_the_plaits_knobs", moves);

    // presets keep the lanes, and so does the number of steps
    PresetBank b1, b2; Engine e; lane(e, 2, kDstCutoff, -40, 5, 2, gate); b1.store(3, e.params); b2.deserialize(b1.serialize().c_str());
    bool same = true; for (int i = 0; i < kParamCount; ++i) same = same && std::fabs(b2.slots[3][i] - (isPresetParam(i) ? e.params[i] : b2.slots[3][i])) < 1e-6f;
    report("preset_round_trip", same);
    b2.deserialize("1 seq_steps=32 seq_phase_20=90\n");
    PresetBank b3; b3.deserialize("1 osc2_semi=7 osc2_cents=-25\n2 osc2_tune=3.5\n");
    report("old_preset_semi_and_cents", b3.slots[0][pOsc2Tune] == 6.75f && b3.slots[0][pOsc2Semi] == 0 && b3.slots[1][pOsc2Tune] == 3.5f);
    auto tuned = [&](float semi, float cents, float tune) { return play([&](Engine& e) { e.params[pOscLevel] = -60; e.params[pOsc2Level] = 0; e.params[pOsc2Semi] = semi; e.params[pOsc2Cents] = cents; e.params[pOsc2Tune] = tune; }); };
    report("osc2_tune_same_as_before", diff(tuned(7, 0, 0), tuned(0, 0, 7)) == 0 && diff(tuned(-12, 25, 0), tuned(0, 0, -11.75f)) < 1e-3 && diff(tuned(0, 0, 0), tuned(0, 0, 0.5f)) > 0.1);
    report("preset_with_32_steps", b2.slots[0][pSeqSteps] == 32 && b2.slots[0][pSeqPhase1 + 19] == 90 && b2.slots[0][lanePoint(0, 1, 0)] == 16);
    printf(failures ? "%d FAILED\n" : "lanes: all tests passed\n", failures);
    return failures != 0;
}
