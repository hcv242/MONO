// SPDX-License-Identifier: GPL-3.0-only
#include <cstdio>
// MONO - DPF plugin wrapper
#include "DistrhoPlugin.hpp"
#include "extra/ScopedDenormalDisable.hpp"
#include "MonoDSP.hpp"
#include "MonoPresets.hpp"

START_NAMESPACE_DISTRHO

using namespace mono;

class MonoPlugin : public Plugin
{
public:
    MonoPlugin() : Plugin(kParamCount, kPresetCount, 1)   // 32 programs (preset slots), 1 state (the saved slots)
    {
        fEngine.setSampleRate(getSampleRate());
    }

protected:
    const char* getLabel() const override       { return "MONO"; }
    const char* getDescription() const override { return "Bassline synth, monophonic (legato or retrig) or with up to 8 voices: oscillator (12 waveforms + sub + tempo-synced detuned copy + unison), amp/filter/pitch envelopes, multimode filter, drive, mod matrix with two LFOs and three multi-point envelopes."; }
    const char* getMaker() const override       { return "MONO"; }
    const char* getLicense() const override     { return "AGPL-3.0-only"; }
    uint32_t getVersion() const override        { return d_version(MONO_VERSION_MAJOR, MONO_VERSION_MINOR, MONO_VERSION_MICRO); }

    void initAudioPort(bool input, uint32_t index, AudioPort& port) override
    {
        port.groupId = kPortGroupStereo;
        Plugin::initAudioPort(input, index, port);
    }

    void initParameter(uint32_t index, Parameter& p) override
    {
        const ParamInfo& info = kParamInfo[index];
        p.hints = kParameterIsAutomatable;
        if (info.integer) p.hints |= kParameterIsInteger;
        p.name = info.name;
        p.symbol = info.symbol;
        p.unit = info.unit;
        p.ranges.min = info.min;
        p.ranges.max = info.max;
        p.ranges.def = info.def;
        p.ranges.taper = info.taper;   // knob taper (see tools/patch_dpf.py)
        if (info.taper == 1.0f) p.hints |= kParameterIsLogarithmic;
        // bell freq / Q are fixed (300 Hz, Q 1) in the device: hide them from hosts too
        if (index == pBellFreq || index == pBellQ || index == pOsc2Semi || index == pOsc2Cents) p.hints |= kParameterIsHidden;

        auto setEnum = [&](int count, auto labelFn) {
            ParameterEnumerationValue* const v = new ParameterEnumerationValue[count];
            for (int i = 0; i < count; ++i) { v[i].value = float(i); v[i].label = labelFn(i); }
            p.enumValues.count = uint8_t(count);
            p.enumValues.restrictedMode = true;
            p.enumValues.values = v;
            p.hints |= kParameterIsInteger;
        };

        switch (index)
        {
        case pWave:        setEnum(kWaveTotal, [](int i) { return String(waveName(i)); }); break;
        case pOsc2Wave:    setEnum(kWaveTotal + 1, [](int i) { return String(i ? waveName(i - 1) : "As Osc 1"); }); break;
        case pSubWave:     setEnum(kSubWaveCount, [](int i) { return String(kSubWaveNames[i]); }); break;
        case pDriveRoute:  setEnum(kRouteCount, [](int i) { return String(kRouteNames[i]); }); break;
        case pFilterMode:  setEnum(kFilterCount, [](int i) { return String(kFilterModeNames[i]); }); break;
        case pUniMode:     setEnum(kUniModeCount, [](int i) { return String(kUniModeNames[i]); }); break;
        case pUniRate:     setEnum(kDetuneCount - 1, [](int i) { return String(kDetuneNames[i + 1]); }); break;
        case pOsc2Detune:  setEnum(kDetuneCount, [](int i) { return String(kDetuneNames[i]); }); break;
        case pPlayMode:    setEnum(kPlayModeCount, [](int i) { return String(kPlayModeNames[i]); }); break;
        case pGlideMode:   setEnum(2, [](int i) { return String(kGlideModeNames[i]); }); break;
        case pSeqRate:     setEnum(kSeqRateCount, [](int i) { return String(kSeqRateNames[i]); }); break;
        case pDriveType:   setEnum(kDrvTypeCount, [](int i) { return String(kDriveTypeNames[i]); }); break;
        case pAmpDecay: {   // the top of the range holds forever: show it as "inf" (any other value stays a number)
            ParameterEnumerationValue* const v = new ParameterEnumerationValue[1];
            v[0].value = kAmpDecayInf; v[0].label = "inf";
            p.enumValues.count = 1;
            p.enumValues.restrictedMode = false;
            p.enumValues.values = v;
            break;
        }
        case pCutoffHz: {
            ParameterEnumerationValue* const v = new ParameterEnumerationValue[1];
            v[0].value = kCutoffHzOff; v[0].label = "Off";
            p.enumValues.count = 1;
            p.enumValues.restrictedMode = false;
            p.enumValues.values = v;
            break;
        }
        case pSavePreset:   // press to store the current sound in Save Slot (the host sees it spring back to off)
            p.hints |= kParameterIsBoolean | kParameterIsTrigger;
            break;
        case pVersion:      setEnum(2, [](int) { return String(MONO_VERSION); }); break;   // reads the same whatever its value
        case pPhaseReset:
        case pOutPhase:
        case pIgnoreNoteOff:
        case pOsc2Octave:
        case pOsc2Sync:
        case pSeqOn:
            p.hints |= kParameterIsBoolean;
            break;
        case pLfo1Shape:
        case pLfo2Shape:   setEnum(kLfoShapeCount, [](int i) { return String(kLfoShapeNames[i]); }); break;
        case pLfo1Rate:
        case pLfo2Rate:    setEnum(kLfoRateCount, [](int i) { return String(kLfoRateNames[i]); }); break;
        case pLfo1Retrig:
        case pLfo2Retrig:  p.hints |= kParameterIsBoolean; break;
        default: break;
        }
        if (index >= pSeqPhase1 + kSeqMaxSteps && index <= pSeqPhaseLast) p.hints |= kParameterIsHidden;   // unused
        if (index >= pLane1Dst && index <= pLaneSettingsLast)
        {
            const int field = (index - pLane1Dst) % 4;    // destination, amount, length, mode
            if (field == 0) setEnum(kModDstCount, [](int i) { return String(kModDstNames[i]); });
            else if (field == 2) setEnum(kLaneRateCount, [](int i) { return String(i == kLaneRateSeq ? "Seq" : kLfoRateNames[i]); });
            else if (field == 3) setEnum(kLaneModeCount, [](int i) { return String(kLaneModeNames[i]); });
        }
        if (index >= pMod1Src && index <= pMod6Amt)
        {
            const int field = (index - pMod1Src) % 3;   // source, destination, amount
            if (field == 0) setEnum(kModSrcCount, [](int i) { return String(kModSrcNames[i]); });
            else if (field == 1) setEnum(kModDstCount, [](int i) { return String(kModDstNames[i]); });
        }
    }

