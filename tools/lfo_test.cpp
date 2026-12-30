// Offline test of the LFOs (shapes, song sync, modes, amounts), the oscillator, the two filters and the envelopes.
#include "../plugins/MONO/MonoDSP.hpp"
#include "../plugins/MONO/MonoPresets.hpp"
#include <array>
#include <chrono>
#include <string>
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
    e.params[pOscPhase] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pWave] = kWaveSine; e.params[pAmpDecay] = kAmpDecayInf; e.params[pVelSens] = 0;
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
typedef std::vector<std::array<int, 3>> Shape;                 // x (0..768), y (0..100), curve (-10..10)
static void draw(Engine& e, int l, const Shape& pts)
{
    for (int k = 0; k < kLfoPoints; ++k) e.params[lfoPoint(l, k)] = k < int(pts.size()) ? float(lfoPack(pts[size_t(k)][0], pts[size_t(k)][1], pts[size_t(k)][2])) : 0.0f;
}
static void lfo(Engine& e, int l, int osc, float amt, int rate, int mode, const Shape& pts)
{
    e.params[lfoAmount(l, osc)] = amt;
    e.params[lfoParam(l, kLfoRate)] = float(rate); e.params[lfoParam(l, kLfoMode)] = float(mode); draw(e, l, pts);
}

