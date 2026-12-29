// SPDX-License-Identifier: GPL-3.0-only
// MONO - runs the Plaits models (see MonoPlaits.hpp). What Plaits' own voice.cc does around them is written here again,
// without the parts that MONO has itself: low pass gate, decay envelope, trigger delay and modulation inputs.
#define TEST 1        // stmlib and plaits: build for a computer, not for the module's processor
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "MonoPlaits.hpp"

#include "stmlib/dsp/limiter.h"
#include "plaits/dsp/engine/additive_engine.h"
#include "plaits/dsp/engine/bass_drum_engine.h"
#include "plaits/dsp/engine/chord_engine.h"
#include "plaits/dsp/engine/fm_engine.h"
#include "plaits/dsp/engine/grain_engine.h"
#include "plaits/dsp/engine/hi_hat_engine.h"
#include "plaits/dsp/engine/modal_engine.h"
#include "plaits/dsp/engine/noise_engine.h"
#include "plaits/dsp/engine/particle_engine.h"
#include "plaits/dsp/engine/snare_drum_engine.h"
#include "plaits/dsp/engine/speech_engine.h"
#include "plaits/dsp/engine/string_engine.h"
#include "plaits/dsp/engine/swarm_engine.h"
#include "plaits/dsp/engine/virtual_analog_engine.h"
#include "plaits/dsp/engine/waveshaping_engine.h"
#include "plaits/dsp/engine/wavetable_engine.h"
#include "plaits/dsp/engine2/chiptune_engine.h"
#include "plaits/dsp/engine2/phase_distortion_engine.h"
#include "plaits/dsp/engine2/six_op_engine.h"
#include "plaits/dsp/engine2/string_machine_engine.h"
#include "plaits/dsp/engine2/virtual_analog_vcf_engine.h"
#include "plaits/dsp/engine2/wave_terrain_engine.h"

// the sources, all in this one file so that every build only needs to know about MonoPlaits.cpp
#include "plaits/dsp/engine2/phase_distortion_engine.cc"
#include "plaits/dsp/engine2/wave_terrain_engine.cc"
#include "plaits/dsp/engine2/six_op_engine.cc"
#include "plaits/dsp/engine2/chiptune_engine.cc"
#include "plaits/dsp/engine2/virtual_analog_vcf_engine.cc"
#define registrations string_machine_registrations
#define kRegistrationTableSize kStringMachineRegistrationTableSize
#include "plaits/dsp/engine2/string_machine_engine.cc"
#undef registrations
#undef kRegistrationTableSize
#include "plaits/dsp/engine/modal_engine.cc"
#include "plaits/dsp/engine/speech_engine.cc"
#include "plaits/dsp/engine/string_engine.cc"
#include "plaits/dsp/engine/additive_engine.cc"
#include "plaits/dsp/engine/hi_hat_engine.cc"
#include "plaits/dsp/engine/grain_engine.cc"
#include "plaits/dsp/engine/virtual_analog_engine.cc"
#include "plaits/dsp/engine/snare_drum_engine.cc"
#include "plaits/dsp/engine/waveshaping_engine.cc"
#include "plaits/dsp/engine/fm_engine.cc"
#include "plaits/dsp/engine/wavetable_engine.cc"
#include "plaits/dsp/engine/swarm_engine.cc"
#include "plaits/dsp/engine/particle_engine.cc"
#include "plaits/dsp/engine/chord_engine.cc"
#include "plaits/dsp/engine/noise_engine.cc"
#include "plaits/dsp/engine/bass_drum_engine.cc"
#include "plaits/dsp/fm/algorithms.cc"
#include "plaits/dsp/fm/dx_units.cc"
#include "plaits/dsp/chords/chord_bank.cc"
#include "plaits/dsp/speech/sam_speech_synth.cc"
#include "plaits/dsp/speech/naive_speech_synth.cc"
#include "plaits/dsp/speech/lpc_speech_synth.cc"
#include "plaits/dsp/speech/lpc_speech_synth_phonemes.cc"
#include "plaits/dsp/speech/lpc_speech_synth_controller.cc"
#include "plaits/dsp/speech/lpc_speech_synth_words.cc"
#include "plaits/dsp/physical_modelling/string.cc"
#include "plaits/dsp/physical_modelling/resonator.cc"
#include "plaits/dsp/physical_modelling/string_voice.cc"
#include "plaits/dsp/physical_modelling/modal_voice.cc"
#include "plaits/resources.cc"
#include "stmlib/utils/random.cc"
#include "stmlib/dsp/units.cc"

