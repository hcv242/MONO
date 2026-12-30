// SPDX-License-Identifier: GPL-3.0-only
#include <cstdio>
// MONO - DPF plugin wrapper
#include "DistrhoPlugin.hpp"
#include "extra/ScopedDenormalDisable.hpp"
#include "MonoDSP.hpp"
#include "MonoPresets.hpp"
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>

START_NAMESPACE_DISTRHO

using namespace mono;

class MonoPlugin : public Plugin
{
public:
    MonoPlugin() : Plugin(kParamCount, kPresetCount, 1)   // 32 programs (preset slots), 1 state (the saved slots)
    {
        fEngine.setSampleRate(getSampleRate());
        fLoader = std::thread([this] { loadFiles(); });
    }
    ~MonoPlugin() override
    {
        { std::lock_guard<std::mutex> l(fWakeLock); fStop = true; }
        fWake.notify_all(); fLoader.join();
    }

protected:
    const char* getLabel() const override       { return "MONO"; }
    const char* getDescription() const override { return "Bassline synth, monophonic (legato or retrig) or with up to 8 voices: an oscillator (12 waveforms, the Plaits models, or an SFZ file) with a sub, unison, amp/filter/pitch/mod envelopes, two multimode filters in series or parallel, drive, mod matrix, and eight LFOs with drawn shapes that follow the song position."; }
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
        if (index == pBellFreq || index == pBellQ) p.hints |= kParameterIsHidden;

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
        case pSubWave:     setEnum(kSubWaveCount, [](int i) { return String(kSubWaveNames[i]); }); break;
        case pDriveRoute:  setEnum(kRouteCount, [](int i) { return String(kRouteNames[i]); }); break;
        case pFilterRoute: setEnum(kFilterRouteCount, [](int i) { return String(kFilterRouteNames[i]); }); break;
        case pF2Mode:
        case pFilterMode:  setEnum(kFilterTotal, [](int i) { return String(filterName(i)); }); break;
        case pUniMode:     setEnum(kUniModeCount, [](int i) { return String(kUniModeNames[i]); }); break;
        case pUniRate:     setEnum(kDetuneCount - 1, [](int i) { return String(kDetuneNames[i + 1]); }); break;
        case pScaleKey:    setEnum(12, [](int i) { return String(kKeyNames[i]); }); break;
        case pF1Scale:
        case pF2Scale:     setEnum(kScaleCount, [](int i) { return String(kScales[i].name); }); break;
        case pMDst:        setEnum(kModDstCount, [](int i) { return String(kModDstNames[i]); }); break;
        case pPlayMode:    setEnum(kPlayModeCount, [](int i) { return String(kPlayModeNames[i]); }); break;
        case pGlideMode:   setEnum(2, [](int i) { return String(kGlideModeNames[i]); }); break;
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
        case pOutPhase:
        case pIgnoreNoteOff:
        case pO2Sync:
            p.hints |= kParameterIsBoolean;
            break;
        default: break;
        }
        if (index >= pLfo1First && index <= pLfoLast)
        {
            int l = kLfos - 1;
            while (int(index) < lfoParam(l, 0)) --l;
            const int field = int(index) - lfoParam(l, 0);
            if (field == kLfoRate) setEnum(kLfoRateCount, [](int i) { return String(kLfoRateNames[i]); });
            else if (field == kLfoMode) setEnum(kLfoModeCount, [](int i) { return String(kLfoModeNames[i]); });
            else if (field == kLfoBipolar) p.hints |= kParameterIsBoolean;
        }
        if (index >= pSfzFirst && index <= pSfzLast) p.hints |= kParameterIsHidden;      // the device writes them
        if (index == pSongDelay || index == pPresetWrite || index == pPresetLoad) p.hints |= kParameterIsHidden;
        if (index == pSfzState) p.hints = kParameterIsInteger | kParameterIsOutput;
        if (index >= pMeterFirst && index <= pMeterLast) p.hints = kParameterIsInteger | kParameterIsOutput | kParameterIsHidden;
        if (index >= pMod1Src && index <= pMod6Amt)
        {
            const int field = (index - pMod1Src) % 3;   // source, destination, amount
            if (field == 0) setEnum(kModSrcCount, [](int i) { return String(kModSrcNames[i]); });
            else if (field == 1) setEnum(kModDstCount, [](int i) { return String(kModDstNames[i]); });
        }
    }

    // (Preset Write and Preset Load always read 0, so they are never kept with a sound)
    float getParameterValue(uint32_t index) const override { return fDevice.hold && isPresetParam(int(index)) ? fDevice.last[index] : fEngine.params[index]; }
    void setParameterValue(uint32_t index, float value) override
    {
        if (index == pSfzState || (index >= pMeterFirst && index <= pMeterLast)) return;
        if (index == pPresetWrite)
        {
            const auto w = fDevice.write(int(value + 0.5f));
            if (w.second == w.first + 1) { fSlotFile[w.first] = nullptr; ++fSlotsWritten; }
            return;
        }
        if (index == pPresetLoad)
        {
            const int s = fDevice.load(int(value + 0.5f), fEngine.params);
            if (s < 0 || !fDevice.file[s]) return;
            ++fPathCalled;
            if (const Loaded* const f = fSlotFile[s]) { fEngine.setSfz(f->play()); fEngine.params[pSfzState] = f->state; }     // no waiting for the thread
            return;
        }
        if (fDevice.take(int(index), value)) return;
        fEngine.params[index] = value;
        if (index == pSfzFirst) ++fPathSent;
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

        // host tempo and song position (quarter notes) for the LFOs and the unison's Beat Sync
        const TimePosition& tp = getTimePosition();
        double ppq = 0.0;
        if (tp.bbt.valid && tp.bbt.ticksPerBeat > 0.0 && tp.bbt.beatType > 0.0f)
            ppq = (tp.bbt.barStartTick / tp.bbt.ticksPerBeat + (tp.bbt.beat - 1) + tp.bbt.tick / tp.bbt.ticksPerBeat)
                * 4.0 / tp.bbt.beatType;
        ppq -= double(fEngine.params[pSongDelay]) * tp.bbt.beatsPerMinute / 60000.0;
        fDevice.passed(frames / getSampleRate());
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
        fMeters.passed(frames / getSampleRate(), fEngine, fEngine.params);
    }

