// Offline test of the play modes: Legato, Retrig and Poly (voices, releases, stealing, MPE, Plaits), and the glide mode.
#include "../plugins/MONO/MonoDSP.hpp"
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
typedef std::vector<float> Buf;
typedef std::function<void(Engine&)> Fn;
struct Ev { double t; Fn f; };
static Ev on(double t, int note, int ch = 0) { return { t, [=](Engine& e) { e.noteOn(note, 100, ch); } }; }
static Ev off(double t, int note, int ch = 0) { return { t, [=](Engine& e) { e.noteOff(note, ch); } }; }
static Ev par(double t, int p, float v) { return { t, [=](Engine& e) { e.params[p] = v; } }; }

static Buf play(int mode, const Fn& set, std::vector<Ev> evs, double seconds = 1, Buf* right = nullptr)
{
    Engine e; e.setSampleRate(sr);
    e.params[pPhaseReset] = 1; e.params[pFilterMode] = kFiltBypass; e.params[pWave] = kWaveSine; e.params[pAmpDecay] = kAmpDecayInf;
    e.params[pVelSens] = 0; e.params[pPlayMode] = float(mode);
    set(e);
    Buf x(size_t(seconds * sr)); size_t next = 0;
    if (right) right->resize(x.size());
    for (int p = 0; p < int(x.size()); p += 48)
    {
        e.setTransport(false, 0, 120.0);
        for (; next < evs.size() && evs[next].t * sr < p + 1; ++next) evs[next].f(e);
        e.render(&x[size_t(p)], 48, right ? &(*right)[size_t(p)] : nullptr);
    }
    return x;
}
// level of one frequency (Goertzel over a Hann window)
static double tone(const Buf& x, double hz, double t0, double t1)
{
    const int a = int(t0 * sr), n = int((t1 - t0) * sr); double re = 0, im = 0, w = 0;
    for (int i = 0; i < n; ++i)
    {
        const double h = 0.5 - 0.5 * std::cos(2 * M_PI * i / n), p = 2 * M_PI * hz * i / sr;
        re += h * x[size_t(a + i)] * std::cos(p); im += h * x[size_t(a + i)] * std::sin(p); w += h;
    }
    return 2 * std::sqrt(re * re + im * im) / w;
}
static double midi(double n) { return 440.0 * std::pow(2.0, (n - 69) / 12); }
static double maxStep(const Buf& x) { double d = 0; for (size_t i = 1; i < x.size(); ++i) d = std::max(d, double(std::fabs(x[i] - x[i - 1]))); return d; }
static double diff(const Buf& a, const Buf& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, double(std::fabs(a[i] - b[i]))); return d; }
static bool finite(const Buf& x) { for (float v : x) if (!std::isfinite(v) || std::fabs(v) > 20) return false; return true; }

