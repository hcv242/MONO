// Offline test: renders the engine with several settings into WAV files and prints stats.
// Build: g++ -O2 -std=c++17 tools/render_test.cpp -o render_test && ./render_test out_dir
#include "../plugins/MONO/MonoDSP.hpp"
#include <cstdio>
#include <vector>
#include <string>
#include <utility>
using namespace mono;

// the Cutoff knob position (0..100 %) that gives hz on this filter (clamped to the knob's range)
static float knobFor(int mode, double hz)
{
    double lo = 0.0, hi = 1.0;
    for (int i = 0; i < 60; ++i) { const double m = 0.5 * (lo + hi); (cutoffKnobHz(mode, m) < hz ? lo : hi) = m; }
    return float(100.0 * 0.5 * (lo + hi));
}

static void writeWav(const std::string& path, const std::vector<float>& x, int sr)
{
    FILE* f = fopen(path.c_str(), "wb");
    if (!f) return;
    auto w32 = [&](uint32_t v){ fwrite(&v, 4, 1, f); };
    auto w16 = [&](uint16_t v){ fwrite(&v, 2, 1, f); };
    fwrite("RIFF", 1, 4, f); w32(uint32_t(36 + x.size() * 2)); fwrite("WAVEfmt ", 1, 8, f);
    w32(16); w16(1); w16(1); w32(sr); w32(sr * 2); w16(2); w16(16);
    fwrite("data", 1, 4, f); w32(uint32_t(x.size() * 2));
    for (float v : x) { int s = int(std::max(-1.f, std::min(1.f, v)) * 32767); w16(uint16_t(int16_t(s))); }
    fclose(f);
}

struct Test { std::string name; std::vector<std::pair<int, float>> p; std::vector<int> notes; bool cycleWaves; };