namespace mono {

namespace {

struct Slot { bool limit; float outGain, auxGain; bool steady; };
// gains as in voice.cc; steady = a continuous sound that can start over at any point of its cycle
const Slot kSlots[kPlaitsCount] = {
    { false, 1.0f, 1.0f, true }, { false, 0.7f, 0.7f, true }, { false, 1.0f, 1.0f, false }, { false, 1.0f, 1.0f, false },
    { false, 1.0f, 1.0f, false }, { false, 0.7f, 0.7f, true }, { false, 0.8f, 0.8f, true }, { false, 0.5f, 0.5f, false },
    { false, 0.8f, 0.8f, true }, { false, 0.7f, 0.6f, true }, { false, 0.6f, 0.6f, true }, { false, 0.7f, 0.6f, true },
    { false, 0.8f, 0.8f, true }, { false, 0.6f, 0.6f, true }, { false, 0.8f, 0.8f, true }, { true, 0.7f, 0.8f, false },
    { true, 3.0f, 1.0f, true }, { true, 1.0f, 1.0f, false }, { true, 2.0f, 1.0f, false }, { true, 1.0f, 0.8f, false },
    { true, 1.0f, 0.8f, false }, { false, 0.8f, 0.8f, false }, { false, 0.8f, 0.8f, false }, { false, 0.8f, 0.8f, false }
};

constexpr int kPhases = 256;
struct SincTable {                         // windowed sinc between the module's samples
    float t[kPhases + 1][PlaitsReader::kTaps];
    SincTable()
    {
        constexpr int n = PlaitsReader::kTaps;
        for (int p = 0; p <= kPhases; ++p)
        {
            double sum = 0, h[n];
            for (int k = 0; k < n; ++k)
            {
                const double x = k - (n / 2 - 1) - double(p) / kPhases, w = x / (n / 2);
                const double sinc = std::fabs(x) < 1e-9 ? 1.0 : std::sin(M_PI * x) / (M_PI * x);
                h[k] = std::fabs(w) >= 1.0 ? 0.0 : sinc * (0.42 + 0.5 * std::cos(M_PI * w) + 0.08 * std::cos(2 * M_PI * w));
                sum += h[k];
            }
            for (int k = 0; k < n; ++k) t[p][k] = float(h[k] / sum);
        }
    }
};
const SincTable& sincTable() { static const SincTable table; return table; }

} // namespace

float PlaitsReader::next(double step)
{
    static const SincTable& table = sincTable();
    const double at = frac * kPhases; const int p = int(at); const float f = float(at - p);
    float y = 0.0f;
    for (int k = 0; k < kTaps; ++k)
    {
        const unsigned i = pos + unsigned(k);
        if (int(written - i) <= 0) break;
        y += buf[i & (kSize - 1)] * (table.t[p][k] + f * (table.t[p + 1][k] - table.t[p][k]));
    }
    frac += step;
    while (frac >= 1.0) { frac -= 1.0; ++pos; }
    return y;
}

struct PlaitsOsc::Impl {
    plaits::VirtualAnalogVCFEngine vcf; plaits::PhaseDistortionEngine pd; plaits::SixOpEngine sixOp; plaits::WaveTerrainEngine terrain;
    plaits::StringMachineEngine strings; plaits::ChiptuneEngine chip; plaits::VirtualAnalogEngine va; plaits::WaveshapingEngine shaper;
    plaits::FMEngine fm; plaits::GrainEngine grain; plaits::AdditiveEngine additive; plaits::WavetableEngine wavetable;
    plaits::ChordEngine chord; plaits::SpeechEngine speech; plaits::SwarmEngine swarm; plaits::NoiseEngine noise;
    plaits::ParticleEngine particle; plaits::StringEngine string; plaits::ModalEngine modal; plaits::BassDrumEngine kick;
    plaits::SnareDrumEngine snare; plaits::HiHatEngine hat;
    alignas(16) char ram[16384];           // shared by the models, as on the module: only one runs at a time
    stmlib::Limiter limOut, limAux;
    double dcX = 0, dcY = 0;

