// SPDX-License-Identifier: GPL-3.0-only
// MONO - the SFZ shape: a sampled instrument (an .sfz file and its samples, or one audio file) as the oscillator.
// Loading (MonoSfz.cpp) happens on a thread of its own; the audio thread only reads a finished SfzInstrument.
#pragma once

#include "MonoMath.hpp"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace mono {

struct SfzSample {
    std::vector<float> x;                       // mono
    double rate = 48000;
    int loopStart = -1, loopEnd = -1;           // from the file (WAV smpl chunk), the end is the first sample after the loop
    int root = -1;
};

enum SfzLoop { kSfzLoopFile = -1, kSfzNoLoop = 0, kSfzOneShot, kSfzLoopOn, kSfzLoopSustain };

struct SfzRegion {
    const SfzSample* s = nullptr;
    int loKey = 0, hiKey = 127, loVel = 0, hiVel = 127;
    double center = 60, keytrack = 1, semis = 0;     // semis: tune and transpose
    float gain = 1;
    int offset = 0, end = 0;                    // end: the first sample that isn't played
    int loop = kSfzNoLoop, loopStart = 0, loopEnd = 0;
    int swLast = -1, seqLength = 1, seqPosition = 1;
    float loRand = 0, hiRand = 1;
    int xfin[2][2] = {{0, 0}, {0, 0}}, xfout[2][2] = {{127, 127}, {127, 127}};     // crossfades: by key, by velocity
};

struct SfzInstrument {
    std::vector<std::unique_ptr<SfzSample>> samples;
    std::vector<SfzRegion> regions;
    int swLo = -1, swHi = -1, swDefault = -1;   // key switches
    int wanted = 0;                             // sample files named in the file; samples holds those that could be read
    bool opened = false;                        // the .sfz (or audio) file itself could be read
    bool kept = false, fromCopy = false;        // MONO has its own copy of all files; some of them came from it
};

// a sampled instrument from a path as Max's file dialog gives it. nullptr if stop was set meanwhile
std::unique_ptr<SfzInstrument> loadSfz(const std::string& path, const std::atomic<bool>& stop);

// changes when the file itself is changed; 0 = it isn't there
uint64_t sfzStamp(const std::string& path);

// what the parameter "SFZ State" says: these, or 10 + samples in the file + 1000 * samples that were read (989 at most, each)
// + 1000000 once MONO has a copy of its own
enum SfzState { kSfzNone = 0, kSfzLoading, kSfzNotFound, kSfzEmpty, kSfzLoaded = 10 };
static constexpr int kSfzStateMax = 2000000;

// The path travels in parameters, like the points of the LFOs: two bytes of its UTF-8 in each
static constexpr int kSfzPathParams = 120;
static inline std::string sfzPath(const float* p)
{
    std::string s;
    for (int i = 0; i < kSfzPathParams; ++i)
    {
        const int v = std::clamp(int(p[i] + 0.5f), 0, 65535);
        if (!(v >> 8)) break;
        s += char(v >> 8);
        if (!(v & 255)) break;
        s += char(v & 255);
    }
    return s;
}
static inline void sfzPack(const std::string& s, float* p)
{
    for (size_t i = 0; i < size_t(kSfzPathParams); ++i)
        p[i] = float((2 * i < s.size() ? (unsigned char)(s[2 * i]) << 8 : 0) + (2 * i + 1 < s.size() ? (unsigned char)(s[2 * i + 1]) : 0));
}

// reads between samples: windowed sinc, 12 points
struct SfzSinc {
    static constexpr int kTaps = 12, kSteps = 256;
    float h[kSteps + 1][kTaps];
    SfzSinc()
    {
        const double pi = 3.14159265358979323846;
        for (int i = 0; i <= kSteps; ++i)
        {
            double sum = 0, w[kTaps];
            for (int t = 0; t < kTaps; ++t)
            {
                const double d = t - (kTaps / 2 - 1) - double(i) / kSteps, r = d / (kTaps / 2);
                w[t] = std::fabs(r) >= 1.0 ? 0.0 : (std::fabs(d) < 1e-9 ? 1.0 : std::sin(pi * d) / (pi * d)) * (0.42 + 0.5 * std::cos(pi * r) + 0.08 * std::cos(2 * pi * r));
                sum += w[t];
            }
            for (int t = 0; t < kTaps; ++t) h[i][t] = float(w[t] / sum);
        }
    }
    static const SfzSinc& get() { static const SfzSinc s; return s; }
};

