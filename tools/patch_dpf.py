#!/usr/bin/env python3
"""Adds an optional non-linear knob taper (log / power) to DPF's ParameterRanges.
Default taper is linear, so plugins that don't use it behave exactly as before.
Also maps MIDI program change to the plugin's programs in the VST3 wrapper (MONO_PROGRAM_PATCH below).
Both patches are idempotent.
Usage: python3 patch_dpf.py path/to/DPF"""
import sys, pathlib

# ---- MONO_PROGRAM_PATCH (VST3): MIDI program change -> the plugin's program (preset slot)
# DPF's VST3 wrapper does not map program change (IMidiMapping kCtrlProgramChange = 130) and ignores the
# program parameter when it arrives in process(). Map it, load the program on the audio thread and report the
# new parameter values to the host. The program parameter is also made visible so hosts list it.
v = pathlib.Path(sys.argv[1]) / "distrho" / "src" / "DistrhoPluginVST3.cpp"
t = v.read_text()
if "MONO_PROGRAM_PATCH" in t:
    print("programs: already patched")
else:
    def rep(old, new):
        global t
        if t.count(old) != 1:
            sys.exit("patch_dpf: DPF changed, can't find: " + old.strip().splitlines()[0])
        t = t.replace(old, new, 1)
    rep("""        DISTRHO_SAFE_ASSERT_INT_RETURN(channel >= 0 && channel < 16, channel, V3_FALSE);
        DISTRHO_SAFE_ASSERT_INT_RETURN(cc >= 0 && cc < 130, cc, V3_FALSE);
""", """        DISTRHO_SAFE_ASSERT_INT_RETURN(channel >= 0 && channel < 16, channel, V3_FALSE);
       #if DISTRHO_PLUGIN_WANT_PROGRAMS
        if (cc == 130) // MONO_PROGRAM_PATCH: kCtrlProgramChange -> current program
        {
            *id = kVst3InternalParameterProgram;
            return V3_TRUE;
        }
       #endif
        DISTRHO_SAFE_ASSERT_INT_RETURN(cc >= 0 && cc < 130, cc, V3_FALSE);
""")
    rep("""               #if DPF_VST3_HAS_INTERNAL_PARAMETERS
                if (rindex < kVst3InternalParameterCount)
                {
""", """               #if DPF_VST3_HAS_INTERNAL_PARAMETERS
                if (rindex < kVst3InternalParameterCount)
                {
                   #if DISTRHO_PLUGIN_WANT_PROGRAMS
                    // MONO_PROGRAM_PATCH: program change from the host (e.g. MIDI program change)
                    if (rindex == kVst3InternalParameterProgram)
                    {
                        const int32_t pcount = v3_cpp_obj(queue)->get_point_count(queue);
                        if (pcount > 0 && v3_cpp_obj(queue)->get_point(queue, pcount - 1, &offset, &normalized) == V3_OK)
                        {
                            const uint32_t program = d_roundToIntPositive(normalized * fProgramCountMinusOne);
                            fCurrentProgram = program;
                            fCachedParameterValues[kVst3InternalParameterProgram] = program;
                            fPlugin.loadProgram(program);
                            for (uint32_t j=0; j<fParameterCount; ++j)
                                if (! fPlugin.isParameterOutputOrTrigger(j))
                                    fParameterValuesChangedDuringProcessing[kVst3InternalParameterBaseCount + j] = true;
                        }
                        continue;
                    }
                   #endif
""")
    rep("""            info->flags = V3_PARAM_CAN_AUTOMATE | V3_PARAM_IS_LIST | V3_PARAM_PROGRAM_CHANGE | V3_PARAM_IS_HIDDEN;""",
        """            info->flags = V3_PARAM_CAN_AUTOMATE | V3_PARAM_IS_LIST | V3_PARAM_PROGRAM_CHANGE; // MONO_PROGRAM_PATCH: visible""")
    # trigger parameters (Save Preset): let the host set them; the wrapper already springs them back to their
    # default after each block and reports that to the host
    rep("""        if (!fPlugin.isParameterOutputOrTrigger(index))
            fPlugin.setParameterValue(index, value);
    }
""", """        if (!fPlugin.isParameterOutput(index)) // MONO_PROGRAM_PATCH: triggers can be set by the host
            fPlugin.setParameterValue(index, value);
    }
""")
    v.write_text(t)
    print("patched", v)