    struct Model { plaits::Engine* e; size_t size; };
    Model model(int m)
    {
        const Model all[kPlaitsCount] = {
            { &vcf, sizeof(vcf) },            { &pd, sizeof(pd) },            { &sixOp, sizeof(sixOp) },            { &sixOp, sizeof(sixOp) },
            { &sixOp, sizeof(sixOp) },            { &terrain, sizeof(terrain) },            { &strings, sizeof(strings) },            { &chip, sizeof(chip) },
            { &va, sizeof(va) },            { &shaper, sizeof(shaper) },            { &fm, sizeof(fm) },            { &grain, sizeof(grain) },
            { &additive, sizeof(additive) },            { &wavetable, sizeof(wavetable) },            { &chord, sizeof(chord) },            { &speech, sizeof(speech) },
            { &swarm, sizeof(swarm) },            { &noise, sizeof(noise) },            { &particle, sizeof(particle) },            { &string, sizeof(string) },
            { &modal, sizeof(modal) },            { &kick, sizeof(kick) },            { &snare, sizeof(snare) },            { &hat, sizeof(hat) },
        };
        return all[m];
    }
    plaits::Engine* get(int m) { return model(m).e; }
    void start(int m)
    {
        std::memset(ram, 0, sizeof(ram));
        stmlib::BufferAllocator alloc(ram, sizeof(ram));
        plaits::Engine* const e = get(m);
        // Init leaves some of a model's memory as it was (on the module it starts at 0): clear all of it but the pointer
        // to its functions, which comes first in every model, so a start is always the same
        std::memset(reinterpret_cast<char*>(e) + sizeof(void*), 0, model(m).size - sizeof(void*));
        e->Init(&alloc);
        e->LoadUserData(m >= 2 && m <= 4 ? plaits::fm_patches_table[m - 2] : nullptr);
        e->Reset();
        if (m == 7) chip.set_envelope_shape(plaits::ChiptuneEngine::NO_ENVELOPE);
        if (m == 15) { speech.set_prosody_amount(0.0f); speech.set_speed(0.0f); }
        limOut.Init(); limAux.Init();
        dcX = dcY = 0;
    }
};

PlaitsOsc::PlaitsOsc() : fImpl(new Impl()) { sincTable(); }
PlaitsOsc::~PlaitsOsc() {}
double PlaitsOsc::rate() { return plaits::kCorrectedSampleRate; }
bool PlaitsOsc::steady(int model) { return kSlots[model].steady; }
void PlaitsOsc::reset() { fModel = -1; fTrigger = true; fStart = -1; fImpl->dcX = fImpl->dcY = 0; }

void PlaitsOsc::render(int model, const PlaitsParams& p, PlaitsReader& r)
{
    constexpr int n = int(plaits::kBlockSize);
    const Slot& slot = kSlots[model];
    float out[plaits::kMaxBlockSize], aux[plaits::kMaxBlockSize];
    const bool fresh = model != fModel, again = fTrigger && fStart >= 0.0 && slot.steady;
    if (fresh || again) { fImpl->start(model); fModel = model; }
    plaits::Engine* const e = fImpl->get(model);

    plaits::EngineParameters ep;
    ep.note = float(std::clamp(69.0 + 12.0 * std::log2(std::max(p.hz, 1.0) / 440.0), -119.0, 120.0));
    ep.harmonics = std::clamp(p.harmonics, 0.0f, 1.0f);
    ep.timbre = std::clamp(p.timbre, 0.0f, 1.0f);
    ep.morph = std::clamp(p.morph, 0.0f, 1.0f);
    ep.accent = std::clamp(p.accent, 0.0f, 1.0f);
    bool enveloped = false;

    int skip = 0;                          // the part of the cycle before the start phase is made and thrown away
    if (again && fTrigger)
    {
        ep.trigger = plaits::TRIGGER_HIGH;
        skip = int(fStart * rate() / std::max(p.hz, 20.0) + 0.5);
        for (; skip >= n; skip -= n) e->Render(ep, out, aux, n, &enveloped);
    }
    ep.trigger = plaits::TRIGGER_HIGH | (fTrigger || fresh ? plaits::TRIGGER_RISING_EDGE : plaits::TRIGGER_LOW);
    fTrigger = false;
    e->Render(ep, out, aux, n, &enveloped);
    if (skip > 0)                          // whole blocks only: join two of them
    {
        float o2[plaits::kMaxBlockSize], a2[plaits::kMaxBlockSize];
        ep.trigger = plaits::TRIGGER_HIGH;
        e->Render(ep, o2, a2, n, &enveloped);
        std::memmove(out, out + skip, size_t(n - skip) * sizeof(float)); std::memmove(aux, aux + skip, size_t(n - skip) * sizeof(float));
        for (int i = 0; i < n; ++i) { out[n - skip + i] = o2[i]; aux[n - skip + i] = a2[i]; }
        skip = n - skip;
    }
    const int count = n + skip;
    if (slot.limit) { fImpl->limOut.Process(slot.outGain, out, size_t(count)); fImpl->limAux.Process(slot.auxGain, aux, size_t(count)); }
    const float go = slot.limit ? 1.0f : slot.outGain, ga = slot.limit ? 1.0f : slot.auxGain;
    const float mix = std::clamp(p.aux, 0.0f, 1.0f);
    for (int i = 0; i < count; ++i)
    {
        const double x = std::clamp(out[i] * go * (1.0f - mix) + aux[i] * ga * mix, -1.5f, 1.5f);
        // the module's outputs are AC coupled: no DC below about 3 Hz
        fImpl->dcY = x - fImpl->dcX + 0.9996 * fImpl->dcY; fImpl->dcX = x;
        out[i] = float(fImpl->dcY);
    }
    r.push(out, count);
}

} // namespace mono
