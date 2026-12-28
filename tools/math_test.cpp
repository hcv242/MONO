// SPDX-License-Identifier: GPL-3.0-only
// Checks plugins/MONO/MonoMath.hpp against the C library over the ranges the audio code uses.
#include "../plugins/MONO/MonoMath.hpp"
#include <cmath>
#include <cstdio>
static int bad = 0;
template <class F, class G> static void check(const char* name, F f, G g, double lo, double hi, bool relative)
{
    double worst = 0;
    for (int i = 0; i <= 1000000; ++i)
    {
        const double x = lo + (hi - lo) * i / 1000000.0, a = f(x), b = g(x);
        double e = std::fabs(a - b);
        if (relative && b != 0) e /= std::fabs(b);
        if (!(e <= worst)) worst = e;
    }
    const bool ok = worst < 2e-13;
    if (!ok) bad = 1;
    std::printf("%-6s %8g .. %-8g worst error %.1e  %s\n", name, lo, hi, worst, ok ? "ok" : "FAIL");
}
int main()
{
    check("floor", [](double x) { return mm_own::floor(x); }, [](double x) { return std::floor(x); }, -3, 3, false);
    check("exp2", [](double x) { return mm_own::exp2(x); }, [](double x) { return std::exp2(x); }, -40, 40, true);
    check("exp", [](double x) { return mm_own::exp(x); }, [](double x) { return std::exp(x); }, -100, 60, true);
    check("log", [](double x) { return mm_own::log(x); }, [](double x) { return std::log(x); }, 1e-6, 1e5, false);
    check("pow", [](double x) { return mm_own::pow(x, -0.97); }, [](double x) { return std::pow(x, -0.97); }, 1e-3, 100, true);
    check("tan", [](double x) { return mm_own::tan(x); }, [](double x) { return std::tan(x); }, 0, 1.45, true);
    check("tanh", [](double x) { return mm_own::tanh(x); }, [](double x) { return std::tanh(x); }, -25, 25, true);
    check("tanh", [](double x) { return mm_own::tanh(x); }, [](double x) { return std::tanh(x); }, -0.5, 0.5, true);
    check("sin", [](double x) { return mm_own::sin(x); }, [](double x) { return std::sin(x); }, -200, 200, false);
    return bad;
}