// what one voice plays: the regions its key and velocity chose
struct SfzVoice {
    static constexpr int kLayers = 8;
    struct Layer { const SfzRegion* r; double pos, rate, slack; float gain; bool looped; };
    Layer l[kLayers];
    int count = 0, chosen = 0;                  // still playing; all for this note (the finished ones are behind the others)
    bool started = false;

    void clear() { count = chosen = 0; started = false; }
    static float fade(int v, const int* in, const int* out)
    {
        float g = 1.0f;
        if (v < in[1]) g *= v < in[0] ? 0.0f : std::sqrt(float(v - in[0]) / float(in[1] - in[0]));
        if (v > out[0]) g *= v >= out[1] ? 0.0f : std::sqrt(float(out[1] - v) / float(out[1] - out[0]));
        return g;
    }
    // seq: how many times this key was played before; rnd 0..1; sw: the last key switch
    void choose(const SfzInstrument& in, int note, int vel, unsigned seq, float rnd, int sw)
    {
        clear();
        for (const SfzRegion& r : in.regions)
        {
            if (note < r.loKey || note > r.hiKey || vel < r.loVel || vel > r.hiVel) continue;
            if (r.swLast >= 0 && r.swLast != sw) continue;
            if (int(seq % unsigned(r.seqLength)) != r.seqPosition - 1) continue;
            if (rnd < r.loRand || (rnd >= r.hiRand && r.hiRand < 1.0f)) continue;
            const float g = r.gain * fade(note, r.xfin[0], r.xfout[0]) * fade(vel, r.xfin[1], r.xfout[1]);
            if (g <= 0.0f) continue;
            // cycles of the note -> samples; slack: semitones that the key track leaves out
            const double base = r.s->rate / (440.0 * mm::exp2((r.center - r.semis - 69.0) / 12.0));
            l[count++] = { &r, double(r.offset), base, 1.0 - r.keytrack, g, false };
            if (count == kLayers) break;
        }
        chosen = count;
    }
    void start(double part)                     // where in the samples to begin, 0..1
    {
        started = true;
        for (int i = 0; i < count; ++i) l[i].pos = l[i].r->offset + std::clamp(part, 0.0, 0.9999) * (l[i].r->end - l[i].r->offset);
    }
    void again(double part) { count = chosen; for (int i = 0; i < count; ++i) l[i].looped = false; start(part); }
    // hz: the pitch now; key: the played note, with its glide
    double next(double hz, double key, double osSr, bool released, const SfzSinc& sinc)
    {
        double sum = 0.0;
        for (int i = 0; i < count; )
        {
            Layer& a = l[i]; const SfzRegion& r = *a.r;
            const bool loop = r.loop == kSfzLoopOn || (r.loop == kSfzLoopSustain && !released);
            const double len = r.loopEnd - r.loopStart;
            if (loop && a.pos >= r.loopEnd) { a.pos = r.loopStart + std::fmod(a.pos - r.loopStart, len); a.looped = true; }
            if (a.pos >= r.end) { std::swap(l[i], l[--count]); continue; }
            const int at = int(a.pos), first = at - (SfzSinc::kTaps / 2 - 1), n = int(r.s->x.size());
            const double f = (a.pos - at) * SfzSinc::kSteps; const int k = int(f); const float m = float(f - k);
            const float* const h0 = sinc.h[k]; const float* const h1 = sinc.h[k + 1]; const float* const x = r.s->x.data();
            float y = 0.0f;
            if (first >= (a.looped ? r.loopStart : 0) && first + SfzSinc::kTaps <= (loop ? r.loopEnd : n))
                for (int t = 0; t < SfzSinc::kTaps; ++t) y += x[first + t] * (h0[t] + (h1[t] - h0[t]) * m);
            else
                for (int t = 0; t < SfzSinc::kTaps; ++t)
                {
                    int q = first + t;
                    if (loop && q >= r.loopEnd) q = r.loopStart + (q - r.loopStart) % int(len);
                    else if (a.looped && q < r.loopStart) q += int(len);
                    if (q >= 0 && q < n) y += x[q] * (h0[t] + (h1[t] - h0[t]) * m);
                }
            sum += double(y) * a.gain;
            a.pos += std::min(64.0, a.rate / osSr * hz * (a.slack == 0.0 ? 1.0 : mm::exp2(-a.slack * (key - r.center) / 12.0)));
            ++i;
        }
        return sum;
    }
};

} // namespace mono
