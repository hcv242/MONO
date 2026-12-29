// SPDX-License-Identifier: GPL-3.0-only
// MONO - 32 preset slots (framework independent). Every slot starts as the default sound; Save Preset
// overwrites one. Program change 0..31 recalls slot 1..32. The saved slots are kept in the plugin state
// as text, one line per saved slot: "<slot> <symbol>=<value> <symbol>=<value> ...". Values are stored by
// parameter symbol, so a slot saved by an older build still loads after parameters are added.
#pragma once

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include "MonoDSP.hpp"

namespace mono {

struct PresetBank {
    float slots[kPresetCount][kParamCount];
    bool saved[kPresetCount];

    PresetBank() { clear(); }

    void clear()
    {
        for (int s = 0; s < kPresetCount; ++s)
        {
            for (int p = 0; p < kParamCount; ++p) slots[s][p] = kParamInfo[p].def;
            saved[s] = false;
        }
    }

    // copy the sound (every parameter except the preset controls) into slot s (0-based)
    void store(int s, const float* params)
    {
        if (s < 0 || s >= kPresetCount) return;
        for (int p = 0; p < kParamCount; ++p)
            if (isPresetParam(p)) slots[s][p] = params[p];
        saved[s] = true;
    }

    // load slot s (0-based) into params; the preset controls are left as they are
    void recall(int s, float* params) const
    {
        if (s < 0 || s >= kPresetCount) return;
        for (int p = 0; p < kParamCount; ++p)
            if (isPresetParam(p)) params[p] = slots[s][p];
    }

    std::string serialize() const
    {
        std::string out;
        char buf[64];
        for (int s = 0; s < kPresetCount; ++s)
        {
            if (! saved[s]) continue;
            std::snprintf(buf, sizeof(buf), "%d", s + 1);
            out += buf;
            for (int p = 0; p < kParamCount; ++p)
            {
                if (! isPresetParam(p)) continue;
                std::snprintf(buf, sizeof(buf), " %s=%.9g", kParamInfo[p].symbol, slots[s][p]);
                out += buf;
            }
            out += "\n";
        }
        return out;
    }

    void deserialize(const char* text)
    {
        clear();
        if (text == nullptr) return;
        const char* c = text;
        while (*c)
        {
            const char* eol = std::strchr(c, '\n');
            const std::string line(c, eol ? size_t(eol - c) : std::strlen(c));
            c = eol ? eol + 1 : c + line.size();
            const int s = std::atoi(line.c_str()) - 1;
            if (s < 0 || s >= kPresetCount) continue;
            float oldPhase = 0.0f; bool oldReset = false;      // up to 1.9.0 the phase counted from 0, with a switch for starting there
            int oldType = 0;      // versions 1.0.4 and 1.0.5 had LP / BP / HP as a parameter of its own
            size_t pos = line.find(' ');
            while (pos != std::string::npos)
            {
                const size_t next = line.find(' ', pos + 1);
                const std::string tok = line.substr(pos + 1, next == std::string::npos ? std::string::npos : next - pos - 1);
                const size_t eq = tok.find('=');
                if (eq != std::string::npos)
                {
                    std::string sym = tok.substr(0, eq);
                    // up to 1.8.0 the lists of the filters and of the destinations had another order, and other names here
                    int (*change)(int) = nullptr;
                    if (sym == "filter_mode" || sym == "f2_mode") { change = newFilter; sym = sym == "f2_mode" ? "f2_model" : "filter_model"; }
                    else if (sym == "menv_dst" || (sym.size() == 8 && sym.compare(0, 3, "mod") == 0 && sym.compare(4, 4, "_dst") == 0)) { change = newDest; sym = sym.substr(0, 5) + "to"; }
                    if (sym == "osc_phase") oldPhase = float(std::atof(tok.c_str() + eq + 1));
                    if (sym == "phase_reset") oldReset = std::atof(tok.c_str() + eq + 1) > 0.5;
                    if (sym == "filter_type") oldType = std::max(0, std::min(2, std::atoi(tok.c_str() + eq + 1)));
                    for (int p = 0; p < kParamCount; ++p)
                    {
                        if (! isPresetParam(p) || sym != kParamInfo[p].symbol) continue;
                        float v = float(std::atof(tok.c_str() + eq + 1));
                        if (change) v = float(change(int(v + 0.5f)));
                        v = std::max(kParamInfo[p].min, std::min(kParamInfo[p].max, v));
                        slots[s][p] = v;
                        break;
                    }
                }
                pos = next;
            }
            if (oldType > 0 && slots[s][pFilterMode] >= 1.0f && slots[s][pFilterMode] <= float(kFiltModeCount)) slots[s][pFilterMode] += float(oldType * kFiltModeCount);
            if (oldReset) slots[s][pOscPhase] = std::max(1.0f, std::min(360.0f, float(int(oldPhase + 1.5f))));
            saved[s] = true;
        }
    }
};

// The Max for Live device's presets. The device writes them here one by one while the sound goes on (Preset Write: 1 = what comes now is
// for a preset, 2..33 = it was preset 1..32, 34..65 = the same with an SFZ file, 66 = those that were never written, 0 = back to the sound), and calls one
// with a single value (Preset Load: 1..32, or 33..64, which mean the same: a value that comes twice in a row is an echo of the host).
struct DevicePresets {
    float slots[kPresetCount][kParamCount], last[kParamCount];
    bool have[kPresetCount] = {}, file[kPresetCount] = {};
    bool hold = false; int wrote = 0, called = 0; double quiet = 0;
    static constexpr double kPatience = 2.5;    // seconds without a Preset Write: the device is gone (values don't count: knobs send them too)

    DevicePresets() { for (int p = 0; p < kParamCount; ++p) last[p] = kParamInfo[p].def; }
    static bool isPath(int p) { return p >= pSfzFirst && p <= pSfzLast; }
    // true: the value is for a preset, not for the sound. The last values are always kept: a host may leave out one it has sent before
    bool take(int p, float v) { if (!isPresetParam(p)) return false; last[p] = v; return hold; }
    // returns the presets that were written: first and one past the last
    std::pair<int, int> write(int v)
    {
        quiet = 0;
        if (v == wrote) return { 0, 0 };
        wrote = v; hold = v > 0;
        if (v < 2) return { 0, 0 };
        const int a = v == 66 ? 0 : (v - 2) % kPresetCount, b = v == 66 ? kPresetCount : a + 1;
        for (int s = a; s < b; ++s) if (v < 66 || !have[s]) { std::memcpy(slots[s], last, sizeof(last)); have[s] = true; file[s] = v >= 34 && v < 66; }
        return { a, b };
    }
    // the preset that was called and is now in params, or -1. One that has no file leaves the file as it is
    int load(int v, float* params)
    {
        if (v < 1 || v == called) return -1;
        called = v;
        const int s = (v - 1) % kPresetCount;
        if (!have[s]) return -1;
        for (int p = 0; p < kParamCount; ++p) if (isPresetParam(p) && (file[s] || !isPath(p))) params[p] = slots[s][p];
        return s;
    }
    void passed(double seconds) { if (hold && (quiet += seconds) > kPatience) { hold = false; wrote = 0; } }
};

} // namespace mono