    float getParameterValue(uint32_t index) const override { return fEngine.params[index]; }
    void setParameterValue(uint32_t index, float value) override
    {
        // the first change of Osc 2 Tune takes over from the two parameters it replaced
        if (index == pOsc2Tune && value != fEngine.params[index]) fEngine.params[pOsc2Semi] = fEngine.params[pOsc2Cents] = 0.0f;
        fEngine.params[index] = value;
        if (index == pSavePreset && value > 0.5f)
            fPresets.store(int(fEngine.params[pSaveSlot] + 0.5f) - 1, fEngine.params);
    }

    // ---- presets: 32 programs. MIDI program change 0..31 (mapped by the host to the program) recalls slot 1..32.
    void initProgramName(uint32_t index, String& name) override
    {
        char buf[16];
        std::snprintf(buf, sizeof(buf), "Slot %02u", unsigned(index + 1));
        name = buf;
    }

    void loadProgram(uint32_t index) override { fPresets.recall(int(index), fEngine.params); }

    // ---- state: the saved slots, so they are kept with the project
    void initState(uint32_t, State& state) override
    {
        state.key = "presets";
        state.defaultValue = "";
        state.label = "Saved preset slots";
        state.hints = kStateIsOnlyForDSP;
    }

    String getState(const char* key) const override
    {
        if (std::strcmp(key, "presets") != 0) return String();
        return String(fPresets.serialize().c_str());
    }

    void setState(const char* key, const char* value) override
    {
        if (std::strcmp(key, "presets") == 0) fPresets.deserialize(value);
    }

    void activate() override { fEngine.setSampleRate(getSampleRate()); }
    void sampleRateChanged(double sr) override { fEngine.setSampleRate(sr); }

    void run(const float**, float** outputs, uint32_t frames, const MidiEvent* midi, uint32_t midiCount) override
    {
        const ScopedDenormalDisable sdd;
        float* const L = outputs[0];
        float* const R = outputs[1];
        uint32_t pos = 0;

        // host tempo and song position (quarter notes) for the Osc 2 Detune beat sync
        const TimePosition& tp = getTimePosition();
        double ppq = 0.0;
        if (tp.bbt.valid && tp.bbt.ticksPerBeat > 0.0 && tp.bbt.beatType > 0.0f)
            ppq = (tp.bbt.barStartTick / tp.bbt.ticksPerBeat + (tp.bbt.beat - 1) + tp.bbt.tick / tp.bbt.ticksPerBeat)
                * 4.0 / tp.bbt.beatType;
        fEngine.setTransport(tp.playing && tp.bbt.valid, ppq, tp.bbt.beatsPerMinute);

        for (uint32_t m = 0; m <= midiCount; ++m)
        {
            const uint32_t until = (m < midiCount) ? std::min(midi[m].frame, frames) : frames;
            if (until > pos) { fEngine.render(L + pos, until - pos, R + pos); pos = until; }
            if (m == midiCount) break;

            const MidiEvent& ev = midi[m];
            if (ev.size < 1 || ev.size > MidiEvent::kDataSize) continue;
            const uint8_t status = ev.data[0] & 0xF0;
            const int ch = ev.data[0] & 0x0F;          // MPE: each note on its own channel, with its own bend
            if (status == 0x90 && ev.size >= 3 && ev.data[2] > 0)
                fEngine.noteOn(ev.data[1], ev.data[2], ch);
            else if ((status == 0x80 && ev.size >= 3) || (status == 0x90 && ev.size >= 3 && ev.data[2] == 0))
                fEngine.noteOff(ev.data[1], ch);
            else if (status == 0xE0 && ev.size >= 3)
                fEngine.pitchBend(ch, (ev.data[2] & 0x7F) << 7 | (ev.data[1] & 0x7F));
            else if (status == 0xD0 && ev.size >= 2)
                fEngine.pressure(ch, ev.data[1] & 0x7F);
            else if (status == 0xA0 && ev.size >= 3)
                fEngine.polyPressure(ch, ev.data[1], ev.data[2] & 0x7F);
            else if (status == 0xB0 && ev.size >= 3)
                fEngine.controlChange(ch, ev.data[1], ev.data[2]);
        }
        std::memcpy(R, L, sizeof(float) * frames);
    }

private:
    Engine fEngine;
    PresetBank fPresets;
    DISTRHO_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MonoPlugin)
};

Plugin* createPlugin() { return new MonoPlugin(); }

END_NAMESPACE_DISTRHO
