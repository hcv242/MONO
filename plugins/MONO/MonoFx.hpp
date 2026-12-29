// SPDX-License-Identifier: GPL-3.0-only
// MONO - the filters that aren't models of a synthesizer's: flanger, phaser, comb, vowel, notch, peak, ring modulator, bitcrusher and
// disperser. Written for MONO. They have the same knobs as the others: CUTOFF is the frequency they work at, RES how strong they are.
#pragma once
#include "MonoMath.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

enum FxFilter { kFxFlangerP = 0, kFxFlangerN, kFxPhaser4, kFxPhaser8, kFxCombP, kFxCombN, kFxVowelLow, kFxVowelHigh,
                kFxNotch, kFxPeak, kFxRing, kFxCrush, kFxDisperser, kFxCount };
static const char* const kFxNames[kFxCount] = { "Flanger +", "Flanger -", "Phaser 4", "Phaser 8", "Comb +", "Comb -", "Vowel Low", "Vowel High",
                                                "Notch", "Peak", "Ring Mod", "Bitcrush", "Disperser" };

struct FxFilters {
    static constexpr double kPi = 3.14159265358979323846, kMinHz = 20.0;       // 20 Hz = the longest delay
    static constexpr int kStages = 16, kFormants = 4;

    // room for the longest delay; called when nothing plays
    void setSampleRate(double sr)
    {
        size_t n = 1; while (n < size_t(sr / kMinHz) + 8) n <<= 1;
        if (line.size() != n) line.assign(n, 0.0f);
        reset();
    }
    void reset()                                  // what is in the line from before isn't read again: see tap()
    {
        pos = 0; filled = 0; damp = 0; for (double& v : s) v = 0; phase = 0; held = 0; count = 1; sub = 0; vowelIn = 0; lastFc = -1;
    }

    double process(double x, int type, double fc, double res, double sr)
    {
        res = std::clamp(res, 0.0, 1.0); fc = std::clamp(fc, kMinHz, std::min(20000.0, sr * 0.45));
        x = 2.0 * mm::tanh(0.5 * x);              // DRIVE pushes into this
        switch (type)
        {
        case kFxFlangerP: case kFxFlangerN:       // the first peak of + is at CUTOFF, and the first notch of -
        {
            const double fb = 0.9 * res, sign = type == kFxFlangerP ? 1.0 : -1.0;
            const double w = tap(sr / fc);
            push(x + sign * fb * sat(w));
            return (x + sign * w) * 0.7 * (1.0 - 0.45 * res);
        }
        case kFxCombP: case kFxCombN:             // a tuned resonance: CUTOFF is its pitch. - has the odd harmonics only
        {
            const double fb = 0.5 + 0.47 * res;
            const bool neg = type == kFxCombN;
            // the damping's delay is taken off the line's, so that it stays in tune
            const double g = 1.0 - mm::exp(-2.0 * kPi * std::min(9000.0, sr * 0.2) / sr), late = (1.0 - g) / g;
            const double w = tap(std::max(2.0, sr / (neg ? 2.0 * fc : fc) - late));
            damp += g * (w - damp);
            const double y = x + (neg ? -fb : fb) * sat(damp);
            push(y);
            return y * mm::pow(1.0 - fb * fb, 0.38);
        }
        case kFxPhaser4: case kFxPhaser8:         // first-order all passes, the feedback solved without a delay
        {
            const int n = type == kFxPhaser4 ? 4 : 8;
            const double t = coef(fc, sr), G = t / (1.0 + t), a = 2.0 * G - 1.0, b = 2.0 * (1.0 - G), k = 0.88 * res;
            double A = 1.0, S = 0.0;
            for (int i = 0; i < n; ++i) { S = a * S + b * s[i]; A *= a; }
            const double u = sat((x + k * S) / (1.0 - k * A));
            double y = u;
            for (int i = 0; i < n; ++i) { const double v = G * (y - s[i]), lp = v + s[i]; s[i] = lp + v; y = 2.0 * lp - y; }
            return (u + y) * 0.6 * (1.0 - 0.4 * res);
        }
        case kFxVowelLow: case kFxVowelHigh: return vowel(x, type == kFxVowelHigh, fc, res, sr);
        case kFxNotch: case kFxPeak:
        {
            const double gdb = 6.0 + 24.0 * res, A = type == kFxPeak ? mm::exp(gdb / 40.0 * 2.302585092994046) : 1.0;
            const double k = type == kFxPeak ? 1.0 / ((1.0 + 3.0 * res) * A) : 2.0 - 1.7 * res;     // a stronger peak and a higher notch are narrower
            const double bp = band(x, 0, coef(fc, sr), k);
            return type == kFxNotch ? x - k * bp : (x + k * (A * A - 1.0) * bp) * (1.0 - 0.6 * res);
        }
        case kFxRing:                             // from tremolo (at low CUTOFF) and side bands beside the sound to the side bands alone
        {
            phase += fc / sr; phase -= mm::floor(phase);
            return x * (0.5 * (1.0 - res) + (0.5 + 0.7 * res) * mm::sin(2.0 * kPi * phase)) * 1.3;
        }
        case kFxCrush:                            // CUTOFF: half the new sample rate. RES: 14 bits down to 2
        {
            count += 2.0 * fc / sr;
            if (count >= 1.0)
            {
                count -= mm::floor(count);
                const double q = mm::exp2(13.0 - 12.0 * mm::pow(res, 0.6));
                held = mm::floor(x * q + 0.5) / q;
            }
            return held;
        }
        case kFxDisperser:                        // sixteen all passes turn a click into a sweep around CUTOFF; the spectrum stays
        {
            const double t = coef(fc, sr), k = 2.0 - 1.6 * res;
            for (int i = 0; i < kStages; ++i) x -= 2.0 * k * band(x, 2 * i, t, k);
            return x;
        }
        default: return x;
        }
    }

private:
    std::vector<float> line;
    size_t pos = 0, filled = 0;
    double damp = 0, s[2 * kStages] = {}, phase = 0, held = 0, count = 1, sub = 0;
    double lastFc = -1, lastSr = 0, lastCoef = 0;
    int vowelIn = 0;
    double vG[kFormants] = {}, vK[kFormants] = {}, vA[kFormants] = {};