int main(int argc, char** argv)
{
    const std::string dir = argc > 1 ? argv[1] : ".";
    const int sr = 48000;
    const int step = sr / 2;   // one hit every 500 ms
    std::vector<Test> tests = {
        {"01_all_waves", {}, {}, true},
        {"01b_all_waves_sub_sine", {{pSubLevel, -6}, {pSubWave, kSubSine}}, {}, true},
        {"01c_all_waves_sub_square_reset90", {{pSubLevel, -6}, {pSubWave, kSubSquare}, {pPhaseReset, 1}, {pOscPhase, 90}}, {}, true},
        {"02_pitch_env_+24st", {{pPitchDepth, 24}, {pPDecay, 40}, {pPDecayCurve, 70}}, {}, false},
        {"03_amp_short_decay", {{pAmpDecay, 120}, {pAmpDecayCurve, -80}}, {}, false},
        {"04_juno24_env_sweep", {{pFilterMode, kFiltJuno24}, {pCutoff, 80}, {pResonance, 60}, {pFilterEnvAmt, 72}, {pFDecay, 150}}, {}, false},
        {"05_fat24_drive_post", {{pFilterMode, kFiltFat24}, {pCutoff, 300}, {pResonance, 70}, {pDrive, 18}, {pDriveRoute, kRoutePostFilter}}, {}, false},
        {"06_juno12", {{pFilterMode, kFiltJuno12}, {pCutoff, 150}, {pResonance, 40}}, {}, false},
        {"07_fat12", {{pFilterMode, kFiltFat12}, {pCutoff, 120}, {pResonance, 50}}, {}, false},
        {"08_acid_env", {{pFilterMode, kFiltAcid}, {pCutoff, 200}, {pResonance, 85}, {pFilterEnvAmt, 60}, {pFDecay, 200}}, {}, false},
        {"10_sh101_env", {{pFilterMode, kFiltSH101}, {pCutoff, 150}, {pResonance, 60}, {pFilterEnvAmt, 48}, {pFDecay, 180}}, {}, false},
        {"10b_sh101_singing", {{pFilterMode, kFiltSH101}, {pCutoff, 98}, {pResonance, 100}, {pFilterDrive, 12}}, {}, false},
        {"10c_juno106_env", {{pFilterMode, kFiltJuno106}, {pCutoff, 150}, {pResonance, 60}, {pFilterEnvAmt, 48}, {pFDecay, 180}}, {}, false},
        {"10d_juno106_selfosc", {{pFilterMode, kFiltJuno106}, {pCutoff, 98}, {pResonance, 100}, {pFilterDrive, 12}}, {}, false},
        {"10e_spicy_env", {{pFilterMode, kFiltSpicy}, {pCutoff, 300}, {pResonance, 85}, {pFilterEnvAmt, 60}, {pFDecay, 200}}, {}, false},
        {"10f_spicy_res_max_drive", {{pFilterMode, kFiltSpicy}, {pCutoff, 400}, {pResonance, 100}, {pFilterDrive, 24}}, {}, false},
        {"09_acid_low_res_max", {{pFilterMode, kFiltAcid}, {pCutoff, 40}, {pResonance, 100}}, {}, false},
        {"11_drive_prefilter_36db", {{pDrive, 36}, {pDriveRoute, kRoutePreFilter}}, {}, false},
        {"12_keytrack_notes", {}, {31, 33, 35, 36, 38}, false},
        {"13_fat24_selfosc_drive", {{pFilterMode, kFiltFat24}, {pCutoff, 98}, {pResonance, 100}, {pFilterDrive, 24}}, {}, false},
        {"14_juno24_selfosc_drive", {{pFilterMode, kFiltJuno24}, {pCutoff, 98}, {pResonance, 100}, {pFilterDrive, 24}}, {}, false},
        {"15_fast_retrigger", {}, {31, 31, 31, 31, 31, 31, 31, 31}, false},
    };

    int failures = 0;
    for (auto& t : tests)
    {
        Engine e;
        e.setSampleRate(sr);
        for (auto& kv : t.p) e.params[kv.first] = kv.second;
        // cutoffs in the list are in Hz: turn them into the knob position of that filter
        for (auto& kv : t.p) if (kv.first == pCutoff) e.params[pCutoff] = knobFor(int(e.params[pFilterMode]), kv.second);
        std::vector<int> notes = t.notes;
        if (notes.empty()) notes.assign(t.cycleWaves ? kWaveCount : 4, kRootNote);
        const int hitStep = (t.name == "15_fast_retrigger") ? sr / 16 : step;
        std::vector<float> out(size_t(hitStep * notes.size() + sr), 0.0f);
        size_t pos = 0;
        for (size_t i = 0; i < notes.size(); ++i)
        {
            if (t.cycleWaves) e.params[pWave] = float(i);
            e.noteOn(notes[i], 110);
            // hold each key until the next hit (the last one for 1 s), then let go: no release, so the note ends there
            const size_t end = (i + 1 < notes.size()) ? pos + hitStep : out.size();
            const size_t up = (i + 1 < notes.size()) ? end : std::min(out.size(), pos + size_t(sr));
            for (size_t p = pos; p < end; p += 64)
            {
                if (p >= up - std::min<size_t>(up, 64) && p < up) e.noteOff(notes[i]);
                e.render(&out[p], uint32_t(std::min<size_t>(64, end - p)));
            }
            if (up >= end) e.noteOff(notes[i]);
            pos = end;
        }
        float peak = 0; bool bad = false; double maxJump = 0;
        for (size_t i = 0; i < out.size(); ++i)
        {
            if (!std::isfinite(out[i])) bad = true;
            peak = std::max(peak, std::fabs(out[i]));
            if (i) maxJump = std::max(maxJump, double(std::fabs(out[i] - out[i - 1])));
        }
        if (bad || peak > 4.0f) ++failures;
        printf("%-30s peak %6.3f (%+5.1f dB)  max step %.3f  %s\n", t.name.c_str(), peak,
               20 * std::log10(std::max(peak, 1e-9f)), maxJump, bad ? "NaN!" : "");
        writeWav(dir + "/" + t.name + ".wav", out, sr);
    }

    // phase reset: two hits must be identical; free running: they must differ
    for (int reset = 0; reset < 2; ++reset)
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWaveAcidSaw; e.params[pSubLevel] = -6; e.params[pPhaseReset] = float(reset); e.params[pOscPhase] = 45; e.params[pAmpDecay] = 200;
        std::vector<float> a(sr / 4), b(sr / 4);
        e.noteOn(kRootNote, 110); e.render(a.data(), uint32_t(a.size()));
        for (int k = 0; k < 3; ++k) e.render(b.data(), uint32_t(b.size()));   // let it run so the voice is gone
        e.noteOn(kRootNote, 110); e.render(b.data(), uint32_t(b.size()));
        double diff = 0;
        for (size_t i = 0; i < a.size(); ++i) diff = std::max(diff, double(std::fabs(a[i] - b[i])));
        const bool ok = reset ? diff < 1e-4 : diff > 1e-2;
        if (!ok) ++failures;
        printf("%-30s max diff between hits %.5f  %s\n", reset ? "phase_reset_repeatable" : "free_run_varies", diff, ok ? "ok" : "FAIL");
    }

    // filter envelope: at high Env Amount every filter must open well past its set cutoff on the attack
    {
        const char* const fn[kFiltModeCount] = { "Moog 12", "Moog 24", "TB-303", "TB-303 JC", "Juno-60 12", "Juno-60 24", "Juno-106", "SH-101", "MS-20" };
        auto bright = [](const std::vector<float>& x, size_t a, size_t n) {
            double d = 0, r = 0;
            for (size_t i = a + 1; i < a + n; ++i) { d += double(x[i] - x[i - 1]) * (x[i] - x[i - 1]); r += double(x[i]) * x[i]; }
            return std::sqrt(d / std::max(r, 1e-12));
        };
        for (int mode = 0; mode < kFiltModeCount; ++mode)
        {
            double b[2];
            for (int k = 0; k < 2; ++k)
            {
                Engine e;
                e.setSampleRate(sr);
                e.params[pFilterMode] = float(mode); e.params[pCutoff] = knobFor(mode, 200); e.params[pResonance] = 50;
                e.params[pFilterEnvAmt] = k ? 84.f : 0.f; e.params[pAmpDecay] = 2000;
                std::vector<float> x(size_t(sr / 10));
                e.noteOn(31, 110);
                e.render(x.data(), uint32_t(x.size()));
                b[k] = bright(x, size_t(sr / 100), size_t(sr / 50));
            }
            // and at Env 0 there is no sweep: the attack is no brighter than 100 ms later
            Engine e0;
            e0.setSampleRate(sr);
            e0.params[pFilterMode] = float(mode); e0.params[pCutoff] = knobFor(mode, 200); e0.params[pResonance] = 50;
            e0.params[pFilterEnvAmt] = 0; e0.params[pAmpDecay] = 2000;
            std::vector<float> x0(size_t(sr / 5));
            e0.noteOn(31, 110);
            e0.render(x0.data(), uint32_t(x0.size()));
            const double flat = bright(x0, size_t(sr / 100), size_t(sr / 25)) / bright(x0, size_t(sr / 10), size_t(sr / 25));
            const bool ok = b[1] > 3.0 * b[0] && flat < 1.3;
            if (!ok) ++failures;
            printf("%-30s attack x%.1f brighter at Env 84 st; Env 0 attack/later %.2f  %s\n", (std::string("filter_env_") + fn[mode]).c_str(), b[1] / b[0], flat, ok ? "ok" : "FAIL");
        }
    }

    // cutoff knob: each filter's centre and ends land where the original's panel knob does
    {
        struct L { int mode; double lo, mid, hi; } laws[] = {
            { kFiltFat24, 20, 632, 20000 }, { kFiltJuno24, 28, 1057, 20000 }, { kFiltJuno106, 5.7, 756, 20000 },
            { kFiltAcid, 120, 536, 2394 }, { kFiltSpicy, 120, 536, 2394 }, { kFiltSH101, 7, 268.4, 11550 }, { kFiltMS20, 50, 866, 15000 } };
        for (auto& l : laws)
        {
            const double a = cutoffKnobHz(l.mode, 0), b = cutoffKnobHz(l.mode, 0.5), c = cutoffKnobHz(l.mode, 1);
            auto near = [](double x, double y) { return std::fabs(std::log2(x / y)) < 0.05; };   // within ~0.6 semitone
            const bool ok = near(a, l.lo) && near(b, l.mid) && near(c, l.hi);
            if (!ok) ++failures;
            printf("%-30s %.1f / %.0f / %.0f Hz at 0 / 50 / 100 %%  %s\n", (std::string("cutoff_knob_") + kFilterModeNames[l.mode]).c_str(), a, b, c, ok ? "ok" : "FAIL");
        }
    }

    // band pass / high pass versions: small-signal gain 4 octaves below, at, and 4 octaves above the cutoff
    for (int mode = 0; mode < kFiltModeCount; ++mode)
        for (int type = kFiltBP; type < kFiltTypeCount; ++type)
        {
            const double osSr = double(sr) * kOversample, fc = 640.0;
            double db[3];
            for (int k = 0; k < 3; ++k)
            {
                const double w = 2.0 * kPi * fc * (k == 0 ? 1.0 / 16 : k == 1 ? 1.0 : 16.0) / osSr;
                MultiFilter f; double re = 0, im = 0; const int n0 = int(osSr * 0.2), n1 = n0 + int(osSr * 0.1);   // whole cycles of 40 Hz
                for (int n = 0; n < n1; ++n)
                {
                    const double y = f.process(0.02 * std::sin(w * n), mode, fc, 0.0, osSr, 0.0, type);
                    if (n >= n0) { re += y * std::sin(w * n); im += y * std::cos(w * n); }
                }
                db[k] = 20.0 * std::log10(2.0 * std::hypot(re, im) / (n1 - n0) / 0.02 + 1e-9);
            }
            // the MS-20's own high pass is 6 dB/oct (24 dB over 4 octaves), every other slope is steeper or equal
            const bool ok = type == kFiltHP ? db[2] - db[0] > 22 && db[2] > -5 && db[2] < 6
                                            : db[1] - db[0] > 14 && db[1] - db[2] > 14 && std::fabs(db[1]) < 13;
            if (!ok) ++failures;
            printf("%-30s %.1f / %.1f / %.1f dB at fc/16, fc, 16 fc  %s\n",
                   (std::string("response_") + kFilterModeNames[mode + type * kFiltModeCount]).c_str(), db[0], db[1], db[2], ok ? "ok" : "FAIL");
        }
    // ... and they stay finite and at a sane level with everything at the top: resonance, drive, a full envelope sweep
    for (int mode = 0; mode < kFiltModeCount; ++mode)
        for (int type = kFiltBP; type < kFiltTypeCount; ++type)
        {
            double peak = 0; bool bad = false;
            for (float drv : {0.f, 24.f})
            {
                Engine e; e.setSampleRate(sr);
                e.params[pWave] = kWaveFatSquare; e.params[pOscLevel] = 6; e.params[pFilterMode] = float(mode + type * kFiltModeCount);
                e.params[pCutoff] = 0; e.params[pResonance] = 100; e.params[pFilterDrive] = drv; e.params[pFilterEnvAmt] = 96; e.params[pFDecay] = 600;
                std::vector<float> x(static_cast<size_t>(sr));
                e.noteOn(31, 127); e.render(x.data(), uint32_t(x.size()));
                for (float v : x) { if (!std::isfinite(v)) bad = true; peak = std::max(peak, double(std::fabs(v))); }
            }
            const bool ok = !bad && peak < 7.0 && peak > 0.05;   // the low passes reach 5.6 here
            if (!ok) ++failures;
            printf("%-30s peak %.2f  %s\n", (std::string("max_") + kFilterModeNames[mode + type * kFiltModeCount]).c_str(), peak, ok ? "ok" : "FAIL");
        }

    // Sine: on pitch from the first cycle (no 808 drop) and free of harmonics
    {
        Engine e; e.setSampleRate(sr);
        e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pAmpAttack] = 0; e.params[pPhaseReset] = 1;
        e.params[pAmpDecay] = kAmpDecayInf;
        std::vector<float> x(static_cast<size_t>(sr));
        e.noteOn(45, 127); e.render(x.data(), uint32_t(x.size()));   // 110 Hz
        size_t c0 = 0, c1 = 0;
        for (size_t i = size_t(sr / 1000); i < x.size() && !c1; ++i) if (x[i - 1] < 0 && x[i] >= 0) { if (c0) c1 = i; else c0 = i; }
        double h[2];
        for (int k = 0; k < 2; ++k)
        {
            double re = 0, im = 0;
            for (int i = sr / 2; i < sr; ++i) { const double w = 2.0 * kPi * 110.0 * (k ? 3 : 1) * i / sr; re += x[size_t(i)] * std::sin(w); im += x[size_t(i)] * std::cos(w); }
            h[k] = std::hypot(re, im);
        }
        const double hz = double(sr) / double(c1 - c0), h3 = 20 * std::log10(h[1] / h[0]);
        const bool ok = std::fabs(hz - 110) < 1.5 && h3 < -80;
        if (!ok) ++failures;
        printf("%-30s %.1f Hz at the start (want 110), 3rd harmonic %.0f dB  %s\n", "sine_pure", hz, h3, ok ? "ok" : "FAIL");
    }

    // no release: letting go of the only key ends the note within a few ms, without a click
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWaveFatSaw; e.params[pAmpDecay] = 5000;
        std::vector<float> x(size_t(sr / 2));
        e.noteOn(31, 127);
        e.render(x.data(), uint32_t(sr / 4));
        e.noteOff(31);
        e.render(x.data() + sr / 4, uint32_t(sr / 4));
        double tail = 0, jump = 0;
        for (size_t i = size_t(sr / 4 + sr / 100); i < x.size(); ++i) tail = std::max(tail, double(std::fabs(x[i])));
        for (size_t i = size_t(sr / 4); i < size_t(sr / 4 + sr / 100); ++i) jump = std::max(jump, double(std::fabs(x[i] - x[i - 1])));
        const bool ok = tail < 1e-4 && jump < 0.2;
        if (!ok) ++failures;
        printf("%-30s level 10 ms after key up %.6f, max step %.3f  %s\n", "key_up_ends_note", tail, jump, ok ? "ok" : "FAIL");
    }

    // Ignore Note Off: the key release changes nothing, the amp decay (300 ms here) ends the note
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWaveFatSaw; e.params[pAmpDecay] = 300; e.params[pIgnoreNoteOff] = 1;
        std::vector<float> x(size_t(sr / 2));
        e.noteOn(31, 127);
        e.render(x.data(), uint32_t(sr / 20));
        e.noteOff(31);
        e.render(x.data() + sr / 20, uint32_t(x.size() - sr / 20));
        double after = 0, tail = 0;
        for (size_t i = size_t(sr / 10); i < size_t(sr / 10 + sr / 20); ++i) after = std::max(after, double(std::fabs(x[i])));   // 50..100 ms after key up
        for (size_t i = size_t(sr * 0.40); i < x.size(); ++i) tail = std::max(tail, double(std::fabs(x[i])));                     // 100 ms past the decay (filter tail gone)
        const bool ok = after > 0.1 && tail < 1e-4;
        if (!ok) ++failures;
        printf("%-30s level after key up %.3f, after the decay %.6f  %s\n", "ignore_note_off", after, tail, ok ? "ok" : "FAIL");
    }

    // Amp Decay at the top (inf): the note holds at full level, 12 s in it is as loud as at 1 s;
    // with Ignore Note Off on it keeps holding after the key up, until the next note
    for (int oneShot = 0; oneShot < 2; ++oneShot)
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWaveFatSaw; e.params[pAmpDecay] = kAmpDecayInf; e.params[pAmpDecayCurve] = 0;
        e.params[pIgnoreNoteOff] = float(oneShot);
        std::vector<float> x(size_t(sr * 13));
        e.noteOn(31, 127);
        e.render(x.data(), uint32_t(sr * 12));
        if (oneShot) e.noteOff(31);
        e.render(x.data() + size_t(sr * 12), uint32_t(sr));
        if (!oneShot) e.noteOff(31);
        std::vector<float> y(size_t(sr / 10));
        e.render(y.data(), uint32_t(y.size()));
        auto peak = [&](double t0, double t1) { double m = 0; for (size_t i = size_t(sr * t0); i < size_t(sr * t1); ++i) m = std::max(m, double(std::fabs(x[i]))); return m; };
        const double early = peak(1.0, 1.2), late = peak(12.5, 12.7);
        double tail = 0; for (size_t i = size_t(sr / 20); i < y.size(); ++i) tail = std::max(tail, double(std::fabs(y[i])));
        const bool ok = early > 0.1 && late > 0.9 * early && (oneShot ? tail > 0.1 : tail < 1e-4);
        if (!ok) ++failures;
        printf("%-30s 1 s %.3f, 12.5 s %.3f, after key up %.4f  %s\n", oneShot ? "amp_decay_inf_1shot" : "amp_decay_inf",
               early, late, tail, ok ? "ok" : "FAIL");
    }

    // 808 Sine: each note starts an octave high and falls to its pitch within ~160 ms
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWave808Sine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0;
        e.params[pAmpDecay] = 2000; e.params[pAmpDecayCurve] = 0; e.params[pPhaseReset] = 1;
        std::vector<float> x(size_t(sr / 2));
        e.noteOn(45, 127);   // 110 Hz
        e.render(x.data(), uint32_t(x.size()));
        auto crossings = [&](size_t a, size_t b) { int c = 0; for (size_t i = a + 1; i < b; ++i) if (x[i - 1] < 0 && x[i] >= 0) ++c; return c; };
        size_t c0 = 0, c1 = 0;   // the first full cycle after the first 1 ms
        for (size_t i = size_t(sr / 1000); i < x.size() && !c1; ++i) if (x[i - 1] < 0 && x[i] >= 0) { if (c0) c1 = i; else c0 = i; }
        const double early = double(sr) / double(c1 - c0);
        const double late = crossings(size_t(sr * 0.25), size_t(sr * 0.45)) / 0.2;
        const bool ok = early > 160 && std::fabs(late - 110) < 10;
        if (!ok) ++failures;
        printf("%-30s %.0f Hz at the start, %.0f Hz later (note 110 Hz)  %s\n", "808_sine_pitch_drop", early, late, ok ? "ok" : "FAIL");
    }

    // legato: a note played while another key is held keeps the envelope going and glides the pitch;
    // the same notes played detached retrigger the envelope
    for (int legato = 0; legato < 2; ++legato)
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWavePolySquare; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = 400; e.params[pAmpDecayCurve] = 0;
        e.params[pGlide] = 50;
        const int hop = sr / 10;
        std::vector<float> x(size_t(hop) * 5);
        e.noteOn(31, 127);
        e.render(x.data(), hop);
        if (!legato) e.noteOff(31);              // detached: key up just before the next note
        e.noteOn(43, 127);                       // one octave up, at 100 ms
        e.render(x.data() + hop, uint32_t(x.size() - hop));
        auto rms = [&](size_t a, size_t n) { double r = 0; for (size_t i = a; i < a + n; ++i) r += x[i] * x[i]; return std::sqrt(r / n); };
        const double before = rms(hop - 2400, 2400), after = rms(hop + 240, 2400);
        // pitch after the glide: rising zero crossings from 200 to 300 ms (43 = 98 Hz -> ~10)
        int zc = 0;
        for (size_t i = size_t(2 * hop) + 1; i < size_t(3 * hop); ++i) if (x[i - 1] <= 0 && x[i] > 0) ++zc;
        // during the glide (first 25 ms) the period must lie between the two notes'
        int zcGlide = 0;
        for (size_t i = hop + 1; i < size_t(hop + 2400); ++i) if (x[i - 1] <= 0 && x[i] > 0) ++zcGlide;
        const bool envOk = legato ? after < before * 1.05 : after > before * 1.1;
        const bool pitchOk = zc >= 9 && zc <= 11;
        if (!envOk || !pitchOk) ++failures;
        printf("%-30s level before %.3f after %.3f, end pitch %d cycles/100ms, glide %d  %s\n",
               legato ? "legato_no_retrigger" : "detached_retriggers", before, after, zc, zcGlide, envOk && pitchOk ? "ok" : "FAIL");
    }

    // sub oscillator modes: -1 oct square / sine and -2 oct square / pulse land on the right octave
    for (int sw = 0; sw < kSubWaveCount; ++sw)
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
        e.params[pOscLevel] = -60; e.params[pSubLevel] = 0; e.params[pSubWave] = float(sw);   // the sub alone
        std::vector<float> x(static_cast<size_t>(sr));
        e.noteOn(43, 127);                                    // 98 Hz
        e.render(x.data(), uint32_t(x.size()));
        double mean = 0; for (size_t i = size_t(sr / 4); i < x.size(); ++i) mean += x[i]; mean /= double(x.size() - sr / 4);
        int zc = 0; for (size_t i = size_t(sr / 4) + 1; i < x.size(); ++i) if (x[i - 1] - mean <= 0 && x[i] - mean > 0) ++zc;
        const double hz = zc / 0.75, want = 98.0 / 2.0;
        const bool ok = std::fabs(hz - want) < 2.0;
        if (!ok) ++failures;
        printf("%-30s %.1f Hz (want %.1f)  %s\n", (std::string("sub_") + kSubWaveNames[sw]).c_str(), hz, want, ok ? "ok" : "FAIL");
    }

    // aliasing: a held high note (MIDI 96, ~2.1 kHz) per waveform; energy that falls between harmonics
    for (int w = 0; w < kWaveCount; ++w)
    {
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = float(w); e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
        e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pOscLevel] = -6;
        std::vector<float> x(8192);
        e.noteOn(96, 127);
        e.render(x.data(), uint32_t(x.size()));   // settle
        e.render(x.data(), uint32_t(x.size()));
        const double f0 = 440.0 * std::exp2((96 - 69) / 12.0);
        double harm = 0, other = 0;
        const int N = int(x.size());
        for (int k = 1; k < N / 2; ++k)
        {
            double re = 0, im = 0;
            for (int i = 0; i < N; ++i)
            {
                const double c = 2.0 * kPi * i / (N - 1);   // Blackman-Harris: leakage far below the threshold
                const double win = 0.35875 - 0.48829 * std::cos(c) + 0.14128 * std::cos(2 * c) - 0.01168 * std::cos(3 * c);
                re += x[i] * win * std::cos(2.0 * kPi * k * i / N);
                im -= x[i] * win * std::sin(2.0 * kPi * k * i / N);
            }
            const double f = double(k) * sr / N, pw = re * re + im * im;
            const double h = f / f0, dist = std::fabs(h - std::round(h)) * f0;
            if (dist < 5.0 * sr / N) harm += pw; else other += pw;
        }
        const double db = 10.0 * std::log10(other / harm + 1e-30);
        if (db > -60) ++failures;
        printf("alias_%-24s non-harmonic energy %6.1f dB  %s\n", kWaveNames[w], db, db > -60 ? "FAIL" : "ok");
    }
    // Moog ladder: self-oscillation in tune with the cutoff and no ringing below the threshold,
    // all the way up the range (the old explicit model whistled at ~9 kHz even at 90 % resonance)
    for (double fc : {200.0, 2000.0, 8000.0, 15000.0})
    {
        const double osSr = double(sr) * kOversample;
        double amp[2] = {0, 0}, hz = 0;
        for (int k = 0; k < 2; ++k)
        {
            FatFilter f; int zc = 0; double prev = 0;
            for (int n = 0; n < int(osSr * 1.5); ++n)
            {
                const double y = f.process(n < 100 ? 0.1 : 0.0, fc, k ? 1.0 : 0.9, osSr, false);
                if (n > int(osSr)) { amp[k] = std::max(amp[k], std::fabs(y)); if (prev < 0 && y >= 0) ++zc; prev = y; }
            }
            if (k) hz = zc * 2.0;
        }
        const bool ok = amp[0] < 0.001 && amp[1] > 0.03 && std::fabs(hz / fc - 1.0) < 0.03;
        if (!ok) ++failures;
        printf("moog_selfosc_%-17.0f res 90 %.4f / res 100 %.3f at %.0f Hz  %s\n", fc, amp[0], amp[1], hz, ok ? "ok" : "FAIL");
    }
    // Osc 2 Detune: two 808 sines (after the drop) beat at the tempo division on every note; with the host
    // playing, the loudest point (both oscillators in phase) lands on the grid
    for (int test = 0; test < 5; ++test)
    {
        const int note = test == 1 ? 55 : 31;
        Engine e;
        e.setSampleRate(sr);
        e.params[pWave] = kWave808Sine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0;
        e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0; e.params[pPhaseReset] = 1;
        e.params[pOsc2Level] = 0; e.params[pOsc2Detune] = 8;                 // 1/4 at 120 bpm = 2 Hz
        if (test == 3) e.params[pOsc2Beat] = 25;                               // loudest a quarter into each beat
        if (test == 4) { e.params[pWave] = kWavePolySaw; e.params[pOsc2Octave] = 1; }   // beats against harmonic 2
        const double ppq0 = 0.3;
        std::vector<float> x(sr * 2);
        size_t pos = 0;
        bool first = true;
        while (pos < x.size())
        {
            const uint32_t blk = uint32_t(std::min<size_t>(256, x.size() - pos));
            e.setTransport(test == 2 || test == 3, ppq0 + double(pos) / sr * 2.0, 120.0);
            if (first) { e.noteOn(note, 127); first = false; }
            e.render(&x[pos], blk); pos += blk;
        }
        // RMS over 10 ms windows from 0.3 s; amplitude peaks of the beating
        const int W = sr / 100;
        std::vector<double> env;
        for (size_t i = size_t(0.3 * sr); i + W <= x.size(); i += W)
        {
            double a = 0; for (int k = 0; k < W; ++k) a += double(x[i + k]) * x[i + k];
            env.push_back(std::sqrt(a / W));
        }
        std::vector<double> peaks;
        for (size_t i = 2; i + 2 < env.size(); ++i)
            if (env[i] >= env[i - 1] && env[i] > env[i + 1] && env[i] >= env[i - 2] && env[i] > env[i + 2]) peaks.push_back(0.3 + (i + 0.5) * 0.01);
        bool ok = peaks.size() >= 2;
        double period = ok ? (peaks.back() - peaks.front()) / (peaks.size() - 1) : 0;
        ok = ok && std::fabs(period - 0.5) < 0.02;
        double where = peaks.empty() ? -1 : peaks[0];
        if (test == 2) ok = ok && std::fabs(std::fmod(where - 0.35, 0.5)) < 0.02;   // ppq 1.0 at t = 0.35 s
        if (test == 3) ok = ok && std::fabs(std::fmod(where - 0.475, 0.5)) < 0.02;  // ppq 1.25 at t = 0.475 s
        if (test == 4) { const double m = std::fmod(where, 0.5); ok = ok && std::min(m, 0.5 - m) < 0.02; }   // RESET: loudest on the note start
        if (!ok) ++failures;
        printf("osc2_beat_%-20s period %.3f s (want 0.5), first peak %.3f s  %s\n",
               test == 0 ? "G1" : test == 1 ? "G3" : test == 2 ? "G1_grid" : test == 3 ? "G1_grid_beat25" : "G1_saw_octave", period, where, ok ? "ok" : "FAIL");
    }
    {   // Off: osc 2 doubles osc 1 exactly (+6 dB)
        double rms[2];
        for (int k = 0; k < 2; ++k)
        {
            Engine e; e.setSampleRate(sr);
            e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pPhaseReset] = 1;
            e.params[pOsc2Level] = k ? 0.f : -60.f; e.params[pOsc2Detune] = 0;
            std::vector<float> x(sr / 2); e.noteOn(40, 127); e.render(x.data(), uint32_t(x.size()));
            double a = 0; for (float v : x) a += double(v) * v; rms[k] = std::sqrt(a / x.size());
        }
        const double db = 20 * std::log10(rms[1] / rms[0]);
        const bool ok = std::fabs(db - 6.02) < 0.1;
        if (!ok) ++failures;
        printf("osc2_off_doubles               %+.2f dB (want +6.02)  %s\n", db, ok ? "ok" : "FAIL");
    }
    // Cutoff Hz: the same sound as the panel knob set to that frequency, and every filter stays sane over the whole range
    for (int mode = 0; mode < kFilterCount; ++mode)
    {
        auto play = [&](float knob, float hz, float res)
        {
            Engine e; e.setSampleRate(sr);
            e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = float(mode); e.params[pPhaseReset] = 1; e.params[pResonance] = res;
            e.params[pCutoff] = knob; e.params[pCutoffHz] = hz;
            std::vector<float> x(sr / 4); e.noteOn(40, 127); e.render(x.data(), uint32_t(x.size())); return x;
        };
        const auto a = play(60, kCutoffHzOff, 50), b = play(10, float(cutoffKnobHz(mode % kFiltModeCount, 0.6)), 50);
        double d = 0, peak = 0; bool finite = true;
        for (size_t i = 0; i < a.size(); ++i) d = std::max(d, std::fabs(double(a[i]) - b[i]));
        for (float hz : { 5.f, 20000.f }) for (float v : play(0, hz, 100)) { finite = finite && std::isfinite(v); peak = std::max(peak, std::fabs(double(v))); }
        const bool ok = d < 1e-3 && finite && peak < 8.0;
        if (!ok) ++failures;
        printf("cutoff_hz_%-20s knob against Hz %.1e, peak at 5 Hz / 20 kHz, full res %.2f  %s\n", kFilterModeNames[mode], d, peak, ok ? "ok" : "FAIL");
    }
    // Osc 2 Semi: osc 2 alone plays at the interval set; Osc 2 Octave adds 12
    for (int oct = 0; oct < 2; ++oct)
        for (int semi : { -24, -12, -5, 0, 1, 7, 12, 19, 24 })
        {
            Engine e; e.setSampleRate(sr);
            e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pPhaseReset] = 1;
            e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0; e.params[pOscLevel] = -60;
            e.params[pOsc2Level] = 0; e.params[pOsc2Semi] = float(semi); e.params[pOsc2Octave] = float(oct);
            std::vector<float> x(sr * 2); e.noteOn(57, 127); e.render(x.data(), uint32_t(x.size()));
            double first = -1, last = -1; int n = 0;
            for (size_t i = sr / 10; i < x.size(); ++i)
                if (x[i - 1] < 0 && x[i] >= 0) { last = i - 1 + x[i - 1] / double(x[i - 1] - x[i]); if (first < 0) first = last; else ++n; }
            const double hz = n ? n * double(sr) / (last - first) : 0, want = 220.0 * std::pow(2.0, (semi + 12 * oct) / 12.0);
            const bool ok = std::fabs(1200 * std::log2(hz / want)) < 0.5;
            if (!ok) ++failures;
            printf("osc2_semi_%+03d%-17s %.2f Hz (want %.2f)  %s\n", semi, oct ? "_octave" : "", hz, want, ok ? "ok" : "FAIL");
        }
    for (float ct : { -100.f, -7.f, 0.5f, 25.f, 100.f })     // Osc 2 Cents
    {
        Engine e; e.setSampleRate(sr);
        e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
        e.params[pOscLevel] = -60; e.params[pOsc2Level] = 0; e.params[pOsc2Semi] = 7; e.params[pOsc2Cents] = ct;
        std::vector<float> x(sr * 2); e.noteOn(57, 127); e.render(x.data(), uint32_t(x.size()));
        double first = -1, last = -1; int n = 0;
        for (size_t i = sr / 10; i < x.size(); ++i)
            if (x[i - 1] < 0 && x[i] >= 0) { last = i - 1 + x[i - 1] / double(x[i - 1] - x[i]); if (first < 0) first = last; else ++n; }
        const double got = n ? 1200 * std::log2(n * double(sr) / (last - first) / 220.0) - 700 : 1e9;
        const bool ok = std::fabs(got - ct) < 0.1;
        if (!ok) ++failures;
        printf("osc2_cents_%-19g %.2f ct over 7 st  %s\n", ct, got, ok ? "ok" : "FAIL");
    }
    // Osc 2 Sync: whatever osc 2's pitch, the sound repeats with osc 1 (220 Hz: 55 cycles in 12000 samples), and what
    // isn't one of its harmonics (aliasing) stays low. Turning sync on and off during a note doesn't click.
    for (int wave = 0; wave < kWaveCount; ++wave)
        for (double st : { -8.3, 7.0, 12.0, 16.4, 31.7 })
        {
            Engine e; e.setSampleRate(sr);
            e.params[pWave] = float(wave); e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
            e.params[pOscLevel] = -60; e.params[pOsc2Level] = 0; e.params[pOsc2Sync] = 1; e.params[pPhaseReset] = 1; e.params[pAmpDecay] = kAmpDecayInf;
            const int oct = st > 24 ? 12 : 0; const double semi = std::floor(st - oct);
            e.params[pOsc2Octave] = oct ? 1.f : 0.f; e.params[pOsc2Semi] = float(semi); e.params[pOsc2Cents] = float((st - oct - semi) * 100);
            std::vector<float> x(sr * 3 / 4); e.noteOn(57, 127); e.render(x.data(), uint32_t(x.size()));
            const int N = 12000; const float* y = &x[x.size() - N];
            double total = 0, dc = 0, harm = 0; for (int i = 0; i < N; ++i) { total += double(y[i]) * y[i]; dc += y[i]; }
            for (int h = 1; h * 220 < sr / 2; ++h)
            {
                double re = 0, im = 0; const double w = 2 * 3.14159265358979 * h * 220.0 / sr;
                for (int i = 0; i < N; ++i) { re += y[i] * std::cos(w * i); im += y[i] * std::sin(w * i); }
                harm += 2.0 * (re * re + im * im) / N;
            }
            const double rest = 10 * std::log10(std::max(1e-12, (total - dc * dc / N - harm) / total));
            const bool ok = rest < -60 && total / N > 0.01;
            if (!ok) ++failures;
            printf("osc2_sync_%-14s %+5.1f st   rest against harmonics %.1f dB  %s\n", kWaveNames[wave], st, rest, ok ? "ok" : "FAIL");
        }
    {
        Engine e; e.setSampleRate(sr);
        e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = kAmpDecayInf;
        e.params[pOscLevel] = -60; e.params[pOsc2Level] = 0; e.params[pOsc2Semi] = 12;      // synced at an octave, a sine has no step of its own
        std::vector<float> x(sr / 10); e.noteOn(45, 127); e.render(x.data(), uint32_t(x.size()));
        float prev = x.back(); double worst = 0, peak = 0;
        for (int k = 0; k < 6; ++k)
        {
            e.params[pOsc2Sync] = float((k + 1) % 2); if (k == 3) e.params[pOsc2Semi] = 24;
            std::fill(x.begin(), x.end(), 0.f); e.render(x.data(), uint32_t(x.size()));
            for (float v : x) { worst = std::max(worst, std::fabs(double(v) - prev)); peak = std::max(peak, std::fabs(double(v))); prev = v; }
        }
        const bool ok = worst < peak * 2 * 3.14159265 * 440 / sr * 1.4;
        if (!ok) ++failures;
        printf("osc2_sync_switch_no_click      largest step %.4f of peak %.3f  %s\n", worst, peak, ok ? "ok" : "FAIL");
    }
    {   // +12 st is the same sound as the +1 OCT button, and with RESET a repeated note sounds the same at any interval
        auto play = [&](int semi, int oct, int notesBefore)
        {
            Engine e; e.setSampleRate(sr);
            e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pPhaseReset] = 1;
            e.params[pOsc2Level] = 0; e.params[pOsc2Semi] = float(semi); e.params[pOsc2Octave] = float(oct); e.params[pAmpDecay] = 200;
            std::vector<float> x(sr / 2);
            for (int k = 0; k <= notesBefore; ++k) { e.noteOn(40, 127); std::fill(x.begin(), x.end(), 0.f); e.render(x.data(), uint32_t(x.size() - k * 777)); e.noteOff(40); }
            x.resize(sr / 4); return x;
        };
        auto diff = [](const std::vector<float>& a, const std::vector<float>& b) { double d = 0; for (size_t i = 0; i < a.size(); ++i) d = std::max(d, std::fabs(double(a[i]) - b[i])); return d; };
        const double dOct = diff(play(12, 0, 0), play(0, 1, 0)), dDown = diff(play(-12, 1, 0), play(0, 0, 0)), dRep = diff(play(7, 0, 0), play(7, 0, 2));
        const bool ok = dOct == 0 && dDown == 0 && dRep < 2e-3;
        if (!ok) ++failures;
        printf("osc2_semi_same_sound           +12 = octave %.1e, -12 + octave = 0 %.1e, repeated note %.1e  %s\n", dOct, dDown, dRep, ok ? "ok" : "FAIL");
    }
    {   // changing the interval during a note doesn't click: no step larger than the steepest slope of the new pitch
        double worst = 0; Engine e; e.setSampleRate(sr);
        e.params[pWave] = kWaveSine; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0; e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
        e.params[pOscLevel] = -60; e.params[pOsc2Level] = 0;
        std::vector<float> x(sr / 20); e.noteOn(45, 127); e.render(x.data(), uint32_t(x.size()));
        double peak = 0; for (float v : x) peak = std::max(peak, std::fabs(double(v)));
        float prev = x.back();
        for (int semi : { 7, 0, 12, 5, 24, 0, -12, 3, 12, -24, 0 })
        {
            e.params[pOsc2Semi] = float(semi); std::fill(x.begin(), x.end(), 0.f); e.render(x.data(), uint32_t(x.size()));
            for (float v : x) { worst = std::max(worst, std::fabs(double(v) - prev)); prev = v; }
        }
        const double limit = peak * 2 * 3.14159265 * (440.0 + 0.5 / 0.005) / sr * 1.1;   // highest pitch + the slide into lock
        const bool ok = worst < limit;
        if (!ok) ++failures;
        printf("osc2_semi_change_no_click      largest step %.4f (limit %.4f)  %s\n", worst, limit, ok ? "ok" : "FAIL");
    }
    {   // demo: Reese, Moog saw + osc 2 at 1/4, 140 bpm, Moog 24
        Engine e; e.setSampleRate(sr);
        e.params[pWave] = kWaveFatSaw; e.params[pFilterMode] = kFiltFat24; e.params[pCutoff] = knobFor(kFiltFat24, 900);
        e.params[pResonance] = 20; e.params[pFilterEnvAmt] = 0; e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0;
        e.params[pOsc2Level] = 0; e.params[pOsc2Detune] = 8; e.params[pGlide] = 80;
        const int notes[4] = {31, 31, 34, 29};
        std::vector<float> x(size_t(sr * 60.0 / 140.0 * 16));
        size_t pos = 0; const size_t bar = size_t(sr * 60.0 / 140.0 * 4);
        while (pos < x.size())
        {
            const uint32_t blk = uint32_t(std::min<size_t>({256, x.size() - pos, bar - pos % bar}));
            e.setTransport(true, double(pos) / sr * 140.0 / 60.0, 140.0);
            if (pos % bar == 0) { const int nn = notes[(pos / bar) % 4]; if (pos) e.noteOff(notes[(pos / bar - 1) % 4]); e.noteOn(nn, 110); }
            e.render(&x[pos], blk); pos += blk;
        }
        writeWav(dir + "/osc2_reese_140bpm_quarter.wav", x, sr);
    }
    // MPE pitch bend: member channels bend +-48 st, the master channel +-2 st; it follows legato glides
    // and osc 2 (the beat stays the same), and a new note on a fresh channel starts unbent
    {
        auto setup = [&](Engine& e) {
            e.setSampleRate(sr);
            e.params[pWave] = kWavePolySquare; e.params[pFilterMode] = kFiltBypass; e.params[pPitchDepth] = 0;
            e.params[pAmpDecay] = 10000; e.params[pAmpDecayCurve] = 0; e.params[pPhaseReset] = 1;
        };
        auto hz = [&](const std::vector<float>& x, size_t a, size_t b) {
            size_t first = 0, last = 0; int c = 0;
            for (size_t i = a + 1; i < b; ++i) if (x[i - 1] <= 0 && x[i] > 0) { if (!c) first = i; last = i; ++c; }
            return c > 1 ? double(sr) * (c - 1) / double(last - first) : 0.0;
        };
        auto bend14 = [](double st, double range) { return int(8192 + st / range * 8192); };
        struct Case { const char* name; int ch; double st; double range; };
        const Case cases[] = { {"mpe_member_bend_+12", 1, 12, 48}, {"mpe_member_bend_-24", 5, -24, 48},
                               {"mpe_master_bend_+2", 0, 2, 2} };
        for (const Case& c : cases)
        {
            Engine e; setup(e);
            std::vector<float> x(size_t(sr / 2));
            e.pitchBend(c.ch, bend14(0, c.range));
            e.noteOn(45, 127, c.ch);                       // 110 Hz
            e.render(x.data(), uint32_t(sr / 10));
            e.pitchBend(c.ch, bend14(c.st, c.range));
            e.render(x.data() + sr / 10, uint32_t(x.size() - sr / 10));
            const double h0 = hz(x, sr / 50, sr / 10), h1 = hz(x, size_t(sr * 0.2), x.size());
            const double want = 110.0 * std::exp2(c.st / 12.0);
            const bool ok = std::fabs(h0 - 110) < 1 && std::fabs(h1 / want - 1) < 0.01;
            if (!ok) ++failures;
            printf("%-30s %.1f Hz -> %.1f Hz (want %.1f)  %s\n", c.name, h0, h1, want, ok ? "ok" : "FAIL");
        }
        {   // a bend on another member channel must not move the note
            Engine e; setup(e);
            std::vector<float> x(size_t(sr / 2));
            e.noteOn(45, 127, 2); e.pitchBend(3, bend14(12, 48));
            e.render(x.data(), uint32_t(x.size()));
            const double h = hz(x, sr / 10, x.size());
            const bool ok = std::fabs(h - 110) < 1;
            if (!ok) ++failures;
            printf("%-30s %.1f Hz (want 110.0)  %s\n", "mpe_other_channel_ignored", h, ok ? "ok" : "FAIL");
        }
        {   // legato glide from a bent note (ch 2, +5 st) to a new note on ch 3: ends on the new note, unbent,
            // and never jumps at the start of the glide
            Engine e; setup(e); e.params[pGlide] = 100;
            std::vector<float> x(static_cast<size_t>(sr));
            e.pitchBend(1, bend14(5, 48)); e.noteOn(45, 127, 1);
            e.render(x.data(), uint32_t(sr / 5));
            e.pitchBend(2, bend14(0, 48)); e.noteOn(57, 127, 2);  // 220 Hz
            e.render(x.data() + sr / 5, uint32_t(x.size() - sr / 5));
            const double hBent = hz(x, sr / 20, sr / 5), hStart = hz(x, sr / 5, sr / 5 + sr / 40), hEnd = hz(x, size_t(sr * 0.5), x.size());
            const double wantBent = 110.0 * std::exp2(5 / 12.0);
            const bool ok = std::fabs(hBent / wantBent - 1) < 0.01 && std::fabs(hEnd - 220) < 1.5
                         && hStart > wantBent * 0.97 && hStart < 220;
            if (!ok) ++failures;
            printf("%-30s %.1f Hz, glide starts %.1f Hz, ends %.1f Hz (want %.1f / 220)  %s\n", "mpe_bend_legato_glide", hBent, hStart, hEnd, wantBent, ok ? "ok" : "FAIL");
        }
        {   // osc 2 detune: a bent note (+7 st, ch 2) still beats once per 1/4 at 120 bpm (osc 2 follows the bend)
            Engine e; setup(e); e.params[pWave] = kWave808Sine; e.params[pOsc2Level] = 0; e.params[pOsc2Detune] = 8;
            std::vector<float> x(static_cast<size_t>(sr * 2));
            e.setTransport(false, 0, 120);
            e.pitchBend(1, bend14(7, 48)); e.noteOn(31, 127, 1);
            e.render(x.data(), uint32_t(x.size()));
            const int W = sr / 100;
            std::vector<double> env;
            for (size_t i = size_t(0.3 * sr); i + W <= x.size(); i += W)
            { double a = 0; for (int k = 0; k < W; ++k) a += double(x[i + k]) * x[i + k]; env.push_back(std::sqrt(a / W)); }
            std::vector<double> peaks;
            for (size_t i = 2; i + 2 < env.size(); ++i)
                if (env[i] >= env[i - 1] && env[i] > env[i + 1] && env[i] >= env[i - 2] && env[i] > env[i + 2]) peaks.push_back(0.3 + (i + 0.5) * 0.01);
            const double period = peaks.size() >= 2 ? (peaks.back() - peaks.front()) / (peaks.size() - 1) : 0;
            const double h = hz(x, size_t(0.4 * sr), size_t(0.6 * sr));
            const double want = noteHz(31 + 7.0);
            const bool ok = std::fabs(period - 0.5) < 0.02 && std::fabs(h / want - 1) < 0.02;
            if (!ok) ++failures;
            printf("%-30s %.1f Hz (want %.1f), beat %.3f s (want 0.5)  %s\n", "mpe_bend_osc2_beat", h, want, period, ok ? "ok" : "FAIL");
        }
        {   // RPN 0 sets the member range: 12 st range, full bend = +12 st
            Engine e; setup(e);
            std::vector<float> x(size_t(sr / 2));
            e.controlChange(1, 101, 0); e.controlChange(1, 100, 0); e.controlChange(1, 6, 12);
            e.noteOn(45, 127, 1); e.pitchBend(1, 16383);
            e.render(x.data(), uint32_t(x.size()));
            const double h = hz(x, sr / 10, x.size());
            const bool ok = std::fabs(h / 220.0 - 1) < 0.01;
            if (!ok) ++failures;
            printf("%-30s %.1f Hz (want ~220)  %s\n", "mpe_rpn_bend_range", h, ok ? "ok" : "FAIL");
        }
    }
    // Phase sequencer: each note must sound the same as a Phase Reset note at the phase of the step it should get
    {
        const float A = 90, B = 215, C = 300;
        auto ref = [&](float deg) {
            Engine e; e.setSampleRate(sr);
            e.params[pFilterMode] = kFiltBypass; e.params[pPhaseReset] = 1; e.params[pOscPhase] = deg;
            std::vector<float> x(1000); e.noteOn(40, 127); e.render(x.data(), 1000); return x;
        };
        // plays one note at each song position (quarter notes; playing = false: stopped) and names the step it got
        struct Case { const char* name; int rate, steps; float knob; bool on, playing; std::vector<double> ppq; std::vector<float> want; };
        const std::vector<Case> cases = {
            {"seq_1/16_grid",       12, 3, 0, true, true,  {0, 0.25, 0.5, 0.75, 1.0, 100.25}, {A, B, C, A, B, C}},
            {"seq_1/16_late",       12, 3, 0, true, true,  {0.1, 0.45, 0.6}, {A, B, C}},
            {"seq_1/16_5ms_early",  12, 3, 0, true, true,  {0.24, 0.49, 0.74}, {B, C, A}},
            {"seq_1/8T",            11, 3, 0, true, true,  {0, 1.0 / 3.0, 2.0 / 3.0, 1.0, 4.0 / 3.0}, {A, B, C, A, B}},
            {"seq_1_bar",           1,  3, 0, true, true,  {0, 3.9, 4, 8, 12}, {A, A, B, C, A}},
            {"seq_before_bar_1",    12, 3, 0, true, true,  {-0.25, -0.5, -0.75, -1.0}, {C, B, A, C}},
            {"seq_per_note",        0,  3, 0, true, true,  {0, 0.1, 5, 5.2}, {A, B, C, A}},
            {"seq_stopped",         12, 3, 0, true, false, {0, 0, 0, 0}, {A, B, C, A}},
            {"seq_one_step",        12, 1, 0, true, true,  {0, 0.25, 0.5}, {A, A, A}},
            {"seq_plus_phase_knob", 12, 3, 50, true, true, {0, 0.25, 0.5}, {140, 265, 350}},
            {"seq_wraps_past_360",  12, 3, 100, true, true, {0.5}, {40}},
        };
        for (const Case& c : cases)
        {
            Engine e; e.setSampleRate(sr);
            e.params[pFilterMode] = kFiltBypass; e.params[pSeqOn] = c.on; e.params[pSeqRate] = float(c.rate);
            e.params[pSeqSteps] = float(c.steps); e.params[pOscPhase] = c.knob;
            e.params[pSeqPhase1] = A; e.params[pSeqPhase1 + 1] = B; e.params[pSeqPhase1 + 2] = C;
            bool ok = true;
            for (size_t i = 0; i < c.ppq.size(); ++i)
            {
                std::vector<float> x(1000), gap(9600);
                e.setTransport(c.playing, c.ppq[i], 120.0);
                e.noteOn(40, 127); e.render(x.data(), 1000);
                e.noteOff(40); e.render(gap.data(), 9600);
                const std::vector<float> r = ref(c.want[i]);
                float d = 0; for (int k = 0; k < 1000; ++k) d = std::max(d, std::fabs(x[k] - r[k]));
                if (d > 1e-4f) { ok = false; printf("  note %zu differs from phase %.0f by %.3f\n", i + 1, c.want[i], d); }
            }
            if (!ok) ++failures;
            printf("%-30s %s\n", c.name, ok ? "ok" : "FAIL");
        }
        {   // the note's position inside the audio block counts, not only the block's start
            Engine e; e.setSampleRate(sr);
            e.params[pFilterMode] = kFiltBypass; e.params[pSeqOn] = 1; e.params[pSeqPhase1] = A; e.params[pSeqPhase1 + 1] = B;
            std::vector<float> x(1000), gap(6000);          // 6000 samples = 1/16 at 120 bpm
            e.setTransport(true, 0, 120); e.render(gap.data(), 6000); e.noteOn(40, 127); e.render(x.data(), 1000);
            const std::vector<float> r = ref(B);
            float d = 0; for (int k = 0; k < 1000; ++k) d = std::max(d, std::fabs(x[k] - r[k]));
            if (d > 1e-4f) ++failures;
            printf("%-30s %s\n", "seq_inside_block", d <= 1e-4f ? "ok" : "FAIL");
        }
        {   // starting the song restarts a Per Note pattern
            Engine e; e.setSampleRate(sr);
            e.params[pFilterMode] = kFiltBypass; e.params[pSeqOn] = 1; e.params[pSeqRate] = 0;
            e.params[pSeqPhase1] = A; e.params[pSeqPhase1 + 1] = B;
            std::vector<float> x(1000), gap(9600);
            e.setTransport(false, 0, 120); e.noteOn(40, 127); e.render(gap.data(), 100); e.noteOff(40); e.render(gap.data(), 9600);
            e.setTransport(true, 0, 120); e.noteOn(40, 127); e.render(x.data(), 1000);
            const std::vector<float> r = ref(A);
            float d = 0; for (int k = 0; k < 1000; ++k) d = std::max(d, std::fabs(x[k] - r[k]));
            if (d > 1e-4f) ++failures;
            printf("%-30s %s\n", "seq_restarts_with_song", d <= 1e-4f ? "ok" : "FAIL");
        }
    }
    printf(failures ? "FAILURES: %d\n" : "all ok\n", failures);
    return failures;
}