int main()
{
    char t[200];
    const Fn none = [](Engine&) {};
    const double one = tone(play(kPlayPoly, none, { on(0, 48) }), midi(48), 0.3, 0.9);
    {   // a chord is the sum of its notes
        const Buf c = play(kPlayPoly, none, { on(0, 48), on(0, 55), on(0, 64) });
        Buf s(c.size());
        for (int n : { 48, 55, 64 }) { const Buf x = play(kPlayPoly, none, { on(0, n) }); for (size_t i = 0; i < s.size(); ++i) s[i] += x[i]; }
        snprintf(t, sizeof t, "largest difference %.5f", diff(c, s)); report("chord_is_sum", diff(c, s) < 0.002, t);
    }
    {   // a single note is the same in the three modes
        const Fn r = [](Engine& e) { e.params[pWave] = 2; e.params[pFilterMode] = 1; };
        const Buf a = play(kPlayLegato, r, { on(0, 40) }), b = play(kPlayRetrig, r, { on(0, 40) }), c = play(kPlayPoly, r, { on(0, 40) });
        report("one_note_same_in_all", diff(a, b) == 0 && diff(a, c) == 0);
    }
    for (int limit : { 2, 5, 8 })
    {   // the limit takes the oldest away
        std::vector<Ev> ev; const int notes[] = { 48, 53, 57, 60, 64, 67, 71, 74, 77, 81 };
        for (int i = 0; i < 10; ++i) ev.push_back(on(i * 0.02, notes[i]));
        const Buf x = play(kPlayPoly, [=](Engine& e) { e.params[pPolyVoices] = float(limit); }, ev, 1.2);
        int heard = 0; bool newest = true;
        for (int i = 0; i < 10; ++i) { const bool h = tone(x, midi(notes[i]), 0.4, 1.1) > one * 0.5; heard += h; if (h != (i >= 10 - limit)) newest = false; }
        snprintf(t, sizeof t, "limit %d: %d notes heard", limit, heard); report("voice_limit", heard == limit && newest, t);
    }
    {   // each key ends its own note
        const Fn rel = [](Engine& e) { e.params[pAmpRelease] = 100; e.params[pAmpSustain] = 100; };
        const Buf x = play(kPlayPoly, rel, { on(0, 48), on(0, 60), off(0.3, 60) }, 1.2), y = play(kPlayPoly, none, { on(0, 48), on(0, 60), off(0.3, 48) }, 1.2);
        report("note_off_per_key", tone(x, midi(60), 0.7, 1.1) < 0.002 && tone(x, midi(48), 0.7, 1.1) > one * 0.9
               && tone(y, midi(48), 0.7, 1.1) < 0.002 && tone(y, midi(60), 0.7, 1.1) > one * 0.9);
        const Buf z = play(kPlayPoly, [](Engine& e) { e.params[pIgnoreNoteOff] = 1; }, { on(0, 48), off(0.1, 48) });
        report("ignore_note_off", tone(z, midi(48), 0.4, 0.9) > one * 0.9);
        const Buf q = play(kPlayPoly, none, { on(0, 48), on(0.2, 48), on(0.4, 48), off(0.6, 48) }, 1.2);
        report("same_key_again", std::fabs(tone(q, midi(48), 0.42, 0.59) / one - 1) < 0.1 && tone(q, midi(48), 0.7, 1.1) < 1e-4);
    }
    {   // a released note goes first when a voice is needed
        const Buf x = play(kPlayPoly, [](Engine& e) { e.params[pPolyVoices] = 2; e.params[pAmpRelease] = 5000; e.params[pAmpSustain] = 100; },
                           { on(0, 48), on(0.1, 60), off(0.2, 60), on(0.3, 67) }, 1.2);
        report("steal_released_first", tone(x, midi(48), 0.5, 1.1) > one * 0.9 && tone(x, midi(60), 0.5, 1.1) < 0.003);
    }
    {   // MPE: each note its own bend, pressure and slide
        const Buf x = play(kPlayPoly, none, { on(0, 48, 1), on(0, 60, 2), { 0.1, [](Engine& e) { e.pitchBend(2, 8192 + int(8192 * 3 / 48.0)); } } }, 1.2);
        report("mpe_bend", tone(x, midi(48), 0.5, 1.1) > one * 0.9 && tone(x, midi(63), 0.5, 1.1) > one * 0.9 && tone(x, midi(60), 0.5, 1.1) < 0.02);
        const Fn press = [](Engine& e) { e.params[pMod1Src] = kSrcPressure; e.params[pMod1Dst] = kDstVolume; e.params[pMod1Amt] = -100; };
        const Buf y = play(kPlayPoly, press, { on(0, 48, 1), on(0, 60, 2), { 0.1, [](Engine& e) { e.pressure(2, 127); } } }, 1.2);
        report("mpe_pressure", tone(y, midi(48), 0.5, 1.1) > one * 0.9 && tone(y, midi(60), 0.5, 1.1) < one * 0.6);
        const Buf z = play(kPlayPoly, press, { on(0, 48), on(0, 60), { 0.1, [](Engine& e) { e.polyPressure(0, 60, 127); } } }, 1.2);
        report("poly_pressure", tone(z, midi(48), 0.5, 1.1) > one * 0.9 && tone(z, midi(60), 0.5, 1.1) < one * 0.6);
    }
    {   // Retrig starts the envelopes again, Legato doesn't
        const Fn pluck = [](Engine& e) { e.params[pAmpDecay] = 150; e.params[pAmpSustain] = 10; };
        const std::vector<Ev> ev = { on(0, 48), on(0.6, 55) };
        const double l = tone(play(kPlayLegato, pluck, ev), midi(55), 0.6, 0.7), r = tone(play(kPlayRetrig, pluck, ev), midi(55), 0.6, 0.7);
        snprintf(t, sizeof t, "second note: legato %.4f, retrig %.4f", l, r); report("retrig_vs_legato", r > 0.2 * one && l < 0.4 * r && l > 0.05 * one, t);
        const Buf m = play(kPlayRetrig, none, { on(0, 48), on(0.2, 55), off(0.5, 55) }, 1.2);
        report("retrig_is_mono", tone(m, midi(48), 0.25, 0.48) < 0.01 && tone(m, midi(48), 0.6, 1.1) > one * 0.9 && tone(m, midi(55), 0.6, 1.1) < 0.01);
    }
    {   // glide: Retrig slides when keys overlap; Always also from separate notes, in every mode
        const auto g = [](float always) { return Fn([=](Engine& e) { e.params[pGlide] = 400; e.params[pGlideMode] = always; }); };
        const std::vector<Ev> apart = { on(0, 48), off(0.2, 48), on(0.3, 60) }, over = { on(0, 48), on(0.3, 60) };
        const auto at = [&](const Buf& x) { return tone(x, midi(60), 0.31, 0.41) / one; };       // near 1 = there at once
        report("glide_retrig_overlap", at(play(kPlayRetrig, g(0), over)) < 0.5 && at(play(kPlayRetrig, g(0), apart)) > 0.8);
        report("glide_legato_apart", at(play(kPlayLegato, g(0), apart)) > 0.8 && at(play(kPlayLegato, g(1), apart)) < 0.5);
        report("glide_poly", at(play(kPlayPoly, g(0), apart)) > 0.8 && at(play(kPlayPoly, g(0), over)) < 0.5 && at(play(kPlayPoly, g(1), apart)) < 0.5);
        report("glide_arrives", tone(play(kPlayPoly, g(1), apart, 1.4), midi(60), 0.8, 1.3) > one * 0.9);
    }
    {   // LFO Retrig and lanes in Once run for each note
        const Fn lfo = [](Engine& e) { e.params[pMod1Src] = kSrcLfo1; e.params[pMod1Dst] = kDstVolume; e.params[pMod1Amt] = 100; e.params[pLfo1Retrig] = 1; };
        const Buf a = play(kPlayPoly, lfo, { on(0, 48) }), b = play(kPlayPoly, lfo, { on(0, 48), on(0.33, 60) });
        const Buf c = play(kPlayPoly, lfo, { on(0.33, 60) });
        double d = 0; for (size_t i = size_t(0.34 * sr); i < b.size(); ++i) d = std::max(d, double(std::fabs(b[i] - a[i] - c[i])));
        snprintf(t, sizeof t, "largest difference %.4f", d); report("lfo_per_note", d < 0.02, t);
        const Fn lane = [](Engine& e) {
            e.params[laneParam(0, 0)] = kDstVolume; e.params[laneParam(0, 1)] = 100; e.params[laneParam(0, 2)] = 5; e.params[laneParam(0, 3)] = kLaneOnce;
            const float p[2][2] = { { 0, 1 }, { 16, 0 } };
            for (int k = 0; k < kLanePoints; ++k) { e.params[lanePoint(0, k, 0)] = k < 2 ? p[k][0] : -1; e.params[lanePoint(0, k, 1)] = k < 2 ? p[k][1] : 0; e.params[lanePoint(0, k, 2)] = 0; } };
        const Buf x = play(kPlayPoly, lane, { on(0, 48) }), y = play(kPlayPoly, lane, { on(0, 48), on(0.33, 60) }), z = play(kPlayPoly, lane, { on(0.33, 60) });
        d = 0; for (size_t i = size_t(0.34 * sr); i < y.size(); ++i) d = std::max(d, double(std::fabs(y[i] - x[i] - z[i])));
        snprintf(t, sizeof t, "largest difference %.4f", d); report("lane_per_note", d < 0.02, t);
    }
    {   // Plaits: a chord has all its notes, on both oscillators; every model with 8 voices stays finite
        const Fn va = [](Engine& e) { e.params[pWave] = kWaveCount + 8; e.params[pOsc2Wave] = kWaveCount + 9; e.params[pOsc2Level] = 100; };
        const auto lvl = [&](std::vector<Ev> ev, int n) { return tone(play(kPlayPoly, va, ev), midi(n), 0.4, 0.9); };
        bool ok = true; double worst = 1;
        for (int n : { 48, 55, 64 }) { const double q = lvl({ on(0, 48), on(0, 55), on(0, 64) }, n) / lvl({ on(0, n) }, n); worst = std::fabs(q - 1) > std::fabs(worst - 1) ? q : worst; ok = ok && q > 0.7 && q < 1.4; }
        snprintf(t, sizeof t, "furthest level against the note alone %.2f", worst); report("plaits_chord", ok, t);
        bool fin = true;
        for (int m = 0; m < kWaveTotal - kWaveCount; ++m)
        {
            std::vector<Ev> ev; for (int i = 0; i < 12; ++i) ev.push_back(on(i * 0.02, 36 + 5 * i));
            fin = fin && finite(play(kPlayPoly, [=](Engine& e) { e.params[pWave] = float(kWaveCount + m); }, ev, 0.3));
        }
        report("plaits_8_voices_finite", fin);
    }
    {   // stealing and changing the mode while notes sound: no clicks (as steep as a chord of sines at most), and one note is left
        std::vector<Ev> ev; for (int i = 0; i < 24; ++i) ev.push_back(on(i * 0.03, 40 + (i * 7) % 24));
        const Fn free = [](Engine& e) { e.params[pAmpAttack] = 5; };
        const double steep = maxStep(play(kPlayPoly, free, ev));
        double limit = 8 * one * 2 * M_PI * midi(64) / sr;
        snprintf(t, sizeof t, "steepest %.4f, allowed %.4f", steep, limit); report("steal_no_click", steep < limit, t);
        const Buf x = play(kPlayPoly, free, { on(0, 48), on(0, 55), on(0, 64), par(0.3, pPlayMode, kPlayLegato), par(0.6, pPlayMode, kPlayPoly), on(0.6, 72) }, 1.2);
        report("mode_switch", maxStep(x) < 4 * one * 2 * M_PI * midi(72) / sr && tone(x, midi(48), 0.35, 0.58) < 0.01 && tone(x, midi(64), 0.35, 0.58) > one * 0.9
               && tone(x, midi(64), 0.7, 1.1) > one * 0.9 && tone(x, midi(72), 0.7, 1.1) > one * 0.9);
    }
    {   // free running: the notes of a chord don't all start in the same place
        const Buf x = play(kPlayPoly, [](Engine& e) { e.params[pPhaseReset] = 0; e.params[pWave] = 2; }, { on(0, 48), on(0, 55), on(0, 64), { 0.5, [](Engine& e) { e.allNotesOff(); } } }, 1);
        report("free_running_and_all_off", finite(x) && tone(x, midi(55), 0.1, 0.45) > 0.05 && tone(x, midi(55), 0.6, 0.95) < 1e-4);
    }
    {   // Spread: lowest left, middle in the centre, highest right, in any order of playing
        const Fn wide = [](Engine& e) { e.params[pSpread] = 100; }, half = [](Engine& e) { e.params[pSpread] = 50; };
        const auto balance = [&](const Buf& l, const Buf& r, int n, double t0, double t1) {     // -1 left .. 1 right
            const double a = tone(l, midi(n), t0, t1), b = tone(r, midi(n), t0, t1); return (std::atan2(b, a) - M_PI / 4) / (M_PI / 4); };
        const auto near = [](double a, double b) { return std::fabs(a - b) < 0.02; };
        Buf r;
        Buf l = play(kPlayPoly, wide, { on(0, 64), on(0, 48), on(0, 55) }, 1, &r);
        snprintf(t, sizeof t, "low %.2f, middle %.2f, high %.2f", balance(l, r, 48, 0.3, 0.9), balance(l, r, 55, 0.3, 0.9), balance(l, r, 64, 0.3, 0.9));
        report("spread_places", near(balance(l, r, 48, 0.3, 0.9), -1) && near(balance(l, r, 55, 0.3, 0.9), 0) && near(balance(l, r, 64, 0.3, 0.9), 1), t);
        const double power = std::hypot(tone(l, midi(48), 0.3, 0.9), tone(r, midi(48), 0.3, 0.9)) / (std::sqrt(2.0) * one);
        l = play(kPlayPoly, half, { on(0, 48), on(0, 55), on(0, 60), on(0, 64) }, 1, &r);
        report("spread_half_four_notes", near(balance(l, r, 48, 0.3, 0.9), -0.5) && near(balance(l, r, 55, 0.3, 0.9), -1 / 6.0) && near(balance(l, r, 60, 0.3, 0.9), 1 / 6.0) && near(balance(l, r, 64, 0.3, 0.9), 0.5));
        report("spread_same_power", std::fabs(power - 1) < 0.02);
        l = play(kPlayPoly, wide, { on(0, 48), off(0.5, 48), on(0.5, 60) }, 1, &r);
        report("spread_one_note_centre", diff(l, r) == 0);
        bool same = true;
        for (int m : { kPlayLegato, kPlayRetrig }) { l = play(m, wide, { on(0, 48), on(0.2, 55), on(0.4, 64) }, 1, &r); same = same && diff(l, r) == 0; }
        report("spread_mono_modes_centre", same);
        l = play(kPlayPoly, none, { on(0, 48), on(0, 64) }, 1, &r);
        report("spread_off_is_mono", diff(l, r) == 0 && diff(l, play(kPlayPoly, none, { on(0, 48), on(0, 64) })) == 0);
        l = play(kPlayPoly, wide, { on(0, 48), on(0.2, 55), on(0.4, 64), off(0.6, 64) }, 1.2, &r);
        report("spread_note_by_note", near(balance(l, r, 48, 0.02, 0.19), 0) && near(balance(l, r, 55, 0.3, 0.39), 1) && near(balance(l, r, 55, 0.7, 1.1), 0) && near(balance(l, r, 48, 0.7, 1.1), -1)
               && maxStep(l) < 3 * 1.42 * one * 2 * M_PI * midi(64) / sr && maxStep(r) < 3 * 1.42 * one * 2 * M_PI * midi(64) / sr);
        l = play(kPlayPoly, [](Engine& e) { e.params[pSpread] = 100; e.params[pBellGain] = -12; }, { on(0, 48), on(0, 64), off(0.3, 48), off(0.3, 64), on(0.7, 55) }, 1.2, &r);
        double d = 0; for (size_t i = size_t(1.0 * sr); i < l.size(); ++i) d = std::max(d, double(std::fabs(l[i] - r[i])));
        report("spread_back_to_centre", d < 1e-6 && maxStep(l) < 0.1 && maxStep(r) < 0.1);
        l = play(kPlayPoly, [](Engine& e) { e.params[pMod1Src] = kSrcVelocity; e.params[pMod1Dst] = kDstSpread; e.params[pMod1Amt] = 100; }, { on(0, 48), on(0, 64) }, 1, &r);
        report("spread_as_destination", near(balance(l, r, 48, 0.3, 0.9), -100 / 127.0) && near(balance(l, r, 64, 0.3, 0.9), 100 / 127.0));
    }
    for (int k = 0; k < 2; ++k)
    {   // work of 8 voices
        std::vector<Ev> ev; for (int i = 0; i < 8; ++i) ev.push_back(on(0, 40 + 5 * i));
        const auto t0 = std::chrono::steady_clock::now();
        play(kPlayPoly, [=](Engine& e) { e.params[pWave] = 2; e.params[pFilterMode] = 1; if (k) { e.params[pUniMode] = kUniDetune; e.params[pUniVoices] = 3; } }, ev, 2);
        printf("8 voices%s: %.0f %% of one core\n", k ? " with 3 unison copies" : "", 50 * std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
    }
    printf("%d failures\n", failures);
    return failures != 0;
}