int main()
{
    char t[160];
    // the parameters sit where the helpers look for them
    bool names = pLfoLast == lfoPoint(kLfos - 1, kLfoPoints - 1);
    static const char* const knob[kLfos] = { "Level", "Harm", "Timbre", "Morph", "Aux", "Cutoff", "Reso", "Env" };
    for (int l = 0; l < kLfos; ++l)
    {
        const std::string n = "L" + std::to_string(l + 1);
        names = names && n + " P32" == kParamInfo[lfoPoint(l, 31)].name && n + " Bipolar" == kParamInfo[lfoParam(l, kLfoBipolar)].name
            && n + (l >= kLfoCutoff ? " F1 " : " O1 ") + knob[l] == kParamInfo[lfoAmount(l, 0)].name;
    }
    report("parameter_names", names && std::string("O1 Aux") == kParamInfo[oscParam(0, kOscAux)].name && std::string("Vel Sens") == kParamInfo[oscParam(0, kOscVelSens)].name && lfoPack(768, 100, 10) == kLfoPointMax);
    {   // what the device sends (a 32-bit normalized value) comes back as the same whole number
        bool same = true;
        for (int v = 0; v <= kLfoPointMax; v += 7) { const float n = float(double(v) / kLfoPointMax); same = same && int(std::lround(double(float(double(n) * kLfoPointMax)))) == v; }
        report("points_survive_normalizing", same);
    }

    // Max's function object: half way through a line from 0 to 1 with curve 0.5 it gives 0.196434
    LfoShape s; float p[kLfoPoints] = {};
    s.set(p); report("no_points_is_zero", s.at(0.3) == 0.0);
    p[0] = float(lfoPack(0, 0, 0)); p[1] = float(lfoPack(768, 100, 5)); s.set(p);
    std::snprintf(t, sizeof t, "%.4f", s.at(0.5)); report("curve_matches_max", std::fabs(s.at(0.5) - 0.196434) < 2e-3, t);
    p[1] = float(lfoPack(768, 100, -5)); s.set(p); report("curve_negative_mirrors", std::fabs(s.at(0.5) - (1 - 0.196434)) < 2e-3);
    bool ends = true;
    for (int c : {-10, -3, 0, 3, 10}) { p[0] = float(lfoPack(0, 100, 0)); p[1] = float(lfoPack(768, 0, c)); s.set(p); ends = ends && std::fabs(s.at(0) - 1) < 1e-9 && std::fabs(s.at(1 - 1e-9)) < 1e-4 && s.at(1) == 0 && std::isfinite(s.at(0.5)); }
    report("curve_reaches_both_ends", ends);

    // drawing, rates and phases without an amount change nothing
    auto plain = [](Engine&) {};
    const Buf base = play(plain);
    report("no_amounts_change_nothing", diff(base, play([](Engine& e) { for (int l = 0; l < kLfos; ++l) { lfo(e, l, 0, 0, l, l % 3, {{0, 30, 0}, {100, 90, 3}}); } })) == 0.0);

    // gate on osc 1's level, one beat (0.5 s) long, first half open. Sync follows the song position, whatever the block size
    const Shape gate = {{0, 100, 0}, {383, 100, 0}, {384, 0, 0}, {767, 0, 0}};
    auto gated = [&](Engine& e) { lfo(e, kLfoLevel, 0, 100, 8, kLfoSync, gate); };
    const Buf g = play(gated, 2);
    const double open = rms(g, 0.52, 0.74), shut = rms(g, 0.77, 0.99), full = rms(base, 0.52, 0.74);
    std::snprintf(t, sizeof t, "open %.3f of %.3f, shut %.6f", open, full, shut);
    report("gate_on_level", std::fabs(open / full - 1) < 0.01 && shut < 1e-3 * full, t);
    std::snprintf(t, sizeof t, "%.5f", diff(g, play(gated, 2, 37))); report("same_for_any_block_size", diff(g, play(gated, 2, 37)) < 0.02, t);
    const Buf duck = play([&](Engine& e) { lfo(e, kLfoLevel, 0, -100, 8, kLfoSync, gate); }, 2);
    report("negative_amount_ducks", rms(duck, 0.52, 0.74) < 1e-3 * full && std::fabs(rms(duck, 0.77, 0.99) / full - 1) < 0.01);
    // the song position decides: starting at beat 2.5 is the same as getting there, and a note played late joins half way
    const std::vector<Note> late = {{0.5, 43, true}};
    const Buf lo = play(gated, 2, 64, true, late), stopped = play(gated, 2, 64, false, late);
    const Buf re = play([&](Engine& e) { lfo(e, kLfoLevel, 0, 100, 8, kLfoRetrig, gate); }, 2, 64, true, late);
    const Buf on = play([&](Engine& e) { lfo(e, kLfoLevel, 0, 100, 8, kLfoEnvelope, gate); }, 2, 64, true, late);
    report("sync_ignores_the_note", rms(lo, 0.27, 0.49) < 1e-3 && rms(lo, 0.52, 0.74) > 0.9 * full);
    report("sync_runs_on_when_stopped", rms(stopped, 0.0, 2.0) > 0.3 * full && rms(stopped, 0.0, 2.0) < 0.9 * full);
    report("retrig_starts_with_the_note", rms(re, 0.27, 0.49) > 0.9 * full && rms(re, 0.52, 0.74) < 1e-3 && rms(re, 0.77, 0.99) > 0.9 * full);
    report("envelope_plays_once", rms(on, 0.27, 0.49) > 0.9 * full && rms(on, 0.52, 1.9) < 1e-3);
    // 6 Hz has no place in the song: it runs free
    const Buf free6 = play([&](Engine& e) { lfo(e, kLfoLevel, 0, 100, 21, kLfoSync, gate); }, 2);         // 2 Hz
    report("free_rate_in_hz", rms(free6, 0.02, 0.24) > 0.99 * full && rms(free6, 0.27, 0.49) < 1e-3 * full && rms(free6, 0.52, 0.74) > 0.99 * full);

    // delay and rise fade the LFO's effect in, smooth rounds its edges, bipolar moves the pitch both ways
    const Buf slow = play([&](Engine& e) { lfo(e, kLfoLevel, 0, 100, 8, kLfoRetrig, {{0, 0, 0}}); e.params[lfoParam(0, kLfoDelay)] = 500; e.params[lfoParam(0, kLfoRise)] = 1000; }, 2);
    std::snprintf(t, sizeof t, "%.3f %.3f %.3f", rms(slow, 0.3, 0.48) / full, rms(slow, 0.98, 1.02) / full, rms(slow, 1.6, 1.9) / full);
    report("delay_and_rise", std::fabs(rms(slow, 0.3, 0.48) / full - 1) < 0.01 && std::fabs(rms(slow, 0.98, 1.02) / full - 0.5) < 0.03 && rms(slow, 1.6, 1.9) < 1e-3 * full, t);
    const Buf soft = play([&](Engine& e) { gated(e); e.params[lfoParam(0, kLfoSmooth)] = 100; }, 2);
    report("smooth", rms(soft, 0.77, 0.8) > 0.5 * full && rms(soft, 0.95, 0.99) < 0.2 * full);
    // the cutoff in semitones: a shape that stays at the top is the knob an octave up, and bipolar at the bottom an octave down
    auto tone = [](Engine& e) { e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltFat24; e.params[pFilterEnvAmt] = 0; e.params[pCutoffHz] = 500; e.params[pResonance] = 30; };
    const Buf upKnob = play([&](Engine& e) { tone(e); e.params[pCutoffHz] = 1000; }), upLfo = play([&](Engine& e) { tone(e); lfo(e, kLfoCutoff, 0, 12, 8, kLfoSync, {{0, 100, 0}}); });
    const Buf dnKnob = play([&](Engine& e) { tone(e); e.params[pCutoffHz] = 250; }), dnLfo = play([&](Engine& e) { tone(e); lfo(e, kLfoCutoff, 0, 12, 8, kLfoSync, {{0, 0, 0}}); e.params[lfoParam(kLfoCutoff, kLfoBipolar)] = 1; });
    std::snprintf(t, sizeof t, "up %.4f, down %.4f, between them %.3f", diff(upKnob, upLfo), diff(dnKnob, dnLfo), diff(upKnob, dnKnob));
    report("cutoff_in_semitones", diff(upKnob, upLfo) < 0.02 && diff(dnKnob, dnLfo) < 0.02 && diff(upKnob, dnKnob) > 0.2, t);

    // hard edges are rounded: no step bigger than the wave's own by much
    double step = 0, own = 0;
    for (size_t i = 1; i < g.size(); ++i) step = std::max(step, double(std::fabs(g[i] - g[i - 1])));
    for (size_t i = 1; i < base.size(); ++i) own = std::max(own, double(std::fabs(base[i] - base[i - 1])));
    std::snprintf(t, sizeof t, "%.4f, wave itself %.4f", step, own); report("edges_do_not_click", step < own + 0.04, t);

    // every wire does something, both ways, and stays finite; and at the top it is the knob turned by the amount
    int unwired = 0, broken = 0, wires = 0;
    static const int fieldOf[] = { kOscLevel, kOscHarm, kOscTimbre, kOscMorph, kOscAux };
    for (int l = 0; l < kLfos; ++l)
        for (int o = 0; o < lfoAmounts(l); ++o)
        {
            const bool plaits = l >= kLfoHarm && l <= kLfoAux;
            auto sound = [&](Engine& e) {
                for (int q = 0; q < 1; ++q) { e.params[oscParam(q, kOscWave)] = plaits ? float(kWaveCount + 10) : float(kWavePolySaw); e.params[oscParam(q, kOscLevel)] = -9; e.params[oscParam(q, kOscHarm)] = 30; e.params[oscParam(q, kOscTimbre)] = 30; e.params[oscParam(q, kOscMorph)] = 30; e.params[oscParam(q, kOscAux)] = 30; e.params[oscParam(q, kOscTune)] = float(q * 5); e.params[oscParam(q, kOscPhase)] = 1; }
                e.params[pFilterMode] = kFiltFat24; e.params[pCutoffHz] = 300; e.params[pResonance] = 30; e.params[pFilterEnvAmt] = 30; };
            const Buf a = play(sound, 0.6);
            for (float dir : { 1.0f, -1.0f })
            {
                ++wires; const Buf b = play([&](Engine& e) { sound(e); lfo(e, l, o, dir * kParamInfo[lfoAmount(l, o)].max * 0.5f, 8, kLfoSync, {{0, 0, 0}, {384, 100, 0}, {768, 0, 0}}); }, 0.6);
                for (float x : b) if (!std::isfinite(x) || std::fabs(x) > 20) { ++broken; break; }
                if (diff(a, b) < 1e-2) { ++unwired; printf("  no effect: %s %+.0f\n", kParamInfo[lfoAmount(l, o)].name, dir); }
            }
            if (l == kLfoLevel || l == kLfoCutoff ) continue;       // see above
            const int param = l == kLfoRes ? int(pResonance) : l == kLfoFEnv ? int(pFilterEnvAmt) : oscParam(o, fieldOf[l]);
            const Buf byKnob = play([&](Engine& e) { sound(e); e.params[param] = 60; }, 0.6), byLfo = play([&](Engine& e) { sound(e); lfo(e, l, o, 30, 8, kLfoSync, {{0, 100, 0}}); }, 0.6);
            std::snprintf(t, sizeof t, "LFO %d, %d: %.4f, against no LFO %.3f", l + 1, o + 1, diff(byKnob, byLfo), diff(a, byLfo)); report("lfo_same_as_the_knob", diff(byKnob, byLfo) < 0.05 && diff(a, byLfo) > 2 * diff(byKnob, byLfo) + 0.01, t);
        }
    std::snprintf(t, sizeof t, "%d tried, %d without effect, %d broken", wires, unwired, broken); report("every_wire", wires == 16 && unwired == 0 && broken == 0, t);

    // LFO 4 without a Plaits wave: the phase, 100 % = 360 degrees
    for (int o = 0; o < 1; ++o)
    {
        auto two = [&, o](Engine& e) { for (int q = 0; q < 1; ++q) { e.params[oscParam(q, kOscLevel)] = -9; e.params[oscParam(q, kOscPhase)] = 1; e.params[oscParam(q, kOscWave)] = q == o ? float(kWavePolySaw) : float(kWaveCount + 10); } };
        const Buf a = play([&](Engine& e) { two(e); lfo(e, kLfoMorph, o, 25, 8, kLfoSync, {{0, 100, 0}}); }, 0.6), b = play([&](Engine& e) { two(e); e.params[oscParam(o, kOscPhase)] = 91; }, 0.6), c = play(two, 0.6);
        std::snprintf(t, sizeof t, "osc %d: %.1e, against no LFO %.3f", o + 1, diff(a, b), diff(a, c)); report("lfo_4_morph_or_phase", diff(a, b) < 0.05 && diff(a, c) > 0.2, t);
    }
    // Osc Phase at 0 is free running; an LFO that takes it off 0 starts the oscillator over at that moment
    {
        // the LFO opens at beat 1 (0.5 s): what follows is the wave as at the start of a note, whatever came before
        const Shape kick = {{0, 100, 0}, {383, 100, 0}, {384, 0, 0}, {767, 0, 0}};       // half a beat on, half free, every beat
        for (int w : { int(kWavePolySaw), int(kWaveSine), int(kWaveAcidSaw) })
            for (int uni = 0; uni < 2; ++uni)
            {
                auto sound = [&](Engine& e) { e.params[pWave] = float(w); e.params[pOscPhase] = 0; e.params[pSubLevel] = -6; e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterMode] = kFiltBypass;
                    if (uni) { e.params[pUniMode] = kUniDetune; e.params[pUniVoices] = 3; e.params[pUniBlend] = 50; } };
                // two notes of another pitch and start: with the restart, both sound the same in the same beat
                auto run = [&](bool on, double at) { return play([&](Engine& e) { sound(e); if (on) lfo(e, kLfoMorph, 0, 0.5f, 8, kLfoSync, kick); }, 2, 64, true, {{0, 50, true}, {at, 50, false}, {at + 0.05, 43, true}}); };
                auto apart = [&](const Buf& x, const Buf& y) { double d = 0; for (size_t i = size_t(1.01 * 48000); i < size_t(1.24 * 48000); ++i) d = std::max(d, std::fabs(double(x[i]) - y[i])); return d; };
                const double locked = apart(run(true, 0.301), run(true, 0.4037)), free = apart(run(false, 0.301), run(false, 0.4037));
                std::snprintf(t, sizeof t, "wave %d%s: apart %.5f with the restart, %.3f without", w, uni ? ", unison" : "", locked, free);
                report("lfo_restarts_the_osc", locked < 2e-3 && free > 0.1, t);
                const Buf x = run(true, 0.301), y = run(false, 0.301); double jx = 0, jy = 0;
                if (w == kWaveSine) { for (size_t i = 24000; i < x.size(); ++i) { jx = std::max(jx, std::fabs(double(x[i]) - x[i - 1])); jy = std::max(jy, std::fabs(double(y[i]) - y[i - 1])); }
                    std::snprintf(t, sizeof t, "largest step %.4f, without it %.4f", jx, jy); report("restart_does_not_click", jx < 4 * jy, t); }
            }
        // the phase it starts at: a knob at 91 with the LFO taking it to 0 (free) between the kicks starts at 90 degrees
        const Shape gap = {{0, 0, 0}, {383, 0, 0}, {384, 100, 0}, {767, 100, 0}};
        auto at = [&](float knob) { return play([&](Engine& e) { e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pOscPhase] = knob; lfo(e, kLfoMorph, 0, -100, 8, kLfoSync, gap); }, 2); };
        for (float knob : { 1.0f, 91.0f, 181.0f })
        {
            // the same as a note that starts there at that moment
            const Buf x = at(knob), y = play([&](Engine& e) { e.params[pOscPhase] = knob; }, 0.5); double d = 0, other = 0;
            const Buf z = play([&](Engine& e) { e.params[pOscPhase] = knob + 4; }, 0.5);
            for (size_t i = 960; i < 11000; ++i) { d = std::max(d, std::fabs(double(x[48000 + i]) - y[i])); other = std::max(other, std::fabs(double(z[i]) - y[i])); }
            std::snprintf(t, sizeof t, "knob %.0f: %.5f from a note starting there, 4 degrees are %.3f", knob, d, other); report("restarts_at_the_knobs_phase", d < 0.1 * other, t);
        }
    }
    // from locked to free by hand: the wave goes on where it is
    {
        Engine e; e.setSampleRate(48000); e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pOscPhase] = 91;
        Buf x(24000); e.noteOn(43, 100); for (int i = 0; i < 24000; i += 64) { if (i == 12800) e.params[pOscPhase] = 0; e.render(&x[size_t(i)], uint32_t(std::min(64, 24000 - i))); }
        double before = 0, after = 0; for (size_t i = 6000; i < 12000; ++i) before = std::max(before, std::fabs(double(x[i]) - x[i - 1])); for (size_t i = 12000; i < 20000; ++i) after = std::max(after, std::fabs(double(x[i]) - x[i - 1]));
        std::snprintf(t, sizeof t, "largest step %.4f before, %.4f after", before, after); report("going_free_does_not_jump", after < 1.05 * before, t);
    }
    // ---- two filters
    auto filters = [&](float route, int m1, int m2, float hz1, float hz2, float q = 0) { return play([=](Engine& e) { e.params[pWave] = kWaveFatSaw; e.params[pFilterEnvAmt] = 0; e.params[pFilterMode] = float(m1); e.params[pCutoffHz] = hz1; e.params[pResonance] = q;
        e.params[pF2Mode] = float(m2); e.params[pF2Cutoff] = hz2; e.params[pF2Resonance] = q; e.params[pFilterRoute] = route; }); };
    const Buf f1 = filters(0, kFiltFat24, kFiltBypass, 600, 1000), f2 = filters(0, kFiltBypass, kFiltFat24, 1000, 600), dry = filters(0, kFiltBypass, kFiltBypass, 600, 600);
    report("filter_2_same_as_filter_1", diff(f1, f2) < 1e-6 && diff(f1, dry) > 0.1);
    const Buf par = filters(1, kFiltFat24, kFiltJuno12, 600, 1500), j = filters(0, kFiltBypass, kFiltJuno12, 600, 1500);
    double dp = 0; for (size_t i = 0; i < par.size(); ++i) dp = std::max(dp, std::fabs(par[i] - 0.70710678 * (double(f1[i]) + j[i])));
    std::snprintf(t, sizeof t, "%.1e", dp); report("parallel_is_the_sum", dp < 1e-5, t);
    const Buf ser = filters(0, kFiltFat24, kFiltJuno12, 600, 1500);
    report("parallel_leaves_out_a_filter_that_is_off", diff(filters(1, kFiltFat24, kFiltBypass, 600, 1000), f1) < 1e-6 && diff(filters(1, kFiltBypass, kFiltFat24, 1000, 600), f1) < 1e-6);
    report("serial_is_not", diff(ser, par) > 0.05 && rms(ser, 0.3, 0.9) <= rms(f1, 0.3, 0.9) * 1.02);
    {   // every pair of filters, both ways, with resonance and drive, stays finite
        int wild = 0;
        for (int m = 0; m < kFilterTotal; ++m)
            for (float route : { 0.0f, 1.0f })
            {
                const Buf x = play([=](Engine& e) { e.params[pWave] = kWavePolySaw; e.params[pFilterMode] = float(m); e.params[pF2Mode] = float((m * 7 + 3) % kFilterTotal); e.params[pResonance] = e.params[pF2Resonance] = 100; e.params[pFilterDrive] = e.params[pF2Drive] = 24; e.params[pF2Env] = 60; e.params[pFilterRoute] = route; }, 0.3);
                for (float v : x) if (!std::isfinite(v) || std::fabs(v) > 20) { ++wild; break; }
            }
        report("filter_pairs_finite", wild == 0);
    }
    {   // switching between serial and parallel during a note doesn't click
        Engine e; e.setSampleRate(sr); e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltFat24; e.params[pCutoffHz] = 300; e.params[pF2Mode] = kFiltJuno12; e.params[pF2Cutoff] = 3000; e.params[pAmpDecay] = kAmpDecayInf; e.params[pFilterEnvAmt] = 0;
        e.noteOn(43, 100); Buf x(4800); float last = 0; double jump = 0;
        for (int k = 0; k < 8; ++k) { e.params[pFilterRoute] = float(k & 1); e.render(x.data(), 4800); for (float v : x) { if (k) jump = std::max(jump, double(std::fabs(v - last))); last = v; } }
        std::snprintf(t, sizeof t, "largest step %.4f", jump); report("route_switch_no_click", jump < 0.03, t);
    }

    // every destination does something and stays finite, at both ends of the amount
    int dead = 0, bad = 0;
    for (int d = 1; d < kDstSpread; ++d)                  // Spread needs a chord: voice_test.cpp; the ones after it: mod_test.cpp
        for (float amt : {100.0f, -100.0f})
        {
            const bool plaits = d >= kDstO1Harm && d <= kDstO1Aux;
            auto sound = [&](Engine& e) {
                e.params[pWave] = plaits ? float(kWaveCount) : float(kWavePolySaw);
                e.params[pOscLevel] = e.params[pSubLevel] = -9;
                e.params[pFilterMode] = kFiltFat24; e.params[pCutoff] = 50; e.params[pFilterDrive] = 6; e.params[pDrive] = 12; e.params[pBellGain] = -12;
                e.params[pUniMode] = kUniDetune; e.params[pUniBlend] = 50; e.params[pGlide] = 100; e.params[pFilterKeyTrack] = 50; e.params[pFilterVel] = 50;
                e.params[pAmpAttack] = e.params[pFAttack] = e.params[pPAttack] = 50; e.params[pPDecay] = 100; e.params[pPitchDepth] = 12; e.params[pAmpDecay] = 500;
                if (d >= kDstAmpSustain) { e.params[pFDecay] = 60; e.params[pPDecay] = 60; e.params[pAmpDecay] = 60; e.params[pAmpAttack] = e.params[pFAttack] = e.params[pPAttack] = 5;
                    e.params[pAmpSustain] = e.params[pFSustain] = e.params[pPSustain] = 50; e.params[pAmpRelease] = 200; e.params[pFRelease] = 100; e.params[pPRelease] = 100; }
                e.params[pO1Aux] = 50;
                if (d == kDstOsc1Phase) e.params[pOscPhase] = 181;
                if (d >= kDstUniPhase && d <= kDstUniBlend) e.params[pUniMode] = d == kDstUniPhase ? kUniLock : kUniDetune;
            };
            const std::vector<Note> two = d >= kDstAmpSustain ? std::vector<Note>{{0, 43, true}, {0.7, 43, false}, {1, 48, true}, {1.6, 48, false}}
                                                                 : std::vector<Note>{{0, 43, true}, {0.5, 55, true}, {1, 48, true}};
            const Buf a = play(sound, 1, 64, true, two);
            const Buf b = play([&](Engine& e) { sound(e); e.params[pMAttack] = 300; e.params[pMDst] = float(d); e.params[pMAmt] = amt; }, 1, 64, true, two);
            for (float x : b) if (!std::isfinite(x) || std::fabs(x) > 20) { ++bad; break; }
            if (diff(a, b) < 1e-3) { ++dead; printf("  no effect: %s %+.0f\n", kModDstNames[d], amt); }
        }
    std::snprintf(t, sizeof t, "%d destinations, %d without effect, %d broken", kDstSpread - 1, dead, bad);
    report("every_destination", dead == 0 && bad == 0, t);

    // ---- ADSR
    auto level = [&](double from, double to, const Buf& x) { return rms(x, from, to) / full; };
    auto adsr = [&](float sus, float rel, bool oneShot, std::vector<Note> n, float decay = 100) { return play([&](Engine& e) {
        e.params[pAmpAttack] = 0; e.params[pAmpDecay] = decay; e.params[pAmpDecayCurve] = e.params[pAmpReleaseCurve] = 0; e.params[pAmpSustain] = sus; e.params[pAmpRelease] = rel; e.params[pIgnoreNoteOff] = oneShot; }, 2, 64, true, n); };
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

    // the release's own curve: half way down it is where the formula says, whatever the decay's is, and the matrix moves it
    {
        bool ok = true, moved = true;
        for (float c : { -100.0f, -50.0f, 0.0f, 50.0f, 100.0f }) for (float d : { -80.0f, 80.0f })
        {
            Envelope e; e.trigger(); for (int i = 0; i < 4800; ++i) e.process(48000, 0, 10, 0.8f, 100, 0, d * 0.01f, c * 0.01f, false);
            e.release(); for (int i = 0; i < 2400; ++i) e.process(48000, 0, 10, 0.8f, 100, 0, d * 0.01f, c * 0.01f, false);
            ok = ok && std::fabs(e.value - 0.8f * (1 - curveShape(0.5f, c * 0.01f))) < 2e-3;
        }
        const int dst[] = { kDstAmpRCurve, kDstFilterRCurve, kDstPitchRCurve }, par[] = { pAmpReleaseCurve, pFReleaseCurve, pPReleaseCurve };
        const std::vector<Note> two = {{0, 43, true}, {0.3, 43, false}};
        for (int k = 0; k < 3; ++k)
        {
            const auto run = [&](float knob, float amt) { return play([&](Engine& e) { for (int p : { pAmpSustain, pFSustain, pPSustain }) e.params[p] = 100; for (int p : { pAmpRelease, pFRelease, pPRelease }) e.params[p] = 400;
                e.params[pPitchDepth] = 12; e.params[pFilterEnvAmt] = 48; e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltFat24; e.params[pCutoffHz] = 200; e.params[par[k]] = knob; e.params[pMod1Src] = kSrcVelocity; e.params[pMod1Dst] = float(dst[k]); e.params[pMod1Amt] = amt; }, 0.8, 64, false, two); };
            const Buf low = run(-60, 0), high = run(60, 0), up = run(-60, 100);     // the velocity of play() is below 1: somewhere in between
            moved = moved && diff(low, high) > 0.01 && diff(low, up) > 0.01;
        }
        report("release_curve", ok); report("release_curve_heard_and_moved", moved);
    }

    // Env Time: every decay and release times the same, as if the knobs were turned; attacks and an endless decay stay
    {
        const std::vector<Note> two = {{0, 43, true}, {0.8, 43, false}};
        const auto run = [&](float times, float amt, bool inf = false, float rel = 60) { return play([&](Engine& e) {
            e.params[pAmpAttack] = 20; e.params[pAmpDecay] = inf ? kAmpDecayInf : 100 * times; e.params[pFDecay] = 80 * times; e.params[pPDecay] = 50 * times; e.params[pMDecay] = 70 * times;
            e.params[pAmpRelease] = rel * times; e.params[pFRelease] = 90 * times; e.params[pPRelease] = 40 * times; e.params[pMRelease] = 30 * times;
            for (int p : { pAmpSustain, pFSustain, pPSustain, pMSustain }) e.params[p] = 50;
            e.params[pPitchDepth] = 12; e.params[pFilterEnvAmt] = 48; e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltFat24; e.params[pCutoffHz] = 200; e.params[pMDst] = kDstDrive; e.params[pMAmt] = 50; e.params[pOscPhase] = 1;
            e.params[pMod1Src] = kSrcWheel; e.params[pMod1Dst] = kDstEnvTime; e.params[pMod1Amt] = amt; e.controlChange(0, 1, 127); float settle[4800]; e.render(settle, 4800); }, 1.4, 64, false, two); };
        // loudness in steps of 10 ms: the notes start at slightly different places, so samples can't be compared
        const auto far = [&](const Buf& a, const Buf& b) { double d = 0, top = 0; for (double s = 0; s < 1.35; s += 0.01) { d = std::max(d, std::fabs(rms(a, s, s + 0.04) - rms(b, s, s + 0.04))); top = std::max(top, rms(a, s, s + 0.04)); } return d / top; };
        const Buf plain = run(1, 0), four = run(4, 0), up = run(1, 50), down = run(4, -50);
        std::snprintf(t, sizeof t, "x4 %.4f, :4 %.4f, unlike the plain one %.3f", far(four, up), far(plain, down), far(plain, up));
        report("env_time", far(four, up) < 0.02 && far(plain, down) < 0.02 && far(plain, up) > 0.2, t);
        const double held0 = rms(run(1, 0, true), 0.3, 0.39), held1 = rms(run(1, -100, true), 0.3, 0.39);
        std::snprintf(t, sizeof t, "%.3f, %.3f", held0, held1);
        report("env_time_endless_stays", std::fabs(held1 / held0 - 1) < 0.05, t);
        const Buf zero = run(1, 100, true, 0), cut = run(1, 0, true, 0);      // no release: 3 ms become 48
        std::snprintf(t, sizeof t, "%.4f, %.4f of %.3f", rms(zero, 0.41, 0.42), rms(cut, 0.41, 0.42), held0);
        report("env_time_no_release", rms(zero, 0.41, 0.42) > 0.1 * held0 && rms(cut, 0.41, 0.42) < 0.01 * held0, t);
        bool fin = true; for (float a : { -100.0f, 100.0f }) for (float v : run(1, a)) fin = fin && std::isfinite(v);
        report("env_time_finite", fin);
    }

    // LFO Time: twice as long is the next rate in the list, in every mode and wherever in the song the note starts
    {
        const auto run = [&](int mode, int rate, float amt, double at, int src = kSrcWheel) { return play([&](Engine& e) { lfo(e, kLfoLevel, 0, 100, rate, mode, {{0, 0, 0}, {300, 100, 3}, {768, 0, -2}});
            e.params[pMod1Src] = float(src); e.params[pMod1Dst] = kDstLfoTime; e.params[pMod1Amt] = amt; e.controlChange(0, 1, 127); float settle[4800]; e.render(settle, 4800); e.render(settle, 4800); }, 3, 64, true, {{at, 43, true}}); };
        double worst = 0, other = 1e9;
        for (int mode = 0; mode < kLfoModeCount; ++mode) for (double at : { 0.0, 1.3 })
        {
            worst = std::max({ worst, diff(run(mode, 8, 25, at), run(mode, 5, 0, at)), diff(run(mode, 8, -25, at), run(mode, 11, 0, at)), diff(run(mode, 5, -50, at), run(mode, 11, 0, at)) });
            other = std::min(other, diff(run(mode, 8, 25, at), run(mode, 8, 0, at)));
        }
        std::snprintf(t, sizeof t, "%.4f, from the plain rate %.3f", worst, other); report("lfo_time", worst < 0.01 && other > 0.05, t);
        // moved during a note it doesn't jump, and back at 0 it finds its place in the song. Loudness in steps of 1 ms, against the LFO's own at the fastest
        const auto moved = [&](bool move) { Engine e; e.setSampleRate(sr); e.params[pOscPhase] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pWave] = kWaveSine; e.params[pAmpDecay] = kAmpDecayInf; e.params[pVelSens] = 0;
            lfo(e, kLfoCutoff, 0, 48, 5, kLfoSync, {{0, 0, 0}, {384, 100, 0}, {768, 0, 0}}); e.params[pMod1Src] = kSrcWheel; e.params[pMod1Dst] = kDstLfoTime; e.params[pMod1Amt] = -30; e.params[pFilterMode] = kFiltFat24; e.params[pFilterEnvAmt] = 0; e.params[pCutoffHz] = 200;
            std::vector<double> at; Buf x(48); e.noteOn(43, 100); float m[2 * kMeterPairs]; int c = 0; for (int i = 0; i < kMeterCount; ++i) if (kMeters[i].dst == kDstCutoff) c = i;
            for (int k = 0; k < 6000; ++k) { e.setTransport(true, k * 0.002, 120.0); if (move && k % 700 == 300 && k < 3000) e.controlChange(0, 1, k / 700 % 2 ? 0 : 127); if (k == 3000) e.controlChange(0, 1, 0); e.render(x.data(), 48); e.meters(m); at.push_back(m[c]); }
            return at; };
        const auto still = moved(false), wild = moved(true); double step = 0, step0 = 0, end = 0;
        for (size_t k = 100; k < 6000; ++k) { step = std::max(step, std::fabs(wild[k] - wild[k - 1])); step0 = std::max(step0, std::fabs(still[k] - still[k - 1])); if (k >= 4500) end = std::max(end, std::fabs(wild[k] - still[k])); }
        std::snprintf(t, sizeof t, "steps %.4f, at the set rate %.4f; at the end %.5f away", step, step0, end); report("lfo_time_never_jumps", step < step0 * 8 && end < 1e-3, t);
        bool fin = true; for (int src : { kSrcRandom, kSrcModEnv, kSrcAmpEnv }) for (float a : { -100.0f, 100.0f }) for (float v : run(0, 16, a, 0.7, src)) fin = fin && std::isfinite(v) && std::fabs(v) < 4;
        report("lfo_time_finite", fin);
    }

    // the mod envelope: the same as the filter envelope with the same settings, on its own destination and in the matrix
    const std::vector<Note> key1s = {{0, 43, true}, {1, 43, false}};
    const auto envs = [&](Engine& e, int from) { const int f[] = { pFAttack, pFDecay, pFSustain, pFRelease, pFAttackCurve, pFDecayCurve, pFReleaseCurve }, m[] = { pMAttack, pMDecay, pMSustain, pMRelease, pMAttackCurve, pMDecayCurve, pMReleaseCurve };
        const float v[] = { 30, 200, 40, 300, 20, 60, -40 }; for (int i = 0; i < 7; ++i) e.params[(from ? m : f)[i]] = v[i];
        e.params[pAmpSustain] = 100; e.params[pAmpRelease] = 400; e.params[pMod1Dst] = kDstVolume; e.params[pMod1Amt] = -80; };
    const Buf viaF = play([&](Engine& e) { envs(e, 0); e.params[pMod1Src] = kSrcFilterEnv; }, 1.2, 64, false, key1s);
    const Buf viaM = play([&](Engine& e) { envs(e, 1); e.params[pMod1Src] = kSrcModEnv; }, 1.2, 64, false, key1s);
    const Buf own1 = play([&](Engine& e) { envs(e, 1); e.params[pMDst] = kDstVolume; e.params[pMAmt] = -80; }, 1.2, 64, false, key1s);
    std::snprintf(t, sizeof t, "against the filter envelope %.4f", diff(viaF, viaM));
    report("mod_env_shape", diff(viaF, viaM) < 0.01, t);
    report("mod_env_own_destination", diff(viaM, own1) < 1e-6 && diff(viaM, play([&](Engine& e) { envs(e, 1); }, 1.2, 64, false, key1s)) > 0.1);
    const int plaitsDst[] = { kDstO1Harm, kDstO1Timbre, kDstO1Morph, kDstO1Aux };
    bool moves = true;
    for (int d : plaitsDst)
    {
        const auto on = [&](bool route) { return play([&](Engine& e) { e.params[pWave] = kWaveCount + 10; e.params[pMDst] = route ? float(d) : 0.0f; e.params[pMAmt] = 50; }, 0.4); };
        const Buf a = on(false), b = on(true); bool fin = true; for (float v : b) fin = fin && std::isfinite(v);
        moves = moves && fin && diff(a, b) > 0.01;
    }
    report("mod_env_on_the_plaits_knobs", moves);

    // presets keep the LFOs
    PresetBank b1, b2; Engine e; lfo(e, kLfoRes, 0, -40, 5, 2, gate); b1.store(3, e.params); b2.deserialize(b1.serialize().c_str());
    bool same = true; for (int i = 0; i < kParamCount; ++i) same = same && std::fabs(b2.slots[3][i] - (isPresetParam(i) ? e.params[i] : b2.slots[3][i])) < 1e-6f;
    report("preset_round_trip", same);
    {   // cost, for information
        const auto cost = [&](std::function<void(Engine&)> f) { const auto t0 = std::chrono::steady_clock::now(); play(f, 3); return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / 3; };
        const auto three = [](Engine& e) { e.params[pFilterMode] = kFiltFat24; e.params[pF2Mode] = kFiltJuno12; e.params[pWave] = kWavePolySaw; };
        printf("one second of audio: one osc and filter %.1f ms, two filters %.1f ms, with 8 LFOs %.1f ms\n", cost([](Engine& e) { e.params[pFilterMode] = kFiltFat24; e.params[pWave] = kWavePolySaw; }), cost(three),
               cost([&](Engine& e) { three(e); for (int l = 0; l < kLfos; ++l) { for (int o = 0; o < lfoAmounts(l); ++o) e.params[lfoAmount(l, o)] = 5; e.params[lfoParam(l, kLfoMode)] = 1; } }));
    }
    printf(failures ? "%d FAILED\n" : "all ok\n", failures);
    return failures != 0;
}