private:
    // The SFZ shape's files. A thread looks at the path ten times a second and loads the file once the path has been the same twice (its
    // parameters come one after the other), whatever the shape is. Files stay in memory, up to 1 GB, so going back to one, with another shape
    // or preset in between, doesn't load it again; the files of the device's presets are loaded as soon as the presets are written.
    struct Loaded {
        std::string path; uint64_t stamp = 0; bool whole = false; float state = kSfzNone; size_t bytes = 0; unsigned used = 0;
        std::unique_ptr<SfzInstrument> in;
        std::chrono::steady_clock::time_point gone;
        const SfzInstrument* play() const { return in && !in->regions.empty() ? in.get() : nullptr; }
    };
    std::unique_ptr<Loaded> load(const std::string& path)
    {
        auto f = std::make_unique<Loaded>(); f->path = path; f->stamp = sfzStamp(path);
        try { f->in = loadSfz(path, fStop); } catch (const std::exception&) { f->in.reset(); }       // out of memory
        const SfzInstrument* const i = f->in.get();
        if (i) for (const auto& s : i->samples) f->bytes += s->x.size() * sizeof(float);
        f->whole = i && !i->regions.empty() && int(i->samples.size()) == i->wanted;
        f->state = !i || !i->opened ? float(kSfzNotFound) : i->regions.empty() ? float(kSfzEmpty)
                 : float(kSfzLoaded + std::min(989, i->wanted) + 1000 * std::min(989, int(i->samples.size())) + (i->kept ? 1000000 : 0));
        return f;
    }
    void loadFiles()
    {
        static constexpr size_t kMost = size_t(1) << 30;
        std::vector<std::unique_ptr<Loaded>> files, old;       // old: taken out of the list, deleted when nothing can still be reading them
        std::string last, loaded; int asked = 0, answered = 0, slotsSeen = 0; unsigned clock = 0;
        const auto now = [] { return std::chrono::steady_clock::now(); };
        const auto drop = [&](size_t i) {
            for (auto& s : fSlotFile) { const Loaded* was = files[i].get(); s.compare_exchange_strong(was, nullptr); }
            files[i]->gone = now(); old.push_back(std::move(files[i])); files.erase(files.begin() + ptrdiff_t(i));
        };
        // the file at this path as it is now, from memory if it can be; nullptr: told to stop. again: look for samples that were missing
        const auto get = [&](const std::string& path, bool shown, bool again) -> Loaded* {
            for (size_t i = 0; i < files.size(); ++i)
                if (files[i]->path == path)
                {
                    if ((files[i]->whole || !again) && files[i]->stamp == sfzStamp(path)) { files[i]->used = ++clock; return files[i].get(); }
                    drop(i); break;
                }
            if (shown) fEngine.params[pSfzState] = kSfzLoading;
            auto f = load(path);
            if (fStop) return nullptr;
            f->used = ++clock; files.push_back(std::move(f));
            Loaded* const mine = files.back().get();
            for (;;)                                            // the ones that weren't used for the longest time go first
            {
                size_t bytes = 0, at = files.size();
                for (size_t i = 0; i < files.size(); ++i)
                {
                    bytes += files[i]->bytes;
                    if (files[i].get() != mine && files[i]->path != loaded && (at == files.size() || files[i]->used < files[at]->used)) at = i;
                }
                if (bytes <= kMost || at == files.size()) break;
                drop(at);
            }
            return mine;
        };
        for (;;)
        {
            {
                std::unique_lock<std::mutex> l(fWakeLock);
                if (fWake.wait_for(l, std::chrono::milliseconds(100), [this] { return bool(fStop); })) return;
            }
            for (size_t i = 0; i < old.size(); )
                if (!fEngine.sfzInUse(old[i]->in.get()) && now() - old[i]->gone > std::chrono::seconds(3)) old.erase(old.begin() + ptrdiff_t(i)); else ++i;
            const int sent = fPathSent, called = fPathCalled;
            const std::string path = sfzPath(fEngine.params + pSfzFirst);
            if (path != last) last = path;
            else if (path != loaded || sent != asked || called != answered)
            {
                Loaded* const f = path.empty() ? nullptr : get(path, true, sent != asked);
                if (fStop) return;
                if (fPathSent == sent && fPathCalled == called)  // else a preset was called meanwhile: look again
                {
                    fEngine.setSfz(f ? f->play() : nullptr); fEngine.params[pSfzState] = f ? f->state : float(kSfzNone);
                    loaded = path; asked = sent; answered = called;
                }
            }
            if (fSlotsWritten != slotsSeen)
            {
                const int seen = fSlotsWritten; bool all = true;
                for (int s = 0; s < kPresetCount && all; ++s)
                {
                    if (!fDevice.file[s] || fSlotFile[s]) continue;
                    const std::string p = sfzPath(fDevice.slots[s] + pSfzFirst);
                    if (p.empty()) continue;
                    const Loaded* const f = get(p, false, false);
                    if (fStop) return;
                    if (fSlotsWritten != seen) all = false; else fSlotFile[s] = f;
                }
                if (all) slotsSeen = seen;
            }
        }
    }

    DevicePresets fDevice;
    Meters fMeters;
    std::atomic<const Loaded*> fSlotFile[kPresetCount] = {};    // the presets' files, once they are loaded
    std::atomic<int> fSlotsWritten{0};
    Engine fEngine;
    std::atomic<int> fPathSent{0}, fPathCalled{0};       // by the host; by a preset
    std::thread fLoader; std::mutex fWakeLock; std::condition_variable fWake; std::atomic<bool> fStop{false};
    PresetBank fPresets;
    DISTRHO_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MonoPlugin)
};

Plugin* createPlugin() { return new MonoPlugin(); }

END_NAMESPACE_DISTRHO
