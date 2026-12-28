// SPDX-License-Identifier: GPL-3.0-only
// MONO - inline exp / log / pow / tan / tanh / sin / floor for the audio code.
// The filters call these for every oversampled sample, and the C library's versions are several times slower on
// Windows (MinGW) than on macOS and Linux. So Windows gets its own (namespace mm_own, accurate to about 1e-14, far
// below what 32-bit audio can hold; tools/math_test.cpp checks them), and the others keep the C library's.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace mm_own {

static inline double floor(double x)              // |x| < 2^63
{
    const double i = double(int64_t(x));
    return i > x ? i - 1.0 : i;
}

static inline double exp2(double x)
{
    x = x < -1000.0 ? -1000.0 : (x > 1000.0 ? 1000.0 : x);
    const int i = int(x + (x < 0.0 ? -0.5 : 0.5));
    const double f = (x - i) * 0.69314718055994530942;          // |f| <= 0.347
    // Taylor series of e^f to f^12, evaluated in pairs (Estrin) so the CPU can overlap the steps
    const double f2 = f * f, f4 = f2 * f2, f8 = f4 * f4;
    const double p = (1.0 + f) + f2 * (0.5 + f * (1.0 / 6.0))
                   + f4 * ((1.0 / 24.0 + f * (1.0 / 120.0)) + f2 * (1.0 / 720.0 + f * (1.0 / 5040.0)))
                   + f8 * ((1.0 / 40320.0 + f * (1.0 / 362880.0)) + f2 * (1.0 / 3628800.0 + f * (1.0 / 39916800.0)) + f4 * (1.0 / 479001600.0));
    const uint64_t bits = uint64_t(1023 + i) << 52;             // 2^i
    double s;
    std::memcpy(&s, &bits, sizeof(s));
    return p * s;
}
static inline double exp(double x) { return exp2(x * 1.4426950408889634074); }
static inline float exp(float x) { return float(exp(double(x))); }   // float in, float out, as std::exp

static inline double log(double x)                // x > 0, normal
{
    uint64_t bits;
    std::memcpy(&bits, &x, sizeof(bits));
    int e = int((bits >> 52) & 0x7FF) - 1023;
    bits = (bits & 0x000FFFFFFFFFFFFFull) | 0x3FF0000000000000ull;
    double m;
    std::memcpy(&m, &bits, sizeof(m));                          // 1 .. 2
    if (m > 1.4142135623730951) { m *= 0.5; ++e; }
    const double s = (m - 1.0) / (m + 1.0), t = s * s;          // |s| <= 0.172; ln m = 2 atanh s
    double p = 1.0 / 19.0;
    p = p * t + 1.0 / 17.0;
    p = p * t + 1.0 / 15.0;
    p = p * t + 1.0 / 13.0;
    p = p * t + 1.0 / 11.0;
    p = p * t + 1.0 / 9.0;
    p = p * t + 1.0 / 7.0;
    p = p * t + 1.0 / 5.0;
    p = p * t + 1.0 / 3.0;
    p = p * t + 1.0;
    return 2.0 * s * p + e * 0.69314718055994530942;
}
static inline double log2(double x) { return log(x) * 1.4426950408889634074; }
static inline double pow(double a, double b) { return a > 0.0 ? exp(b * log(a)) : 0.0; }   // a >= 0, b > 0 when a = 0

static inline double tan(double x)                // 0 <= x < pi / 2
{
    const bool high = x > 0.78539816339744830962;
    if (high) x = 1.57079632679489661923 - x;
    const double t = x * x;
    double s = -1.0 / 1307674368000.0;                          // sin and cos by Taylor series on 0 .. pi / 4
    s = s * t + 1.0 / 6227020800.0;
    s = s * t - 1.0 / 39916800.0;
    s = s * t + 1.0 / 362880.0;
    s = s * t - 1.0 / 5040.0;
    s = s * t + 1.0 / 120.0;
    s = s * t - 1.0 / 6.0;
    s = (s * t + 1.0) * x;
    double c = 1.0 / 20922789888000.0;
    c = c * t - 1.0 / 87178291200.0;
    c = c * t + 1.0 / 479001600.0;
    c = c * t - 1.0 / 3628800.0;
    c = c * t + 1.0 / 40320.0;
    c = c * t - 1.0 / 720.0;
    c = c * t + 1.0 / 24.0;
    c = c * t - 0.5;
    c = c * t + 1.0;
    return high ? c / s : s / c;
}

static inline double tanh(double x)
{
    const double t = x * x;
    if (t < 0.1225)                                             // |x| < 0.35: continued fraction, exact near 0
        return x * (135135.0 + t * (17325.0 + t * (378.0 + t))) / (135135.0 + t * (62370.0 + t * (3150.0 + t * 28.0)));
    if (x > 20.0) return 1.0;
    if (x < -20.0) return -1.0;
    const double e = exp(2.0 * x);
    return (e - 1.0) / (e + 1.0);
}

static inline double sin(double x)                // |x| up to a few thousand
{
    const double q = x * 0.31830988618379067154;
    const int n = int(q + (q < 0.0 ? -0.5 : 0.5));
    const double r = x - n * 3.14159265358979323846, t = r * r; // |r| <= pi / 2
    double s = 1.0 / 51090942171709440000.0;
    s = s * t - 1.0 / 121645100408832000.0;
    s = s * t + 1.0 / 355687428096000.0;
    s = s * t - 1.0 / 1307674368000.0;
    s = s * t + 1.0 / 6227020800.0;
    s = s * t - 1.0 / 39916800.0;
    s = s * t + 1.0 / 362880.0;
    s = s * t - 1.0 / 5040.0;
    s = s * t + 1.0 / 120.0;
    s = s * t - 1.0 / 6.0;
    s = (s * t + 1.0) * r;
    return (n & 1) ? -s : s;
}

} // namespace mm_own

#if defined(_WIN32)
namespace mm = mm_own;
#else
namespace mm {
using std::floor; using std::exp2; using std::exp; using std::log; using std::log2;
using std::pow; using std::tan; using std::tanh; using std::sin;
}
#endif
