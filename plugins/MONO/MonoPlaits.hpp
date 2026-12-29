// SPDX-License-Identifier: GPL-3.0-only
// MONO - the 24 synthesis models of Emilie Gillet's Plaits (MIT license, eurorack/) as waves for osc 1 and osc 2.
// The models run as on the module, at its own sample rate and in blocks of 12 samples; a reader turns that into the
// engine's oversampled rate. MONO's envelopes take the place of the module's low pass gate.
#pragma once

#include <memory>

namespace mono {

static constexpr int kPlaitsCount = 24;
static const char* const kPlaitsNames[kPlaitsCount] = {      // the module's order (firmware 1.2)
    "P VA + Filter", "P Phase Dist", "P 6-Op FM 1", "P 6-Op FM 2", "P 6-Op FM 3", "P Terrain", "P Strings", "P Chiptune",
    "P Pair VA", "P Waveshaper", "P 2-Op FM", "P Formant", "P Additive", "P Wavetable", "P Chords", "P Speech",
    "P Swarm", "P Noise", "P Particles", "P String", "P Modal", "P Kick", "P Snare", "P Hi-Hat"
};

struct PlaitsParams {
    double hz = 55;                                            // pitch
    float harmonics = 0.5f, timbre = 0.5f, morph = 0.5f;       // 0..1
    float aux = 0;                                             // 0 = the module's OUT, 1 = its AUX
    float accent = 0.8f;                                       // how hard the strings and drums are hit
};

// What a voice plays from: samples at the module's rate and a position in them. A copy keeps sounding for a few
// milliseconds after its oscillator went over to the next note.
struct PlaitsReader {
    static constexpr int kSize = 512, kTaps = 16;              // kSize: a power of 2
    float buf[kSize] = {};
    unsigned written = kTaps / 2;                              // samples made so far (the first few are silence)
    unsigned pos = 0; double frac = 0;                         // the next output sample lies kTaps / 2 after this
    bool unused() const { return written == kTaps / 2; }
    bool needs() const { return int(written - pos) < kTaps + 1; }
    void push(const float* x, int n) { for (int i = 0; i < n; ++i) buf[written++ & (kSize - 1)] = x[i]; }
    float next(double step);                                   // silence once it has run out
};

class PlaitsOsc {
public:
    PlaitsOsc();
    ~PlaitsOsc();
    PlaitsOsc(const PlaitsOsc&) = delete;
    PlaitsOsc& operator=(const PlaitsOsc&) = delete;

    static bool steady(int model);                             // a continuous sound, which can start at any point of its cycle
    static double rate();                                      // the module's sample rate
    void reset();                                              // as after power on
    // a new note starts with the next block. startPhase >= 0: the model starts over, this far into its cycle
    // (0..1), so every note is the same; the struck and stepping models ignore it.
    void trigger(double startPhase) { fTrigger = true; fStart = startPhase; }
    void render(int model, const PlaitsParams& p, PlaitsReader& r);   // adds a block of 12 samples to r

private:
    struct Impl;
    std::unique_ptr<Impl> fImpl;
    int fModel = -1;
    bool fTrigger = true;
    double fStart = -1;
};

} // namespace mono
