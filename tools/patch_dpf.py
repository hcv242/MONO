#!/usr/bin/env python3
"""Adds an optional non-linear knob taper (log / power) to DPF's ParameterRanges.
Default taper is linear, so plugins that don't use it behave exactly as before.
Usage: python3 patch_dpf.py path/to/DPF"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "distrho" / "DistrhoDetails.hpp"
s = p.read_text()
if "MONO_TAPER_PATCH" in s:
    print("already patched"); sys.exit(0)

s = s.replace("""    float max;

   /**
      Default constructor, using 0.0 as default, 0.0 as minimum, 1.0 as maximum.
    */
    constexpr ParameterRanges() noexcept
        : def(0.0f),
          min(0.0f),
          max(1.0f) {}""", """    float max;

    // MONO_TAPER_PATCH: 0 = linear, 1 = logarithmic (min must be > 0), >1 = power curve exponent,
    //                    <0 = amplitude (value in dB, knob linear in gain: half way = -6 dB)
    float taper;

   /**
      Default constructor, using 0.0 as default, 0.0 as minimum, 1.0 as maximum.
    */
    constexpr ParameterRanges() noexcept
        : def(0.0f),
          min(0.0f),
          max(1.0f),
          taper(0.0f) {}""", 1)
s = s.replace("""        : def(df),
          min(mn),
          max(mx) {}""", """        : def(df),
          min(mn),
          max(mx),
          taper(0.0f) {}""", 1)

start = s.index("   /**\n      Get a value normalized to 0.0<->1.0.\n")
end = s.index("};", s.index("double getUnnormalizedValue(const double value)"))
new = r'''   // MONO_TAPER_PATCH helpers
    double toNorm(const double value) const noexcept
    {
        double n;
        if (taper < 0.0f)
        {
            const double gmn = std::pow(10.0, min / 20.0), gmx = std::pow(10.0, max / 20.0);
            n = (std::pow(10.0, value / 20.0) - gmn) / (gmx - gmn);
        }
        else if (taper == 1.0f && min > 0.0f)
            n = std::log(value / min) / std::log(static_cast<double>(max) / min);
        else
            n = (value - min) / (max - min);
        if (n <= 0.0) return 0.0;
        if (n >= 1.0) return 1.0;
        if (taper > 1.0f)
            n = std::pow(n, 1.0 / taper);
        return n;
    }

    double fromNorm(double n) const noexcept
    {
        if (n <= 0.0) return min;
        if (n >= 1.0) return max;
        if (taper < 0.0f)
        {
            const double gmn = std::pow(10.0, min / 20.0), gmx = std::pow(10.0, max / 20.0);
            return 20.0 * std::log10(gmn + n * (gmx - gmn));
        }
        if (taper == 1.0f && min > 0.0f)
            return min * std::pow(static_cast<double>(max) / min, n);
        if (taper > 1.0f)
            n = std::pow(n, static_cast<double>(taper));
        return n * (max - min) + min;
    }

    float getNormalizedValue(const float value) const noexcept { return static_cast<float>(toNorm(value)); }
    double getNormalizedValue(const double& value) const noexcept { return toNorm(value); }
    float getFixedAndNormalizedValue(const float value) const noexcept { return static_cast<float>(toNorm(value)); }
    double getFixedAndNormalizedValue(const double value) const noexcept { return toNorm(value); }
    float getUnnormalizedValue(const float value) const noexcept { return static_cast<float>(fromNorm(value)); }
    double getUnnormalizedValue(const double value) const noexcept { return fromNorm(value); }
'''
s = s[:start] + new + s[end:]
if "#include <cmath>" not in s:
    s = s.replace('#include "DistrhoUtils.hpp"', '#include "DistrhoUtils.hpp"\n#include <cmath>', 1)
p.write_text(s)
print("patched", p)