# ---- MONO_ORDER_PATCH (VST3): Max's vst~ looks for a parameter by going through the list from the start, asking for each one's name. DPF
# lists 2080 hidden MIDI controllers before the plugin's own parameters, so every value cost thousands of names. Here the plugin's own come
# first, the last MONO_LISTED_FIRST of them before the others. Their ids stay the same.
# Also: a value is dropped as "no change" when the plugin has it already, not when it was the last one the host sent: a preset
# called inside the plugin changes the values in between.
t = v.read_text()
if "MONO_ORDER_PATCH" in t:
    print("order: already patched")
else:
    def once(old, new, n=1):
        global t
        if t.count(old) != n:
            sys.exit("patch_dpf: DPF changed, can't find: " + old.strip().splitlines()[0])
        t = t.replace(old, new)
    once("""    v3_result getParameterInfo(const int32_t rindex, v3_param_info* const info) const noexcept
    {
        std::memset(info, 0, sizeof(v3_param_info));
        DISTRHO_SAFE_ASSERT_RETURN(rindex >= 0, V3_INVALID_ARG);
""", """    v3_result getParameterInfo(const int32_t listed, v3_param_info* const info) const noexcept
    {
        std::memset(info, 0, sizeof(v3_param_info));
        DISTRHO_SAFE_ASSERT_RETURN(listed >= 0, V3_INVALID_ARG);

        // MONO_ORDER_PATCH: place in the list -> parameter id
       #ifndef MONO_LISTED_FIRST
        #define MONO_LISTED_FIRST 0
       #endif
        const int32_t own = static_cast<int32_t>(fParameterCount), ahead = MONO_LISTED_FIRST;
        const int32_t rindex = listed >= own ? listed - own
                             : static_cast<int32_t>(kVst3InternalParameterCount) + (listed < ahead ? own - ahead + listed : listed - ahead);
""")
    once("""            if (isHigh == (fCachedParameterValues[kVst3InternalParameterBaseCount + index] > midRange))""",
         """            if (isHigh == (fPlugin.getParameterValue(index) > midRange))""")
    once("""            if (d_roundToInt(fCachedParameterValues[kVst3InternalParameterBaseCount + index]) == ivalue)""",
         """            if (d_roundToInt(fPlugin.getParameterValue(index)) == ivalue)""")
    once("""static_cast<double>(fCachedParameterValues[kVst3InternalParameterBaseCount + index])) - normalized) < 0.0000001)""",
         """static_cast<double>(fPlugin.getParameterValue(index))) - normalized) < 0.0000001)""")
    v.write_text(t)
    print("order: patched", v)

# ---- MONO_COMMAND_PATCH (VST3): every value the host sends reaches the plugin, also one that seems to be no change. Preset Write and
# Preset Load are commands that always read 0: "Preset Write 0", the end of writing the presets, was thrown away as no change, and the knobs
# stayed without effect. And the plugin has to know the last value of each parameter that the host sent (DevicePresets).
t = v.read_text()
if "MONO_COMMAND_PATCH" in t:
    print("commands: already patched")
else:
    for old, new in (("""            if (isHigh == (fPlugin.getParameterValue(index) > midRange))
                return;

""", "            // MONO_COMMAND_PATCH: no value is left out\n"), ("""            if (d_roundToInt(fPlugin.getParameterValue(index)) == ivalue)
                return;

""", ""), ("""        else
        {
            // deal with low resolution of some hosts, which convert double to float internally and lose precision
            if (std::abs(ranges.getNormalizedValue(static_cast<double>(fPlugin.getParameterValue(index))) - normalized) < 0.0000001)
                return;
        }
""", "")):
        if t.count(old) != 1:
            sys.exit("patch_dpf: DPF changed, can't find: " + old.strip().splitlines()[0])
        t = t.replace(old, new)
    v.write_text(t)
    print("commands: patched", v)

# ---- MONO_OUTPUT_PATCH (VST3): a host that asks for an output parameter (SFZ State, the meters) gets its value as it is now, not the one of
# the last report, which a host may not have taken
t = v.read_text()
if "MONO_OUTPUT_PATCH" in t:
    print("outputs: already patched")
else:
    old = "        return _getNormalizedParameterValue(index, fCachedParameterValues[kVst3InternalParameterBaseCount + index]);\n"
    if t.count(old) != 1: sys.exit("patch_dpf: DPF changed, can't find getParameterNormalized")
    v.write_text(t.replace(old, "        if (fPlugin.isParameterOutput(index))      // MONO_OUTPUT_PATCH\n            return _getNormalizedParameterValue(index, fPlugin.getParameterValue(index));\n\n" + old))
    print("outputs: patched", v)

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