    static double sat(double x) { return 3.0 * mm::tanh(x * (1.0 / 3.0)); }
    double coef(double fc, double sr)
    {
        if (fc != lastFc || sr != lastSr) { lastFc = fc; lastSr = sr; lastCoef = mm::tan(kPi * fc / sr); }
        return lastCoef;
    }
    // band pass (state variable, trapezoidal) with the states s[i], s[i + 1]; k = 1 / Q, the peak is 1 / k
    double band(double x, int i, double g, double k)
    {
        const double v1 = (s[i] + g * (x - s[i + 1])) / (1.0 + g * (g + k)), v2 = s[i + 1] + g * v1;
        s[i] = 2.0 * v1 - s[i]; s[i + 1] = 2.0 * v2 - s[i + 1];
        return v1;
    }
    void push(double x) { if (line.empty()) return; line[pos] = float(x); pos = (pos + 1) & (line.size() - 1); if (filled < line.size()) ++filled; }
    double at(size_t back) const { return back <= filled ? line[(pos - back) & (line.size() - 1)] : 0.0; }
    // d samples back (2 or more), four-point Hermite
    double tap(double d) const
    {
        if (line.empty()) return 0.0;
        d = std::clamp(d, 2.0, double(line.size() - 4));
        const size_t i = size_t(d); const double f = d - double(i);
        const double a = at(i - 1), b = at(i), c = at(i + 1), e = at(i + 2);
        const double c1 = 0.5 * (c - a), c2 = a - 2.5 * b + 2.0 * c - 0.5 * e, c3 = 0.5 * (e - a) + 1.5 * (b - c);
        return ((c3 * f + c2) * f + c1) * f + b;
    }

    // U O A E I along CUTOFF, from 80 Hz to 5 kHz. RES: from a hint to a clear vowel. The formants of a bass and a soprano voice (Csound manual, appendix)
    double vowel(double x, bool high, double fc, double res, double sr)
    {
        static const double F[2][5][kFormants] = {
            { { 350, 600, 2400, 2675 }, { 400, 750, 2400, 2600 }, { 600, 1040, 2250, 2450 }, { 400, 1620, 2400, 2800 }, { 250, 1750, 2600, 3050 } },
            { { 325, 700, 2700, 3800 }, { 450, 800, 2830, 3800 }, { 800, 1150, 2900, 3900 }, { 350, 2000, 2800, 3600 }, { 270, 2140, 2950, 3900 } } };
        static const double D[2][5][kFormants] = {
            { { 0, -20, -32, -28 }, { 0, -11, -21, -20 }, { 0, -7, -9, -9 }, { 0, -12, -9, -12 }, { 0, -30, -16, -22 } },
            { { 0, -16, -35, -40 }, { 0, -11, -22, -22 }, { 0, -6, -32, -20 }, { 0, -20, -15, -40 }, { 0, -12, -26, -26 } } };
        static const double W[2][kFormants] = { { 60, 80, 110, 125 }, { 80, 90, 120, 130 } };
        if (vowelIn-- <= 0)                       // 32 samples at four times the rate: 0.17 ms
        {
            vowelIn = 31;
            const double p = std::clamp(mm::log2(fc / 80.0) / 6.0, 0.0, 1.0) * 4.0;
            const int i = std::min(3, int(p)); const double f = p - i, wide = 5.0 - 4.2 * res;
            for (int q = 0; q < kFormants; ++q)
            {
                const double hz = F[high][i][q] * mm::pow(F[high][i + 1][q] / F[high][i][q], f), db = D[high][i][q] + (D[high][i + 1][q] - D[high][i][q]) * f;
                vG[q] = mm::tan(kPi * hz / sr); vK[q] = std::min(1.5, W[high][q] * wide / hz);
                vA[q] = mm::exp(0.48 * db * 0.11512925464970229) * vK[q] * (q & 1 ? -1.0 : 1.0);      // softer differences than a voice's: a synth is brighter
            }
            subG = 1.0 - mm::exp(-2.0 * kPi * 160.0 / sr);
        }
        double y = 0;
        for (int q = 0; q < kFormants; ++q) y += vA[q] * band(x, 2 * q, vG[q], vK[q]);
        sub += subG * (x - sub);                  // some of the bass stays
        return 1.9 * (1.0 + 0.7 * res) * y + 0.6 * sub;
    }
    double subG = 0;
};
