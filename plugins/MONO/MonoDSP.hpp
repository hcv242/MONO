// SPDX-License-Identifier: GPL-3.0-only
// MONO - DSP engine (framework independent)
#pragma once

#include "MonoScales.hpp"
#include "MonoVersion.hpp"
#include "MonoMath.hpp"
#include "MonoFx.hpp"
#include "MonoPlaits.hpp"
#include "MonoSfz.hpp"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <vector>
#include "jc303/dfl_DiodeLadderFilter.h"
#include "jc303/dfl_TB303OutputNetwork.h"

namespace mono {

static constexpr double kPi = 3.14159265358979323846;
static constexpr int kRootNote = 31;   // G1 (49 Hz) with C4 = 60: the note the oscillator plays with key track off
static constexpr int kMaxVoices = 16;      // room for the notes that sound (up to kMaxPoly) and those fading out
static constexpr int kMaxPoly = 8;
static constexpr int kMeterPairs = 24, kMeterMasks = 3, kMeterHues = 16, kMeterParams = kMeterPairs + kMeterMasks + kMeterHues;     // see Meters
static constexpr int kMeterRoom = 101 * 101, kMeterMax = kMeterParams * kMeterRoom - 1;

// ---------------------------------------------------------------- parameters

enum Param {   // same order as the Max for Live panel: left to right, top to bottom
    // OSC
    pWave = 0, pOscLevel, pOscPhase, pTune, pVelSens,
    pSubLevel, pSubWave, pGlide,
    // FILTER
    pFilterMode, pCutoff, pResonance, pFilterDrive, pFilterEnvAmt, pFilterVel, pFilterKeyTrack,
    // DRIVE
    pDriveType, pDrive, pDriveTone, pDriveRoute,
    // OUT
    pOutPhase, pOutput, pBellGain,
    // ENVELOPES: amp
    pAmpAttack, pAmpDecay, pAmpAttackCurve, pAmpDecayCurve,
    // ENVELOPES: filter
    pFAttack, pFDecay, pFAttackCurve, pFDecayCurve,
    // ENVELOPES: pitch
    pPAttack, pPDecay, pPAttackCurve, pPDecayCurve, pPitchDepth,
    // hidden (fixed in the device)
    pBellFreq, pBellQ,
    // added later, kept at the end so the existing parameter indices don't move
    pIgnoreNoteOff,    // OSC: on = key releases are ignored, the amp envelope's decay ends each note
    pSaveSlot,         // presets (plugin only): the slot (1..32) that Save Preset writes to; not part of a preset
    pSavePreset,       // presets (plugin only): trigger, stores the current sound in Save Slot; not part of a preset
    pVersion,          // no function: its name is the plugin's version number (the plugin has no panel of its own)
    pUniMode,          // UNISON: kUniModeNames (1.0.4 and 1.0.5 had Filter Type here; it is part of Filter Mode now)
    // MOD: the matrix, kModSlots x (source, destination, amount)
    pMod1Src, pMod1Dst, pMod1Amt, pMod2Src, pMod2Dst, pMod2Amt, pMod3Src, pMod3Dst, pMod3Amt,
    pMod4Src, pMod4Dst, pMod4Amt, pMod5Src, pMod5Dst, pMod5Amt, pMod6Src, pMod6Dst, pMod6Amt,
    // UNISON, with pUniMode above
    pUniVoices, pUniPhase, pUniDetune, pUniRate, pUniBlend,
    pCutoffHz,         // FILTER: the cutoff in Hz, the same range for every filter (what the device sends since 1.0.8).
                       // At its minimum (Off) Cutoff sets it, a position on the panel knob of the chosen filter's original
    // OSC: the Plaits models' controls (only used by the Plaits waves)
    pO1Harm, pO1Timbre, pO1Morph, pO1Aux,
    pAmpSustain, pAmpRelease, pFSustain, pFRelease, pPSustain, pPRelease,   // ENVELOPES, with pAmpAttack above
    // VOICE: how notes that overlap are played
    pPlayMode, pPolyVoices, pGlideMode,
    pSpread,            // the notes of a chord from left (lowest) to right (highest)
    // MOD ENV: a fourth envelope, for a destination of its own and for the mod matrix
    pMAttack, pMDecay, pMSustain, pMRelease, pMAttackCurve, pMDecayCurve, pMDst, pMAmt,
    // FILTER 2, and how the two filters are connected
    pF2Mode, pF2Cutoff, pF2Resonance, pF2Drive, pF2Env, pF2Vel, pF2Key, pFilterRoute,
    // LFO 1..8 (lfoParam, lfoAmount and lfoPoint find them): settings, hard-wired amounts and drawn points of each
    pLfo1First, pLfoLast = pLfo1First + 8 * (6 + 1 + 32) - 1,
    // the file of the SFZ shape (sfzPath), and what became of it (SfzState), which only the plugin sets
    pSfzFirst, pSfzLast = pSfzFirst + kSfzPathParams - 1, pSfzState,
    // the song position the LFOs and Beat Sync follow is this much later: as long as the device holds the notes back
    pSongDelay,
    // OSC 2: osc 1 once more (its wave and all of its knobs) with a level and a tuning of its own, and hard sync to osc 1
    pO2Level, pO2Semi, pO2Cents, pO2Sync,
    pO2Fm, pO2Xmod, pO2Am,      // osc 1 moves osc 2's frequency; osc 2 moves osc 1's; osc 1 moves osc 2's level
    // where the modulated knobs are now, for the device's orange needles (Meters); only the plugin sets them
    pMeterFirst, pMeterLast = pMeterFirst + kMeterParams - 1,
    pAmpReleaseCurve, pFReleaseCurve, pPReleaseCurve, pMReleaseCurve,
    // the device's presets are kept here too, so that a program change is one value (DevicePresets). Not part of a preset
    pPresetWrite, pPresetLoad,
    // the cutoffs only go to the notes of a scale (kScales, 0 = off), one for each filter in the same key
    pScaleKey, pF1Scale, pF2Scale,
    kParamCount
};

// ---- the oscillators. The second one is a copy of the first: only its level and tuning are its own
static constexpr int kOscs = 2, kFilters = 2;
enum OscField { kOscWave = 0, kOscLevel, kOscPhase, kOscTune, kOscVelSens, kOscSubLevel, kOscSubWave, kOscHarm, kOscTimbre, kOscMorph, kOscAux, kOscFieldCount };
static inline int oscParam(int o, int field)      // the sub belongs to osc 1; osc 2's tuning (o2Tune) comes on top of osc 1's
{
    if (o == 1 && field == kOscLevel) return pO2Level;
    static const int first[kOscFieldCount] = { pWave, pOscLevel, pOscPhase, pTune, pVelSens, pSubLevel, pSubWave, pO1Harm, pO1Timbre, pO1Morph, pO1Aux };
    return first[field];
}
enum FilterRoute { kFiltersSerial = 0, kFiltersParallel, kFilterRouteCount };
static const char* const kFilterRouteNames[kFilterRouteCount] = { "Serial", "Parallel" };

enum PlayMode {
    kPlayLegato = 0,    // one note at a time. A note played while a key is held takes over the one that sounds: no new attack
    kPlayRetrig,        // one note at a time, every note has its own attack
    kPlayPoly,          // up to Poly Voices notes at the same time
    kPlayModeCount
};
static const char* const kPlayModeNames[kPlayModeCount] = { "Legato", "Retrig", "Poly" };
static const char* const kGlideModeNames[2] = { "Legato", "Always" };   // glide only while a key is held, or from every note to the next

// ---- LFOs: eight, each with a drawn shape, each of them always connected to one thing (kLfoWires), of the oscillator or of filter 1.
static constexpr int kLfos = 8, kLfoPoints = 32;
enum LfoField { kLfoRate = 0, kLfoMode, kLfoRise, kLfoDelay, kLfoSmooth, kLfoBipolar, kLfoFieldCount };
enum LfoNumber { kLfoLevel = 0, kLfoHarm, kLfoTimbre, kLfoMorph, kLfoAux, kLfoCutoff, kLfoRes, kLfoFEnv };
static inline int lfoAmounts(int) { return 1; }
static inline int lfoParam(int lfo, int field)
{
    int at = pLfo1First + field;
    for (int l = 0; l < lfo; ++l) at += kLfoFieldCount + lfoAmounts(l) + kLfoPoints;
    return at;
}
static inline int lfoAmount(int lfo, int n) { return lfoParam(lfo, kLfoFieldCount + n); }    // n: the oscillator
static inline int lfoPoint(int lfo, int point) { return lfoParam(lfo, kLfoFieldCount + lfoAmounts(lfo) + point); }
enum LfoMode { kLfoSync = 0, kLfoRetrig, kLfoEnvelope, kLfoModeCount };
static const char* const kLfoModeNames[kLfoModeCount] = {
    "Sync",         // over and over, its phase locked to the song position while the host plays
    "Retrig",       // over and over, from the start with every note that isn't legato
    "Envelope"      // once for every note that isn't legato, then it stays at its last point
};
// A point is one number, so that a shape has 32 parameters and not 96. 0 = no point, else 1 + everything below:
// x in 1/768 of the shape's width, y in 0..100, and the curve of the line that ends at the point in -10..10 (tenths)
static constexpr int kLfoXSteps = 768, kLfoPointMax = 1 + kLfoXSteps * 2121 + 100 * 21 + 20;
static inline int lfoPack(int x, int y, int curve) { return 1 + x * 2121 + y * 21 + curve + 10; }

// ---- mod matrix. The lists are append-only: sets and presets store the index.
static constexpr int kModSlots = 6;
static constexpr int kModRoutes = kModSlots + 1 + kLfos;     // the matrix, the mod envelope's own destination, the LFOs' amounts
enum ModSource {
    kSrcOff = 0,
    kSrcAmpEnv, kSrcFilterEnv, kSrcPitchEnv,  // envelopes: 0..1
    kSrcVelocity,                             // 0..1
    kSrcKey,                                  // semitones above G1 / 60 (glide and bend included): Key -> Cutoff 100 % tracks 1:1
    kSrcRandom,                               // -1..1, a new value for each note
    kSrcWheel, kSrcPressure, kSrcSlide,       // 0..1: CC 1, channel or poly pressure, CC 74; per note with MPE
    kSrcModEnv,                               // 0..1
    kModSrcCount
};
static const char* const kModSrcNames[kModSrcCount] = {
    "Off", "Amp Env", "Filter Env", "Pitch Env", "Velocity", "Key", "Random", "Mod Wheel", "Pressure", "Slide",
    "Mod Env"
};
enum ModDest {
    kDstOff = 0, kDstPitch, kDstOscLevel, kDstSubLevel, kDstCutoff, kDstResonance, kDstFilterDrive,
    kDstFilterEnv, kDstFilterDecay, kDstDrive, kDstDriveTone, kDstAmpDecay, kDstVolume,
    kDstUniPhase, kDstUniDetune, kDstUniBlend,
    kDstO1Harm, kDstO1Timbre, kDstO1Morph, kDstO1Aux,     // the Plaits waves
    kDstOsc1Phase,
    kDstGlide, kDstFilterKey, kDstFilterVel, kDstMud,
    kDstAmpAttack, kDstFilterAttack, kDstPitchAttack, kDstPitchDecay, kDstPitchDepth,
    kDstAmpACurve, kDstAmpDCurve, kDstFilterACurve, kDstFilterDCurve, kDstPitchACurve, kDstPitchDCurve,
    kDstAmpSustain, kDstAmpRelease, kDstFilterSustain, kDstFilterRelease, kDstPitchSustain, kDstPitchRelease,
    kDstSpread,
    kDstCutoff2, kDstResonance2, kDstFilter2Drive, kDstFilter2Env, kDstFilter2Key, kDstFilter2Vel,
    kDstWave,
    kDstO2Level, kDstO2Tune, kDstO2Fm, kDstO2Xmod, kDstO2Am,
    kDstAmpRCurve, kDstFilterRCurve, kDstPitchRCurve,
    kDstEnvTime,                                 // the decays and releases of all four envelopes, multiplied together
    kDstLfoTime,                                 // the length of a cycle of all the LFOs, in the same way
    kModDstCount
};
static const char* const kModDstNames[kModDstCount] = {
    "Off", "Pitch", "Osc Level", "Sub Level", "Cutoff", "Resonance", "Filter Drive",
    "Filter Env", "Filter Decay", "Drive", "Drive Tone", "Amp Decay", "Volume",
    "Uni Phase", "Uni Detune", "Uni Blend",
    "Harmonics", "Timbre", "Morph", "Aux", "Osc Phase", "Glide", "Filter Key", "Filter Vel", "Mud",
    "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth",
    "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve",
    "Amp Sustain", "Amp Release", "Flt Sustain", "Flt Release", "Pit Sustain", "Pit Release", "Spread",
    "Cutoff 2", "Resonance 2", "Flt 2 Drive", "Flt 2 Env", "Flt 2 Key", "Flt 2 Vel",
    "Wave", "Osc 2 Level", "Osc 2 Tune", "Osc 2 FM", "Osc X-Mod", "Osc 2 AM",
    "Amp R Curve", "Flt R Curve", "Pit R Curve", "Env Time", "LFO Time"
};
// the lists of 1.6.0 to 1.8.0, for the presets of that time: what an entry is now
static inline int newDest(int d)
{
    static const signed char gone[] = { 3, 17, 21, 22, 23, 25, 26, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59 };
    int by = 0;
    for (int g : gone) { if (d == g) return kDstOff; if (d > g) ++by; }
    if (d == 50) return kDstOsc1Phase;                            // the only one that has another place in the list
    if (d == 24) return kDstO1Aux;
    return std::clamp(d - by + (d > 26 && d < 50 ? 1 : 0), 0, int(kDstFilter2Vel));
}
static inline int newFilter(int m) { return m == 27 ? 0 : m < 27 ? m + 1 : m; }     // Off was the 28th
// what a source at 1 adds with the amount at 100 %, in the unit used in Engine::render
static const float kModScale[kModDstCount] = {
    0, 12,          // semitones
    1, 1,           // linear gain (1 = 0 dB)
    5,              // octaves
    1, 24, 96,      // whole knob range: 0..1, dB, semitones
    4,              // octaves of time: x16 / :16
    36, 100, 4, 1,  // dB, %, octaves of time, gain factor 1 + mod
    0.5f, 50, 1,    // cycles (180 degrees), cents, 0..1
    1, 1, 1, 1,     // whole knob range
    0.5f,           // cycles
    1, 100, 100, 24,   // the knob's travel (kDstGlide and the times below), %, %, dB
    1, 1, 1, 1, 48,    // the knobs' travel, semitones
    1, 1, 1, 1, 1, 1,  // curves: from the middle to the end of the knob
    1, 1, 1, 1, 1, 1,  // the knobs' travel
    1,                 // 0..1
    5, 1, 24, 96, 100, 100,                      // filter 2, as filter 1
    36,                                          // the whole list of waves
    1, 24, 1, 1, 1,                              // linear gain, semitones, the knobs' travel
    1, 1, 1,                                     // curves, as above
    4, 4                                         // octaves of time: x16 / :16
};
// the same knob of each oscillator and filter
static const int kDstLevelOf[kOscs] = { kDstOscLevel, kDstO2Level };
static const int kDstFilterOf[kFilters][6] = { { kDstCutoff, kDstResonance, kDstFilterDrive, kDstFilterEnv, kDstFilterVel, kDstFilterKey },
                                               { kDstCutoff2, kDstResonance2, kDstFilter2Drive, kDstFilter2Env, kDstFilter2Vel, kDstFilter2Key } };

// where an LFO's amounts go, and what one unit of the amount (%, semitones) adds there. The levels are factors, see Engine::render.
// LFO 4 moves what the knob in MORPH's place does: morph in the Plaits waves, the phase in the others (100 % = 360 degrees)
struct LfoWires { int dst; float scale; };
static const LfoWires kLfoWires[kLfos] = {
    { kDstOscLevel, 0.01f }, { kDstO1Harm, 0.01f }, { kDstO1Timbre, 0.01f }, { kDstO1Morph, 0.01f },
    { kDstO1Aux, 0.01f }, { kDstCutoff, 1.0f / 12 }, { kDstResonance, 0.01f }, { kDstFilterEnv, 1 }
};

// ---- unison: up to 7 copies of osc 1 (its wave and level). Every copy's phase is osc 1's phase x ratio + a lead, so
// nothing can wander off by itself: only the modes meant to move change the lead. Append-only, like the lists above.
static constexpr int kUniMax = 8;                  // voices, osc 1 included
enum UniMode {
    kUniOff = 0,
    kUniLock,       // Phase Lock: same pitch as osc 1, each copy a fixed Uni Phase further on
    kUniDetune,     // Detune: copies spread evenly up to +-Uni Detune cents
    kUniDrift,      // Drift: each copy wanders slowly by up to +-Uni Detune cents, like old VCOs
    kUniBeat,       // Beat Sync: copies a fixed number of Hz apart, so the sound repeats once per Uni Rate, locked to the song
    kUniOctaves,    // the rest: exact frequency ratios, phase locked
    kUniFifths,
    kUniHarmonics,
    kUniModeCount
};
static const char* const kUniModeNames[kUniModeCount] = {
    "Off", "Phase Lock", "Detune", "Drift", "Beat Sync", "Octaves", "Fifths", "Harmonics"
};
static const double kUniRatios[3][kUniMax - 1] = {  // copies 1..7 against osc 1. Multiples of 1/2: osc 1's phase is known over 2 cycles
    { 2, 0.5, 4, 1, 2, 0.5, 4 },
    { 1.5, 0.5, 2, 3, 1, 1.5, 4 },
    { 2, 3, 4, 5, 6, 7, 8 }
};
static inline bool uniMoves(int mode) { return mode == kUniDetune || mode == kUniDrift; }   // the copies' leads change
static inline double uniRatio(int mode, int copy) { return mode >= kUniOctaves ? kUniRatios[mode - kUniOctaves][copy] : 1.0; }
// where a copy sits in the spread: +1, -1, +2, -2, ... (osc 1 stays in the middle)
static inline int uniPlace(int copy) { return copy & 1 ? -(copy + 1) / 2 : copy / 2 + 1; }

// LFO rate: note divisions at the host tempo (locked to the song position while the host plays), then free rates in Hz
static constexpr int kLfoRateCount = 25, kLfoSyncCount = 17;
static const char* const kLfoRateNames[kLfoRateCount] = {
    "8 Bars", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
    "1/16", "1/16T", "1/32", "0.1 Hz", "0.25 Hz", "0.5 Hz", "1 Hz", "2 Hz", "4 Hz", "6 Hz", "10 Hz"
};
static const double kLfoRateValues[kLfoRateCount] = {   // quarter notes per cycle, then Hz
    32, 16, 8, 4, 3, 2, 1.5, 4.0 / 3.0, 1, 0.75, 2.0 / 3.0, 0.5, 0.375, 1.0 / 3.0, 0.25, 1.0 / 6.0, 0.125,
    0.1, 0.25, 0.5, 1, 2, 4, 6, 10
};

enum Route { kRoutePreFilter = 0, kRoutePostFilter, kRouteCount };

// Juno-60 = IR3109 OTA cascade, SH-101 = IR3109 with diode-limited resonance, Fat = Moog-style transistor ladder, Acid = TB-303-style diode ladder
enum FilterMode {
    // grouped by machine: Moog, TB-303, Juno-60, Juno-106, SH-101
    kFiltBypass = 0,                      // Off
    kFiltFat12, kFiltFat24, kFiltAcid, kFiltSpicy, kFiltJuno12, kFiltJuno24, kFiltJuno106, kFiltSH101, kFiltMS20,
    kFiltModeCount = kFiltMS20,           // how many models
    kFilterCount = 3 * kFiltModeCount,    // Filter Mode: Off, then model + kFiltModeCount * FilterType
    kFiltFx = 1 + kFilterCount,           // then the ones that aren't models of a synthesizer's (MonoFx.hpp)
    kFilterTotal = kFiltFx + kFxCount
};

// every filter model comes as low pass (the original circuit), band pass and high pass
enum FilterType { kFiltLP = 0, kFiltBP, kFiltHP, kFiltTypeCount };

static constexpr float kAmpDecayInf = 10000.0f;   // ms: Amp Decay here = inf

static constexpr float kCutoffHzOff = 4.0f;   // Cutoff Hz at its minimum = not used

struct ParamInfo {
    const char* symbol; const char* name; const char* unit;
    float min, max, def;
    float taper;        // 0 linear, 1 log, >1 power
    bool integer;
};

// the rows of one LFO, in the order of LfoField, its amounts, then its points (the default shape is a triangle)
#define MONO_HUE(N, k) { "meter_hue_" N, "Meter Hue " N, "", 0, kMeterMax, (27 + (k)) * kMeterRoom, 0, true }
#define MONO_METER(N, k) { "meter_" N, "Meter " N, "", 0, kMeterMax, (k) * kMeterRoom + kMeterRoom - 1, 0, true }
#define MONO_LFO_A(N, sym, name, unit, most) { "lfo" N "_" sym, "L" N " " name, unit, -most, most, 0, 0, false }
#define MONO_LFO_P(N, K, def) { "lfo" N "_p" K, "L" N " P" K, "", 0, kLfoPointMax, def, 0, true }
#define MONO_LFO_F(N) \
    { "lfo" N "_rate", "L" N " Rate", "", 0, kLfoRateCount - 1, 3, 0, true }, { "lfo" N "_mode", "L" N " Mode", "", 0, kLfoModeCount - 1, 0, 0, true }, \
    { "lfo" N "_rise", "L" N " Rise", "ms", 0, 5000, 0, 3, false }, \
    { "lfo" N "_delay", "L" N " Delay", "ms", 0, 5000, 0, 3, false }, { "lfo" N "_smooth", "L" N " Smooth", "ms", 0, 500, 0, 3, false }, \
    { "lfo" N "_bipolar", "L" N " Bipolar", "", 0, 1, 0, 0, true }
#define MONO_LFO_S(N) \
    MONO_LFO_P(N, "01", 11), MONO_LFO_P(N, "02", 816575), MONO_LFO_P(N, "03", 1628939), MONO_LFO_P(N, "04", 0), MONO_LFO_P(N, "05", 0), MONO_LFO_P(N, "06", 0), MONO_LFO_P(N, "07", 0), MONO_LFO_P(N, "08", 0), \
    MONO_LFO_P(N, "09", 0), MONO_LFO_P(N, "10", 0), MONO_LFO_P(N, "11", 0), MONO_LFO_P(N, "12", 0), MONO_LFO_P(N, "13", 0), MONO_LFO_P(N, "14", 0), MONO_LFO_P(N, "15", 0), MONO_LFO_P(N, "16", 0), \
    MONO_LFO_P(N, "17", 0), MONO_LFO_P(N, "18", 0), MONO_LFO_P(N, "19", 0), MONO_LFO_P(N, "20", 0), MONO_LFO_P(N, "21", 0), MONO_LFO_P(N, "22", 0), MONO_LFO_P(N, "23", 0), MONO_LFO_P(N, "24", 0), \
    MONO_LFO_P(N, "25", 0), MONO_LFO_P(N, "26", 0), MONO_LFO_P(N, "27", 0), MONO_LFO_P(N, "28", 0), MONO_LFO_P(N, "29", 0), MONO_LFO_P(N, "30", 0), MONO_LFO_P(N, "31", 0), MONO_LFO_P(N, "32", 0)
#define MONO_LFO_CUT(N, sym, name, unit, most) MONO_LFO_F(N), MONO_LFO_A(N, sym, name, unit, most), MONO_LFO_S(N)
#define MONO_SFZ(K) { "sfz_" K, "SFZ " K, "", 0, 65535, 0, 0, true }
#define MONO_SFZ_10(T) MONO_SFZ(T "0"), MONO_SFZ(T "1"), MONO_SFZ(T "2"), MONO_SFZ(T "3"), MONO_SFZ(T "4"), MONO_SFZ(T "5"), MONO_SFZ(T "6"), MONO_SFZ(T "7"), MONO_SFZ(T "8"), MONO_SFZ(T "9")
static const ParamInfo kParamInfo[kParamCount] = {
    // OSC
    { "osc_wave",     "Wave",              "",   0, 36, 0,        0, true  },   // kWaveTotal - 1
    { "osc_level",   "Osc Level",         "dB", -60, 6.0206f, 0, -1, false },  // amplitude taper: centre = 0 dB, top = x2
    { "osc_start",    "Osc Phase",         "",   0, 360, 0,     0, true  },   // 0 = free running, 1 = 0 degrees, 2 = 1 degree ... (see Engine::turnPhase)
    { "tune",         "Tune",              "st", -12, 12, 0,     0, false },
    { "vel_sens",     "Vel Sens",     "%",  0, 100, 50,     0, false },
    { "sub_level",    "Sub Level",         "dB", -60, 6.0206f, -60, -1, false }, // -60 = off
    { "sub_wave",     "Sub Wave",          "",   0, 1, 1,        0, true  },   // one octave down
    { "glide",        "Glide",             "ms", 0, 2000, 0,     3, false },   // legato notes slide over this time
    // FILTER
    { "filter_model",  "Filter Mode",       "",   0, kFilterTotal - 1, kFiltFat12, 0, true },
    { "cutoff",       "Cutoff",            "%",  0, 100, 25,      0, false },   // knob position; Hz per filter (cutoffKnobHz)
    { "resonance",    "Resonance",         "%",  0, 100, 50,     0, false },
    { "filter_drive", "Filter Drive",      "dB", 0, 24, 0,       0, false },
    { "filter_env",   "Filter Env", "st", 0, 96, 48,      0, false },
    { "filter_vel",   "Filter Vel",   "%",  0, 100, 0,      0, false },
    { "filter_track", "Filter Key",  "%",  0, 100, 0,      0, false },
    // DRIVE
    { "drive_type",   "Drive Type",        "",   0, 10, 0,        0, true  },
    { "drive",        "Drive",             "dB", 0, 36, 0,       0, false },
    { "drive_tone",   "Drive Tone",        "%",  -100, 100, 0,   0, false },   // darker .. flat (0) .. brighter
    { "drive_route",  "Drive Pos",    "",   0, 1, 1,        0, true  },   // default Post Filter
    // OUT
    { "out_phase",    "Output Phase",      "",   0, 1, 0,        0, true  },
    { "output",       "Output",            "dB", -24, 12, 0,     0, false },
    { "bell_gain",    "Bell Gain",         "dB", -24, 0, 0,      0, false },
    // ENVELOPES: amp
    { "amp_attack",   "Amp Attack",        "ms", 0, 2000, 0.5f,  3, false },
    { "amp_decay",    "Amp Decay",         "ms", 1, kAmpDecayInf, 2000, 3, false },   // top of the range = inf (holds)
    { "amp_a_curve",  "Amp A Curve",  "%",  -100, 100, 0,   0, false },
    { "amp_d_curve",  "Amp D Curve",   "%",  -100, 100, -50, 0, false },
    // ENVELOPES: filter
    { "fenv_attack",  "Flt Attack",     "ms", 0, 2000, 0.5f,  3, false },
    { "fenv_decay",   "Flt Decay",      "ms", 1, 10000, 200,  3, false },
    { "fenv_a_curve", "Flt A Curve","%", -100, 100, 0,   0, false },
    { "fenv_d_curve", "Flt D Curve","%",  -100, 100, 50,  0, false },
    // ENVELOPES: pitch
    { "penv_attack",  "Pit Attack",      "ms", 0, 2000, 0,     3, false },
    { "penv_decay",   "Pit Decay",       "ms", 1, 5000, 60,    3, false },
    { "penv_a_curve", "Pit A Curve","%",  -100, 100, 0,   0, false },
    { "penv_d_curve", "Pit D Curve", "%",  -100, 100, 60,  0, false },
    { "penv_depth",   "Pitch Depth",   "st", -48, 48, 0,     0, false },
    // hidden (fixed in the device)
    { "bell_freq",    "Bell Freq",         "Hz", 20, 20000, 300, 1, false },
    { "bell_q",       "Bell Q",            "",   0.3f, 10, 1,    1, false },
    // added later
    { "ignore_noteoff", "Ignore Off",      "",   0, 1, 0,        0, true  },   // on = notes ring until the amp decay ends
    { "save_slot",    "Save Slot",         "",   1, 32, 1,       0, true  },   // preset slot Save Preset writes to
    { "save_preset",  "Save Preset",       "",   0, 1, 0,        0, true  },   // trigger: store the sound in Save Slot
    // shown by hosts that list the plugin's parameters, e.g. "MONO 1.0.1"; the device finds the plugin's version by this name
    { "version",      "MONO " MONO_VERSION, "",  0, 1, 0,        0, true  },
    { "unison",       "Unison",            "",   0, kUniModeCount - 1, 0, 0, true },
    // MOD
    { "mod1_src", "Mod1 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod1_to", "Mod1 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod1_amt", "Mod1 Amt", "%", -100, 100, 0, 0, false },
    { "mod2_src", "Mod2 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod2_to", "Mod2 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod2_amt", "Mod2 Amt", "%", -100, 100, 0, 0, false },
    { "mod3_src", "Mod3 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod3_to", "Mod3 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod3_amt", "Mod3 Amt", "%", -100, 100, 0, 0, false },
    { "mod4_src", "Mod4 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod4_to", "Mod4 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod4_amt", "Mod4 Amt", "%", -100, 100, 0, 0, false },
    { "mod5_src", "Mod5 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod5_to", "Mod5 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod5_amt", "Mod5 Amt", "%", -100, 100, 0, 0, false },
    { "mod6_src", "Mod6 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod6_to", "Mod6 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod6_amt", "Mod6 Amt", "%", -100, 100, 0, 0, false },
    // UNISON
    { "uni_voices",   "Uni Voices",        "",   2, kUniMax, 3,  0, true  },   // osc 1 included
    { "uni_phase",    "Uni Phase",         "deg", 0, 360, 60,    0, false },   // from each copy to the next
    { "uni_detune",   "Uni Detune",        "ct", 0, 50, 12,      0, false },
    { "uni_rate",     "Uni Rate",          "",   0, 15, 2,       0, true  },   // kDetuneNames without Off; default 1 Bar
    { "uni_blend",    "Uni Blend",         "%",  0, 100, 100,    0, false },   // level of the copies against osc 1
    { "cutoff_hz",    "Cutoff Hz",         "Hz", kCutoffHzOff, 20000, kCutoffHzOff, 1, false },
    { "osc1_harm",    "O1 Harmonics",      "%",  0, 100, 50,     0, false },
    { "osc1_timbre",  "O1 Timbre",         "%",  0, 100, 50,     0, false },
    { "osc1_morph",   "O1 Morph",          "%",  0, 100, 50,     0, false },
    { "osc1_aux",     "O1 Aux",            "%",  0, 100, 0,      0, false },   // from the model's main output to its second one
    // ENVELOPES. With no sustain and no release a note is the attack and decay it was up to 1.1.0
    { "amp_sustain",  "Amp Sustain",       "%",  0, 100, 0,      0, false },
    { "amp_release",  "Amp Release",       "ms", 0, 10000, 0,    3, false },   // the shortest is a 3 ms fade
    { "fenv_sustain", "Flt Sustain",       "%",  0, 100, 0,      0, false },
    { "fenv_release", "Flt Release",       "ms", 0, 10000, 200,  3, false },
    { "penv_sustain", "Pit Sustain",       "%",  0, 100, 0,      0, false },
    { "penv_release", "Pit Release",       "ms", 0, 5000, 60,    3, false },
    // VOICE
    { "play_mode",    "Play Mode",         "",   0, kPlayModeCount - 1, 0, 0, true },
    { "poly_voices",  "Poly Voices",       "",   2, kMaxPoly, kMaxPoly, 0, true },
    { "glide_mode",   "Glide Mode",        "",   0, 1, 0,        0, true  },
    { "spread",       "Spread",            "%",  0, 100, 0,      0, false },
    // MOD ENV
    { "menv_attack",  "Mod Attack",        "ms", 0, 2000, 0.5f,  3, false },
    { "menv_decay",   "Mod Decay",         "ms", 1, 10000, 500,  3, false },
    { "menv_sustain", "Mod Sustain",       "%",  0, 100, 0,      0, false },
    { "menv_release", "Mod Release",       "ms", 0, 10000, 200,  3, false },
    { "menv_a_curve", "Mod A Curve",       "%",  -100, 100, 0,   0, false },
    { "menv_d_curve", "Mod D Curve",       "%",  -100, 100, 50,  0, false },
    { "menv_to",     "Mod Env Dst",       "",   0, kModDstCount - 1, 0, 0, true },
    { "menv_amt",     "Mod Env Amt",       "%",  -100, 100, 50,  0, false },
    // FILTER 2
    { "f2_model",     "F2 Mode",      "",   0, kFilterTotal - 1, kFiltBypass, 0, true },
    { "f2_cutoff",    "F2 Cutoff",    "Hz", 20, 20000, 1000,    1, false },
    { "f2_resonance", "F2 Resonance", "%",  0, 100, 0,          0, false },
    { "f2_drive",     "F2 Drive",     "dB", 0, 24, 0,           0, false },
    { "f2_env",       "F2 Env",       "st", 0, 96, 0,           0, false },
    { "f2_vel",       "F2 Vel",       "%",  0, 100, 0,          0, false },
    { "f2_key",       "F2 Key",       "%",  0, 100, 0,          0, false },
    { "filter_route", "Filt Route",   "",   0, kFilterRouteCount - 1, 0, 0, true },
    // LFO 1..8
    MONO_LFO_CUT("1", "o1_level", "O1 Level", "%", 100), MONO_LFO_CUT("2", "o1_harm", "O1 Harm", "%", 100), MONO_LFO_CUT("3", "o1_timbre", "O1 Timbre", "%", 100),
    MONO_LFO_CUT("4", "o1_morph", "O1 Morph", "%", 100), MONO_LFO_CUT("5", "o1_aux", "O1 Aux", "%", 100), MONO_LFO_CUT("6", "f1_cutoff", "F1 Cutoff", "st", 96), MONO_LFO_CUT("7", "f1_res", "F1 Reso", "%", 100), MONO_LFO_CUT("8", "f1_env", "F1 Env", "st", 96),
    // SFZ: the path of the file, 000 to 119
    MONO_SFZ_10("00"), MONO_SFZ_10("01"), MONO_SFZ_10("02"), MONO_SFZ_10("03"), MONO_SFZ_10("04"), MONO_SFZ_10("05"),
    MONO_SFZ_10("06"), MONO_SFZ_10("07"), MONO_SFZ_10("08"), MONO_SFZ_10("09"), MONO_SFZ_10("10"), MONO_SFZ_10("11"),
    { "sfz_state", "SFZ State", "", 0, kSfzStateMax, 0, 0, true },
    { "song_delay", "Song Delay", "ms", 0, 20, 0, 0, false },
    // OSC 2
    { "o2_level", "O2 Level", "dB", -60, 6.0206f, -60, -1, false },   // -60 = off
    { "o2_semi", "O2 Semi", "st", -12, 12, 0, 0, true }, { "o2_cents", "O2 Cents", "ct", -100, 100, 0, 0, false },   // above osc 1's pitch
    { "o2_sync", "O2 Sync", "", 0, 1, 0, 0, true },
    { "o2_fm", "O2 FM", "%", 0, 100, 0, 0, false }, { "o2_xmod", "O2 X-Mod", "%", 0, 100, 0, 0, false }, { "o2_am", "O2 AM", "%", 0, 100, 0, 0, false },
    MONO_METER("01", 0), MONO_METER("02", 1), MONO_METER("03", 2), MONO_METER("04", 3), MONO_METER("05", 4), MONO_METER("06", 5), MONO_METER("07", 6), MONO_METER("08", 7),
    MONO_METER("09", 8), MONO_METER("10", 9), MONO_METER("11", 10), MONO_METER("12", 11), MONO_METER("13", 12), MONO_METER("14", 13), MONO_METER("15", 14), MONO_METER("16", 15),
    MONO_METER("17", 16), MONO_METER("18", 17), MONO_METER("19", 18), MONO_METER("20", 19), MONO_METER("21", 20), MONO_METER("22", 21), MONO_METER("23", 22), MONO_METER("24", 23),
    { "meters_1", "Meters 1", "", 0, kMeterMax, 24 * kMeterRoom, 0, true }, { "meters_2", "Meters 2", "", 0, kMeterMax, 25 * kMeterRoom, 0, true }, { "meters_3", "Meters 3", "", 0, kMeterMax, 26 * kMeterRoom, 0, true },
    MONO_HUE("01", 0), MONO_HUE("02", 1), MONO_HUE("03", 2), MONO_HUE("04", 3), MONO_HUE("05", 4), MONO_HUE("06", 5), MONO_HUE("07", 6), MONO_HUE("08", 7),
    MONO_HUE("09", 8), MONO_HUE("10", 9), MONO_HUE("11", 10), MONO_HUE("12", 11), MONO_HUE("13", 12), MONO_HUE("14", 13), MONO_HUE("15", 14), MONO_HUE("16", 15),
    // as the decays' curves, which the releases had up to 1.19
    { "amp_r_curve",  "Amp R Curve", "%",  -100, 100, -50, 0, false },
    { "fenv_r_curve", "Flt R Curve", "%",  -100, 100, 50,  0, false },
    { "penv_r_curve", "Pit R Curve", "%",  -100, 100, 60,  0, false },
    { "menv_r_curve", "Mod R Curve", "%",  -100, 100, 50,  0, false },
    { "preset_write", "Preset Write", "", 0, 66, 0, 0, true },
    { "preset_load", "Preset Load", "", 0, 64, 0, 0, true },
    { "scale_key", "Scale Key", "", 0, 11, 0, 0, true },
    { "f1_scale", "F1 Scale", "", 0, kScaleCount - 1, 0, 0, true },
    { "f2_scale", "F2 Scale", "", 0, kScaleCount - 1, 0, 0, true }
};
#undef MONO_LFO_CUT
#undef MONO_SFZ_10
#undef MONO_SFZ
#undef MONO_LFO_F
#undef MONO_LFO_S
#undef MONO_LFO_P
#undef MONO_LFO_A
static_assert(sizeof(kParamInfo) / sizeof(kParamInfo[0]) == kParamCount, "a parameter without its row, or the other way round");

static constexpr int kPresetCount = 32;   // preset slots: MIDI program change 0..31 recalls slot 1..32
static inline bool isPresetParam(int p) { return p != pSaveSlot && p != pSavePreset && p != pVersion && p != pSfzState && p != pSongDelay && !(p >= pMeterFirst && p <= pMeterLast) && p != pPresetWrite && p != pPresetLoad; }

// Beat Sync (unison): how long the beating takes to come round again. While the host plays it is locked to the song position
static constexpr int kDetuneCount = 17;
static const char* const kDetuneNames[kDetuneCount] = {
    "Off", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
    "1/16", "1/16T", "1/32"
};
// in quarter notes, slowest to fastest
static const double kDetuneQuarters[kDetuneCount] = {
    0, 16, 8, 4, 3, 2, 1.5, 4.0 / 3.0, 1, 0.75, 2.0 / 3.0, 0.5, 0.375, 1.0 / 3.0, 0.25, 1.0 / 6.0, 0.125
};

// Cutoff knob: each filter sweeps the range of the original's panel knob, exponential like the hardware.
// p = knob position 0..1. Capped at 20 kHz. The device's value label uses the same formulas.
//   Juno-60:  28 Hz * e^(7.262 p), centre 1.06 kHz (Ultramaster KR-106's fit of the Juno-60 slider, GPL-3.0)
//   Juno-106: the KR-106's table of the Juno-106 slider (firmware DAC -> Hz, measured), as a 5th-order fit
//             of log2(Hz) within 0.3 semitone; 5.7 Hz .. 20 kHz, centre 756 Hz
//   TB-303 (TB-303, TB-303 JC): 120 .. 2394 Hz, centre 536 Hz (top of the Open303 / JC303 knob, floor 120 Hz)
//   SH-101:   268.4 Hz at the centre, 1.2464 octaves per slider unit (0..10), 7 Hz .. 11.55 kHz (bk40 sh101-vcf)
//   MS-20:    50 Hz .. 15 kHz, centre 866 Hz (MS-20 mini spec: LPF cutoff 50 Hz - 15 kHz), exponential
//   Moog: 20 Hz .. 20 kHz, centre 632 Hz
static inline double cutoffKnobHz(int mode, double p)
{
    p = std::clamp(p, 0.0, 1.0);
    double hz;
    switch (mode)
    {
    case kFiltJuno12: case kFiltJuno24: hz = 28.0 * mm::exp(7.262 * p); break;
    case kFiltJuno106:
        hz = mm::exp2(((((-20.02725 * p + 37.656787) * p - 24.540399) * p + 6.543372) * p + 13.452711) * p + 2.534583);
        break;
    case kFiltAcid: case kFiltSpicy: hz = 120.0 * mm::pow(2394.0 / 120.0, p); break;
    case kFiltMS20: hz = 50.0 * mm::pow(300.0, p); break;
    case kFiltSH101: hz = std::clamp(268.4 * mm::exp2(1.2464 * (10.0 * p - 5.0)), 7.0, 11550.0); break;
    default: hz = 20.0 * mm::pow(1000.0, p); break;
    }
    return std::min(hz, 20000.0);
}

static const char* const kRouteNames[kRouteCount] = { "Pre Filter", "Post Filter" };
// every low pass first (the only ones up to 1.0.3), then every band pass, then every high pass
static const char* const kFilterModeNames[kFilterCount + 1] = {
    "Off",
    "Moog 12 LP", "Moog 24 LP", "TB-303 LP", "TB-303 JC LP", "Juno-60 12 LP", "Juno-60 24 LP", "Juno-106 LP", "SH-101 LP", "MS-20 LP",
    "Moog 12 BP", "Moog 24 BP", "TB-303 BP", "TB-303 JC BP", "Juno-60 12 BP", "Juno-60 24 BP", "Juno-106 BP", "SH-101 BP", "MS-20 BP",
    "Moog 12 HP", "Moog 24 HP", "TB-303 HP", "TB-303 JC HP", "Juno-60 12 HP", "Juno-60 24 HP", "Juno-106 HP", "SH-101 HP", "MS-20 HP"
};
static inline const char* filterName(int m) { return m >= kFiltFx ? kFxNames[m - kFiltFx] : kFilterModeNames[m]; }

// Fat = ladder-synth style (rounded, a little saturated), Acid = bass-line style (curved ramp,
// drooping square), Poly = DCO style (clean and exact)
enum Wave { kWaveFatSaw = 0, kWaveFatSquare, kWaveAcidSaw, kWaveAcidSquare, kWavePolySaw, kWavePolySquare, kWaveSHSaw, kWaveSHSquare, kWaveMSSaw, kWaveMSSquare, kWave808Sine, kWaveSine, kWaveCount };
static constexpr int kWaveSfz = kWaveCount + kPlaitsCount, kWaveTotal = kWaveSfz + 1;   // MONO's own waves, then the Plaits models, then the sampler
static_assert(kWaveTotal == 37, "update the range of the wave in kParamInfo");
static const char* const kWaveNames[kWaveCount] = {
    "Moog Saw", "Moog Square", "TB-303 Saw", "TB-303 Square", "Juno-60 Saw", "Juno-60 Square", "SH-101 Saw", "SH-101 Square",
    "MS-20 Saw", "MS-20 Square", "808 Sine", "Sine"
};
static inline const char* waveName(int w) { return w < kWaveCount ? kWaveNames[w] : w == kWaveSfz ? "SFZ" : kPlaitsNames[w - kWaveCount]; }
// 808 Sine: a TR-808 bass drum style sine. Each note starts k808Drop semitones high and falls to its pitch
// (exponential, time constant k808Tau, reaching the note exactly after k808Len). Legato notes don't restart it.
static constexpr double k808Drop = 12.0, k808TauMs = 20.0, k808LenMs = 160.0;
static inline double drop808(double tMs)
{
    if (tMs >= k808LenMs) return 0.0;
    const double end = mm::exp(-k808LenMs / k808TauMs);
    return k808Drop * (mm::exp(-tMs / k808TauMs) - end) / (1.0 - end);
}
enum SubWave { kSubSquare = 0, kSubSine, kSubWaveCount };
static const char* const kSubWaveNames[kSubWaveCount] = { "Square", "Sine" };

enum DriveType {
    kDrvTanh = 0, kDrvDiode, kDrvTube, kDrvTape, kDrvFuzz,
    kDrvScreamer, kDrvTransformer, kDrvHard, kDrvFold, kDrvRectify, kDrvDecapitator,
    kDrvTypeCount
};
static const char* const kDriveTypeNames[kDrvTypeCount] = {
    "Tanh", "Diode", "Tube", "Tape", "Fuzz", "Screamer", "Transformer", "Hard Clip", "Fold", "Rectify", "Decapitator"
};

static constexpr int kOversample = 4;

static inline float dbToGain(float db) { return db <= -59.9f ? 0.0f : mm::pow(10.0f, db * 0.05f); }
static inline double semiToRatio(double st) { return mm::exp2(st / 12.0); }

// ---------------------------------------------------------------- envelope (ADSR)

// Curve c in [-1, 1]. c > 0: fast start, slow end (exponential feel).
// c < 0: slow start, fast end. c = 0: linear. Same shape rule for attack and decay.
static inline float curveShape(float x, float c)
{
    if (std::fabs(c) < 0.001f) return x;
    const float k = c * 9.0f;
    return (1.0f - mm::exp(-k * x)) / (1.0f - mm::exp(-k));
}

// Amp Decay at the top of its range is "inf": the amp envelope holds at full level like a sustain,
// until note off (or, with Ignore Note Off on, until the next note)
static inline bool decayIsInf(float decayMs) { return decayMs >= kAmpDecayInf - 0.5f; }

struct Envelope {
    enum Stage { kIdle, kAttack, kDecay, kSustain, kRelease } stage = kIdle;
    float x = 0.0f;        // progress inside current stage (0..1)
    float value = 0.0f;
    float from = 0.0f;     // where the release started

    void trigger() { stage = kAttack; x = 0.0f; value = 0.0f; }
    void release() { if (stage != kIdle && stage != kRelease) { stage = kRelease; x = 0.0f; from = value; } }
    bool done() const { return stage == kIdle; }

    // times in ms, curves in -1..1, sustain 0..1; oneShot: the release follows the decay
    // by itself; holdAtInf: a decay of kAmpDecayInf never ends (amp envelope only)
    float process(double sr, float attackMs, float decayMs, float sustain, float releaseMs, float aCurve, float dCurve, float rCurve,
                  bool oneShot, bool holdAtInf = false)
    {
        switch (stage)
        {
        case kIdle:
            value = 0.0f;
            break;
        case kAttack:
            if (attackMs <= 0.01f) { stage = kDecay; x = 0.0f; value = 1.0f; break; }
            x += float(1000.0 / (attackMs * sr));
            if (x >= 1.0f) { stage = kDecay; x = 0.0f; value = 1.0f; break; }
            value = curveShape(x, aCurve);
            break;
        case kDecay:
            if (holdAtInf && decayIsInf(decayMs)) { value = 1.0f - (1.0f - sustain) * curveShape(x, dCurve); break; }   // hold where it is
            x += float(1000.0 / (std::max(decayMs, 0.01f) * sr));
            if (x >= 1.0f) { value = sustain; stage = sustain <= 1e-4f ? kIdle : kSustain; break; }
            value = 1.0f - (1.0f - sustain) * curveShape(x, dCurve);
            break;
        case kSustain:
            value = sustain;
            if (oneShot) release();
            break;
        case kRelease:
            x += float(1000.0 / (std::max(releaseMs, kMinRelease) * sr));
            if (x >= 1.0f) { stage = kIdle; value = 0.0f; break; }
            value = from * (1.0f - curveShape(x, rCurve));
            break;
        }
        return value;
    }
    static constexpr float kMinRelease = 3.0f;
};

// ---------------------------------------------------------------- the LFOs' shapes

// The points of an LFO, ready to play. The line that ends at a point bends by the point's curve with the formula of
// Max's function object (the device's editor): above 0 it starts flat and ends steep, below 0 the other way round.
struct LfoShape {
    int n = 0;
    double x[kLfoPoints], y[kLfoPoints], k[kLfoPoints], d[kLfoPoints];   // k: exponent (0 = straight), d: 1 / (e^|k| - 1)
    void set(const float* p)                             // its kLfoPoints parameters
    {
        n = 0;
        for (int i = 0; i < kLfoPoints; ++i)
        {
            const int v = std::clamp(int(p[i] + 0.5f), 0, kLfoPointMax) - 1;
            if (v < 0) continue;
            const double at = double(v / 2121) / kLfoXSteps, bend = (v % 21 - 10) * 0.1;
            x[n] = n ? std::max(x[n - 1], at) : at;
            y[n] = (v % 2121 / 21) * 0.01;
            const double c = std::fabs(bend);
            const double h = c < 0.001 ? 0.0 : mm::pow(c * 1.2, 0.41) * 0.91, e = h / (1.0 - h);
            k[n] = bend < 0.0 ? -e : e;
            d[n] = e > 0.0 ? 1.0 / (mm::exp(e) - 1.0) : 0.0;
            ++n;
        }
    }
    double at(double t) const                             // t: 0..1 across the shape; flat before the first and after the last point
    {
        if (n == 0) return 0.0;
        int i = 0;
        while (i < n && x[i] <= t) ++i;                   // point i is the next one
        if (i == 0) return y[0];
        if (i == n) return y[n - 1];
        double g = (t - x[i - 1]) / (x[i] - x[i - 1]);
        if (k[i] > 0.0) g = (mm::exp(k[i] * g) - 1.0) * d[i];
        else if (k[i] < 0.0) g = 1.0 - (mm::exp(-k[i] * (1.0 - g)) - 1.0) * d[i];
        return y[i - 1] + (y[i] - y[i - 1]) * g;
    }
};

// ---------------------------------------------------------------- filters (run at the oversampled rate)

// Band pass and high pass versions. The resonant core of each model stays as it is (same tuning, same resonance,
// same self-oscillation); only where the signal is taken out changes, as in the pole-mixing filters (Oberheim Xpander):
//   HP: the signal entering the first stage (input minus the resonance feedback, already saturated), then the same
//       number of high-pass poles at the cutoff as the low pass has low-pass poles
//   BP: the output of the first half of the stages, then as many high-pass poles
// Mixing the stage outputs directly gives the same response for small signals, but once the stages saturate the
// bass no longer cancels and leaks through. These poles are linear, so the bass is gone at any drive.
struct HighPoles {
    double s[4] = {0, 0, 0, 0};
    void reset() { s[0] = s[1] = s[2] = s[3] = 0; }
    double process(double x, double G, int n)             // G = g / (1 + g), g = tan(pi fc / sr); n poles
    {
        for (int i = 0; i < n; ++i)
        {
            const double v = (x - s[i]) * G, lp = v + s[i];
            s[i] = lp + v;
            x -= lp;
        }
        return x;
    }
};

// Juno-60: low pass (IR3109 OTA cascade). Ported from the Juno-60 VCF of Hera,
// github.com/jpcima/Hera, Source/VCF/JpcVCF.dsp (Faust), by Jean Pierre Cimalando, ISC License:
//   Permission to use, copy, modify, and/or distribute this software for any purpose with or without
//   fee is hereby granted, provided that the above copyright notice and this permission notice appear
//   in all copies. THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES.
// Structure as in the original: input + feedback -> four stages of (tanh -> TPT one-pole), feedback
// -k * tanh(last stage), and -80 dB noise at each stage input.
// Changes: std::tanh instead of the 128-point table (clamped to the same +-3 range), double precision,
// 12 dB output tapped at stage 2 (feedback still from stage 4), prewarped cutoff, the feedback loop solved
// zero-delay instead of one sample late, k = 4.4 * res instead of 4 * res.
struct JunoFilter {
    double s[4] = {0, 0, 0, 0};
    double y4 = 0;                                        // last stage output, fed back one sample later
    uint32_t noise = 22222;
    void reset() { for (int i = 0; i < 4; ++i) s[i] = pu[i] = 0; y4 = 0; hp.reset(); }
    static double tanh3(double x) { return mm::tanh(std::clamp(x, -3.0, 3.0)); }
    double white()
    {
        noise = noise * 1103515245u + 12345u;
        return double(int32_t(noise)) * (1.0 / 2147483648.0);
    }
    static double T(double x)                             // tanh3(x) / x
    {
        return std::fabs(x) < 1e-6 ? 1.0 : tanh3(x) / x;
    }
    double pu[4] = {0, 0, 0, 0};                          // last sample's stage inputs (for the linearisation)
    HighPoles hp;
    double process(double x, double fc, double res, double sr, bool twelve, int type = kFiltLP)
    {
        // Zero-delay loop: each tanh is replaced by x * T(x) with T taken from the previous sample, which
        // makes the loop linear for this sample and lets it be solved exactly. The original's one-sample
        // feedback delay detuned the resonance flat at high cutoff (20 kHz rang at 15 kHz) and made it
        // self-oscillate ever earlier as the cutoff rose.
        const double g = mm::tan(kPi * std::min(fc, sr * 0.45) / sr);
        const double G = g / (1.0 + g);
        const double k = 4.4 * res;                       // 4 is the edge of self-oscillation; a little past it so it sings
        double a[4], b[4], A = 1.0, B = 0.0;
        for (int i = 0; i < 4; ++i)
        {
            const double t = T(pu[i]);
            a[i] = G * t;
            b[i] = G * t * 1e-4 * white() + (1.0 - G) * s[i];   // pole entry noise (-80 dB)
            A *= a[i];
            B = a[i] * B + b[i];
        }
        const double tf = T(y4);
        const double out4 = (A * x + B) / (1.0 + k * tf * A);
        double u = x - k * tf * out4;
        const double in1 = u;
        double out1 = 0, out2 = 0;
        for (int i = 0; i < 4; ++i)
        {
            pu[i] = u;
            const double y = a[i] * u + b[i];
            s[i] = 2.0 * y - s[i];
            u = y;
            if (i == 0) out1 = y;
            if (i == 1) out2 = y;
        }
        y4 = u;
        if (type == kFiltHP) return hp.process(tanh3(in1), G, twelve ? 2 : 4);
        if (type == kFiltBP) return twelve ? hp.process(out1, G, 1) : hp.process(out2, G, 2);
        return twelve ? out2 : y4;
    }
};

// Fat: Moog-style transistor ladder, solved zero-delay (implicit) so it stays in tune and keeps its
// self-oscillation threshold right up to the top of the cutoff range. Each stage and the input keep
// their tanh; the non-linear terms are linearised around the current state every sample, after
// Teemu Voipio ("mystran"), "Cheap non-linear zero-delay filters", KVR Audio DSP forum, 2012.
// (MONO 0.x used the explicit "Improved" model of D'Angelo & Valimaki here. Its integrator lags at
// high cutoff, which detuned the resonance down to ~9 kHz and let it whistle even at half resonance.)
struct FatFilter {
    static constexpr double kVT2 = 0.624;                 // 2 x thermal voltage: where the stages start to saturate
    double s[4] = {0, 0, 0, 0}, zi = 0;
    HighPoles hp;
    void reset() { for (double& v : s) v = 0; zi = 0; hp.reset(); }
    static double tanhXdX(double x)                       // tanh(x) / x, Pade approximation (exact enough for audio)
    {
        const double a = x * x;
        return ((a + 105.0) * a + 945.0) / ((15.0 * a + 420.0) * a + 945.0);
    }
    double process(double in, double fc, double res, double sr, bool twelve, int type = kFiltLP)
    {
        fc = std::min(fc, sr * 0.45);
        const double f = mm::tan(kPi * fc / sr);
        const double r = 4.25 * res;                      // 4 is the edge of self-oscillation; a little past it so it sings
        const double x = in / kVT2;
        const double ih = 0.5 * (x + zi); zi = x;
        const double t0 = tanhXdX(ih - r * s[3]);
        const double t1 = tanhXdX(s[0]), t2 = tanhXdX(s[1]), t3 = tanhXdX(s[2]), t4 = tanhXdX(s[3]);
        const double g0 = 1.0 / (1.0 + f * t1), g1 = 1.0 / (1.0 + f * t2), g2 = 1.0 / (1.0 + f * t3), g3 = 1.0 / (1.0 + f * t4);
        const double f3 = f * t3 * g3, f2 = f * t2 * g2 * f3, f1 = f * t1 * g1 * f2, f0 = f * t0 * g0 * f1;
        const double y3 = (g3 * s[3] + f3 * g2 * s[2] + f2 * g1 * s[1] + f1 * g0 * s[0] + f0 * x) / (1.0 + r * f0);
        const double xx = t0 * (x - r * y3);
        const double y0 = t1 * g0 * (s[0] + f * xx);
        const double y1 = t2 * g1 * (s[1] + f * y0);
        const double y2 = t3 * g2 * (s[2] + f * y1);
        s[0] += 2.0 * f * (xx - y0);
        s[1] += 2.0 * f * (y0 - y1);
        s[2] += 2.0 * f * (y1 - y2);
        s[3] += 2.0 * f * (y2 - t4 * y3);
        if (type == kFiltHP) return kVT2 * hp.process(mm::tanh(x - r * y3), f / (1.0 + f), twelve ? 2 : 4);
        if (type == kFiltBP) return kVT2 * (twelve ? hp.process(y0, f / (1.0 + f), 1) : hp.process(y1, f / (1.0 + f), 2));
        return kVT2 * (twelve ? y1 : y3);
    }
};

// Acid: TB-303-style diode ladder. Adapted from the TB_303 mode of rosic::TeeBeeFilter in Open303
// (github.com/RobinSchmidt/Open303, Source/DSPCode/rosic_TeeBeeFilter.h/.cpp), MIT License,
// Copyright (c) 2009 Robin Schmidt; the TB_303 mode itself follows mystran & kunn (KVR forum).
//   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
//   associated documentation files, to deal in the Software without restriction, subject to the
//   condition that the above copyright notice and this permission notice shall be included in all
//   copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY.
// Changes: coefficients per sample, lower cutoff floor (20 Hz instead of 200 Hz), soft clip on the input.
struct AcidFilter {
    double y1 = 0, y2 = 0, y3 = 0, y4 = 0;
    double hpX = 0, hpY = 0;                              // one-pole high pass in the feedback path (150 Hz)
    HighPoles hp;
    void reset() { y1 = y2 = y3 = y4 = hpX = hpY = 0; hp.reset(); }
    double process(double in, double fc, double res, double sr, int type = kFiltLP)
    {
        fc = std::clamp(fc, 20.0, std::min(20000.0, sr * 0.3));
        const double wc = 2.0 * kPi * fc / sr;
        const double r = (1.0 - mm::exp(-3.0 * res)) / (1.0 - mm::exp(-3.0));   // resonance skew from Open303
        const double fx = wc * 0.70710678118654752 / (2.0 * kPi);
        const double b0 = (0.00045522346 + 6.1922189 * fx) / (1.0 + 12.358354 * fx + 4.4156345 * (fx * fx));
        double k = fx * (fx * (fx * (fx * (fx * (fx + 7198.6997) - 5837.7917) - 476.47308) + 614.95611) + 213.87126) + 16.998792;
        double g = k * (1.0 / 17.0);
        g = (g - 1.0) * r + 1.0;
        g = g * (1.0 + r);
        k = k * r;
        // feedback high pass (Open303's OnePoleFilter HIGHPASS mode at 150 Hz)
        const double xh = mm::exp(-2.0 * kPi * 150.0 / sr);
        const double fbIn = k * y4;
        hpY = 0.5 * (1.0 + xh) * (fbIn - hpX) + xh * hpY;
        hpX = fbIn;
        const double y0 = mm::tanh(in) - hpY;
        y1 += 2.0 * b0 * (y0 - y1 + y2);
        y2 += b0 * (y1 - 2.0 * y2 + y3);
        y3 += b0 * (y2 - 2.0 * y3 + y4);
        y4 += b0 * (y3 - 2.0 * y4);
        if (type != kFiltLP)
        {
            // the diode ladder's stages load each other, so there is no clean half-way tap: the band pass is the whole
            // ladder followed by two high-pass poles
            const double t = mm::tan(kPi * fc / sr), G = t / (1.0 + t);
            return type == kFiltHP ? hp.process(y0, G, 4) : 1.38 * g * hp.process(y4, G, 2);
        }
        return 1.38 * g * y4;                             // Open303 uses 2 * g; scaled so the pass band sits at 0 dB
    }
};

// SH-101: the SH-101 VCF (IR3109 + diode-limited resonance), with levels fitted to measurements.
// Ported from github.com/bk40-home/sh101-vcf, sh101_vcf.h,
//   Copyright (C) 2026 Kris Bishop (bk40-home), GPL-3.0-only;
// whose structure follows fm-106's fm106_vcf.h (PatttF/fm-106, GPL-3.0).
// Four OTA stages dy/dt = w tanh(x - y) (stage 1 2.9 % lower), feedback through the D30/D31 diode pair,
// output y4 (1 + 0.202 k) as on the 101. Drive, diode level and knee and the resonance curve are the
// fitted values of the original (fit_circuit/params.json, 2026-11-16).
// Changes: double precision, runtime sample rate, coefficients per sample (std::tan/exp2 instead of the
// device series), cutoff in Hz = the frequency it sings at, resonance 0..1 = the RES slider 0..10.
struct SH101Filter {
    static constexpr double kDrive = 0.19918, kClip = 0.51447, kClipSharp = 8.7977, kFwd = 0.202;
    static constexpr double kKMax = 5.8657, kResCurve = 1.14896, kNoise = 1.0e-4;
    static constexpr double kSingSt = 31.0 / 256.0, kStage1St = 125.0 / 256.0;   // semitone offsets
    static constexpr int kTabN = 256;
    static constexpr double kTabW = 8.0;
    double s[4] = {0, 0, 0, 0};
    uint32_t rng = 1;

    static const double* diodeTable()      // D30/D31: v + c sinh(v / vd) = w, stored as v / w
    {
        static double tab[kTabN + 2];
        static bool done = false;
        if (!done)
        {
            const double vd = kClip / kClipSharp;
            const double c = 2.0 * kClip * mm::exp(-kClipSharp);
            double v = 0.0;
            for (int i = 0; i <= kTabN + 1; ++i)
            {
                const double w = i * (kTabW / kTabN);
                for (int it = 0; it < 60; ++it)
                {
                    const double r = v + c * std::sinh(v / vd) - w, d = 1.0 + c / vd * std::cosh(v / vd);
                    double dv = r / d;
                    if (dv > 0.05) dv = 0.05;
                    v -= dv;
                    if (std::fabs(dv) < 1e-12) break;
                }
                tab[i] = i ? v / w : 1.0 / (1.0 + c / vd);
            }
            done = true;
        }
        return tab;
    }
    static double diodeV(double w)
    {
        const double* tab = diodeTable();
        const double a = std::fabs(w);
        double v;
        if (a >= kTabW) v = tab[kTabN] * kTabW;
        else
        {
            const double p = a * (kTabN / kTabW);
            const int i = int(p);
            v = a * (tab[i] + (tab[i + 1] - tab[i]) * (p - i));
        }
        return w < 0 ? -v : v;
    }
    static double tanh5(double t)
    {
        t = std::clamp(t, -1.0, 1.0);
        const double t2 = t * t;
        return t * (1.0 - t2 * (1.0 / 3.0 - t2 * (2.0 / 15.0)));
    }
    SH101Filter() { diodeTable(); }
    HighPoles hp;
    void reset() { s[0] = s[1] = s[2] = s[3] = 0; hp.reset(); }
    double process(double x, double fc, double res, double sr, int type = kFiltLP)
    {
        fc = std::clamp(fc, 7.0, 11550.0);                 // the 101's range
        const double f = fc * mm::exp2(kSingSt / 12.0);  // pole frequency for this singing frequency
        double g[4], G[4], h[4], A = 1.0;
        for (int i = 0; i < 4; ++i)
        {
            const double fi = std::min(i == 0 ? f * mm::exp2(-kStage1St / 12.0) : f, 0.45 * sr);
            g[i] = mm::tan(kPi * fi / sr);
            G[i] = g[i] / (1.0 + g[i]);
            h[i] = 1.0 - G[i];
            A *= G[i];
        }
        const double r = std::clamp(res, 0.0, 1.0);
        const double k = r > 0.0 ? kKMax * mm::pow(r, kResCurve) : 0.0;
        const double outg = (1.0 + kFwd * k) / kDrive;
        rng = rng * 1664525u + 1013904223u;
        x = x * kDrive + double(int32_t(rng)) * (kNoise * 1.7320508 / 2147483648.0);
        const double B = ((h[0] * s[0] * G[1] + h[1] * s[1]) * G[2] + h[2] * s[2]) * G[3] + h[3] * s[3];
        const double y4 = (A * x + B) / (1.0 + A * k);    // zero-delay prediction of the loop
        double u = x - diodeV(k * y4), half = 0.0;
        const double in1 = u;
        for (int i = 0; i < 4; ++i)
        {
            const double d = g[i] * tanh5(h[i] * (u - s[i]));
            const double y = s[i] + d;
            s[i] = y + d;
            u = y;
            if (i == 1) half = y;
        }
        if (type == kFiltHP) return outg * hp.process(mm::tanh(in1), G[1], 4);
        if (type == kFiltBP) return outg * hp.process(half, G[1], 2);
        return u * outg;
    }
};

// Juno-106: the IR3109 + BA662 VCF of Ultramaster KR-106, calibrated against Juno-6 / Juno-106 hardware
// measurements (resonance curve, cutoff compensation, input and self-oscillation levels).
// Ported from github.com/kayrockscreenprinting/ultramaster_kr106, Source/DSP/KR106VCF.h (VCF::ProcessSample),
// GPL-3.0. Changes: double precision; runs at MONO's 4x rate directly (no internal resamplers);
// always the Juno-106 resonance curve; cutoff in Hz.
struct Juno106Filter {
    double mS[4] = {0, 0, 0, 0};
    uint32_t seed = 123456789u;
    double inputEnv = 0, envDecay = 0.999, envSr = 0;
    HighPoles hp;
    void reset() { mS[0] = mS[1] = mS[2] = mS[3] = 0; inputEnv = 0; hp.reset(); }
    static double otaSat(double x)
    {
        if (x > 3.0) return 1.0;
        if (x < -3.0) return -1.0;
        const double x2 = x * x;
        return x * (27.0 + x2) / (27.0 + 9.0 * x2);
    }
    static double otaSatDeriv(double x)
    {
        if (x > 3.0 || x < -3.0) return 0.0;
        const double x2 = x * x, d = 27.0 + 9.0 * x2;
        return 27.0 * (27.0 - 3.0 * x2) / (d * d);
    }
    static double resK(double r)              // ResK_J106: fitted to hardware peak amplitudes
    {
        const double r2 = r * r, r3 = r2 * r, r4 = r2 * r2;
        return 1.24 * (4.7116 * r - 6.5743 * r2 + 13.4633 * r3 - 8.2197 * r4);
    }
    static double freqComp(double k, double frq)
    {
        double lowQ = std::max(1.0, 0.42 * mm::pow(std::max(frq, 1e-6), -0.12));
        const double ld = mm::log(std::max(frq, 1e-6) / 0.012);
        lowQ += 0.20 * mm::exp(-ld * ld);
        const double blend = std::min(k * k * 0.0625, 1.0);
        return lowQ + blend * (1.0 - lowQ);
    }
    static double inputComp(double k, double frq)
    {
        const double q = 0.379 + 0.087 * k;
        const double fg = std::clamp(mm::pow(std::max(frq, 1e-6) * (1.0 / 0.00445), -0.10), 0.65, 1.2);
        return q * fg;
    }
    static double otaScaleForFreq(double frq)
    {
        double scale = 0.35;
        if (frq < 0.005) scale *= std::max(frq / 0.005, 0.15);
        return scale;
    }
    static double nlStage(double& st, double x, double g, double g1, double ota)
    {
        double y = st + g1 * (x - st);
        const double sd = (x - y) * ota;
        const double t = otaSat(sd) / ota;
        const double f = y - st - g * t;
        const double df = 1.0 + g * otaSatDeriv(sd);
        y -= f / df;
        st = 2.0 * y - st;
        return y;
    }
    double process(double input, double fc, double res, double sr, int type = kFiltLP)
    {
        if (sr != envSr) { envSr = sr; envDecay = mm::exp(-1.0 / (0.022 * sr)); }
        // frq: cutoff normalized to Nyquist at the (already 4x) processing rate, as in ProcessSample
        double frq = std::min(2.0 * fc / sr, 0.95);
        double k = resK(std::clamp(res, 0.0, 1.0));
        if (frq > 0.5) k *= std::max(1.0 - (frq - 0.5), 0.5);
        const double fcomp = freqComp(k, frq);
        // adaptive thermal noise: seeds self-oscillation, fades once the filter is busy
        seed = seed * 196314165u + 907633515u;
        const double white = double(seed) / double(0xFFFFFFFFu) * 2.0 - 1.0;
        inputEnv = std::max(std::fabs(input), inputEnv * envDecay);
        const double energy = std::max(inputEnv, std::fabs(mS[0]) + std::fabs(mS[1]) + std::fabs(mS[2]) + std::fabs(mS[3]));
        input += white * 1e-2 / (4.0 * (1.0 + energy * 1000.0));
        const double frqU = frq;
        frq = std::min(frq, 0.85);
        const double g = mm::tan(frq * kPi * 0.5) * fcomp;
        const double g1 = g / (1.0 + g);
        const double G = g1 * g1 * g1 * g1;
        const double S = mS[0] * g1 * g1 * g1 + mS[1] * g1 * g1 + mS[2] * g1 + mS[3];
        const double comp = inputComp(k, frq);
        const double fbScale = 4.20 * std::clamp(k - 2.5, 0.3, 1.0);
        const double fbSig = otaSat(S * fbScale) / fbScale;
        // at MONO's 4x rate the loop gets hotter as the cutoff rises (self-oscillation started at ~62 % resonance
        // at 20 kHz but ~81 % below 2 kHz); trim the feedback so the threshold stays put over the whole range
        const double kfb = k * (1.0 - 1.2 * std::max(0.0, frqU - 0.02));
        const double u = (input * comp - kfb * fbSig) / (1.0 + kfb * G);
        double dfGain = std::max(1.0 / std::sqrt(1.0 + 0.6 * mS[3] * mS[3]), 0.65);
        const double hfFade = std::clamp((0.12 - frq) * 25.0, 0.0, 1.0);
        dfGain = 1.0 - hfFade * (1.0 - dfGain);
        const double g1NL = std::min(g1 / dfGain, 0.98);
        const double gNL = g1NL / (1.0 - g1NL);
        const double ota = otaScaleForFreq(frq);
        const double lp1 = nlStage(mS[0], u, gNL, g1NL, ota);
        const double lp2 = nlStage(mS[1], lp1, gNL, g1NL, ota);
        const double lp3 = nlStage(mS[2], lp2, gNL, g1NL, ota);
        const double lp4 = nlStage(mS[3], lp3, gNL, g1NL, ota);
        const double frqFactor = std::clamp((frqU - 0.02) * 20.0, 0.0, 1.0);
        const double resFactor = std::clamp((k - 2.0) * 0.5, 0.0, 1.0);
        double out = lp4;
        if (type == kFiltHP) out = hp.process(otaSat(u * 0.35) / 0.35, g1NL, 4);   // 0.35: the stages' saturation level above ~500 Hz
        else if (type == kFiltBP) out = hp.process(lp2, g1NL, 2);
        return out * 3.22 * (1.0 - frqFactor * resFactor * 0.5);
    }
};

// MS-20: the Korg 35 low pass of the MS-10 and early MS-20 (a Sallen-Key with its resonance loop through a
// high pass): two one-pole low passes and a one-pole high pass in the feedback, K up to ~2 for self-oscillation.
// Zero-delay (TPT) solution after Will Pirkle, "Virtual Analog (VA) Korg35 Lowpass Filter", App Note AN-5
// (2013); written for MONO from that description. The MS-20's diodes limit the resonance loop (not the input),
// and a tanh input stage gives the bite when driven.
struct MS20Filter {
    static constexpr double kClip = 5.0;                  // level where the loop's diodes start to limit
    double z1 = 0, z2 = 0, z3 = 0;                        // LPF1, LPF2, feedback HPF states
    double fbPrev = 0;                                    // last sample's loop signal (for the diode linearisation)
    HighPoles hp;
    void reset() { z1 = z2 = z3 = 0; fbPrev = 0; hp.reset(); }
    static double T(double x) { return std::fabs(x) < 1e-6 ? 1.0 : mm::tanh(x) / x; }   // tanh(x) / x
    // HP: the Korg 35 high pass, the MS-20's own second filter: the same loop with the roles swapped (a high-pass pole
    // before it, a high pass and a low pass inside), 6 dB/oct like the original, same resonance law.
    // BP: the low pass followed by one high-pass pole, i.e. the MS-20 with both its filters at the same cutoff.
    double process(double x, double fc, double res, double sr, int type = kFiltLP)
    {
        const double g = mm::tan(kPi * std::min(fc, sr * 0.45) / sr);
        const double G = g / (1.0 + g);
        // resonance knob -> loop gain: the Korg 35's peak only rises near K = 2, so the knob is bent so that the
        // squelch grows steadily over its travel; 2.1 at the top self-oscillates
        const double r = std::clamp(res, 0.0, 1.0);
        const double K = 2.05 * (1.0 - mm::pow(1.0 - r, 2));
        // the diodes sit in the loop, not on the input: they limit the resonance, not the signal, so a driven
        // input still squelches. Linearised around last sample's loop level so the loop is solved zero-delay.
        const double Kt = K * T(fbPrev / kClip);
        x = mm::tanh(x);                                  // input stage overdrive
        const double v1 = (x - z1) * G, y1 = v1 + z1; z1 = y1 + v1;
        if (type == kFiltHP)
        {
            const double H = 1.0 - G;                     // u = (x - y1) + Kt * LP(HP(u)), solved for u
            const double u = (x - y1 + Kt * H * (z3 - G * z2)) / (1.0 - Kt * G * H);
            const double v2 = (u - z2) * G, l2 = v2 + z2; z2 = l2 + v2;
            const double v3 = (u - l2 - z3) * G, y3 = v3 + z3; z3 = y3 + v3;
            fbPrev = K * y3;
            return u;
        }
        const double S = z2 * (Kt - Kt * G) / (1.0 + g) - z3 / (1.0 + g);
        const double u = (y1 + S) / (1.0 - Kt * G + Kt * G * G);
        const double v2 = (u - z2) * G, y2 = v2 + z2; z2 = y2 + v2;
        const double fb = Kt * y2;
        fbPrev = K * y2;
        const double v3 = (fb - z3) * G, y3 = v3 + z3; z3 = y3 + v3;
        if (type == kFiltBP) return hp.process(y2, G, 1);
        return y2;
    }
};

// Spicy 303: David Lowenfels' TB-303 diode ladder from JC303 (AGPL-3.0-or-later, jc303/), calibrated to a
// SPICE model of the TB-303 VCF: Stinchcombe's feedback coupling network, the resonance pot law, every diode
// pair's tanh solved per sample (Hi-Fi), and the 303's output network after it.
struct SpicyFilter {
    dfl::DiodeLadderFilter f;
    dfl::TB303OutputNetwork out;
    static constexpr double kGain = 2.5;   // +8 dB: near Acid in level, with headroom for its resonant peaks
    double inHp = 0, sr = 0, lastRes = -1, lastDrive = -100;

    SpicyFilter() { out.setCouplingInFilter(true); }
    void reset() { f.reset(); out.reset(); inHp = 0; }

    // BP / HP: the model's own mode mix of its ladder taps
    double process(double x, double cutoffHz, double res, double fs, double driveDb, int type = kFiltLP)
    {
        f.setMode(0.5 * type);
        if (fs != sr) {
            sr = fs; f.setSampleRate(fs); out.setSampleRate(fs);
            out.setCouplingPole(f.getCouplingPoleHz()); lastRes = -1;
        }
        if (res != lastRes) {
            lastRes = res;   // Open303's resonance skew, which the model undoes to find the pot's rotation
            f.setResonance((1.0 - mm::exp(-3.0 * res)) / (1.0 - mm::exp(-3.0)));
            out.setPot(f.getResonancePot());
        }
        if (driveDb != lastDrive) { lastDrive = driveDb; f.setInputDrive(driveDb); }
        f.setCutoff(cutoffHz);
        // the VCF's input coupling (C17 1u into 222k: 0.72 Hz)
        const double a = 2.0 * M_PI * 0.72 / fs;
        inHp += a * (x - inHp);
        return kGain * out.getSample(f.getSample(x - inHp));
    }
};

// Level of the BP / HP versions, measured on a saw so that switching LP / BP / HP keeps about the same loudness
// (above the bass that BP and HP take away). dB at resonance 0 and 100 %, linear in between, and how much more of
// the filter drive's gain is kept (their saturated signal grows less than the low pass's).
struct TypeTrim { double db0, db1, drive; };
static constexpr TypeTrim kTypeTrim[kFiltModeCount][2] = {   // { BP, HP }
    { { 6, 1, 0.16 },   { 0, 0, 0.20 } },     // Moog 12
    { { 12, 2, 0.16 },  { 0, 0, 0.20 } },     // Moog 24
    { { 16, 15, 0.10 }, { 0, 0, 0.15 } },     // TB-303
    { { 0, -9.5, 0 },   { -5, -14, -0.08 } },    // TB-303 JC
    { { 6, 1, 0 },      { 0, 0, 0.10 } },     // Juno-60 12
    { { 12, 3, 0.05 },  { 0, 0, 0.10 } },     // Juno-60 24
    { { 8, 0, 0.20 },   { 0, -6, 0.20 } },    // Juno-106
    { { 10, 0, 0.35 },  { -1, -5, 0.25 } },   // SH-101
    { { 6, 2, 0 },      { 0, -5, 0 } },       // MS-20
};

struct MultiFilter {
    JunoFilter juno;
    FatFilter fat;
    AcidFilter acid;
    SH101Filter sh101;
    MS20Filter ms20;
    Juno106Filter j106;
    SpicyFilter spicy;
    FxFilters fx;
    int lastMode = -1, lastType = kFiltLP;
    double trimRes = -1.0, trimGain = 1.0;                // BP / HP level, recomputed only when the resonance moves
    double lastDriveDb = 0.0, driveGain = 1.0;            // the drive's gain, recomputed only when the drive moves

    void reset() { juno.reset(); fat.reset(); acid.reset(); sh101.reset(); j106.reset(); spicy.reset(); ms20.reset(); fx.reset(); }

    static double driveComp(double dg, double e) { return dg == 1.0 ? 1.0 : mm::pow(dg, e); }   // no drive: nothing to take back

    // driveDb: filter drive, 0..24 dB. Pushes the signal harder into the model's own non-linearities.
    double process(double x, int mode, double cutoffHz, double res, double sr, double driveDb = 0.0, int type = kFiltLP)
    {
        if (mode != lastMode || type != lastType) { reset(); lastMode = mode; lastType = type; trimRes = -1.0; }
        if (mode == kFiltBypass) return x;
        if (driveDb != lastDriveDb) { lastDriveDb = driveDb; driveGain = mm::pow(10.0, driveDb / 20.0); }
        const double dg = driveGain;
        const double fc = std::max(cutoffHz, 10.0);
        if (mode >= kFiltFx) return fx.process(x * dg, mode - kFiltFx, cutoffHz, res, sr) * driveComp(dg, -0.6) * 0.65;     // as loud as the others
        // level: each model saturates differently, so each takes back a different share of the drive
        // (measured so the knob keeps about the same loudness; self-oscillation is not squashed)
        double y = x, comp = 1.0, keep = 0.0;
        if (type != kFiltLP)
        {
            const TypeTrim& t = kTypeTrim[mode - 1][type - 1];
            keep = t.drive;
            if (res != trimRes) { trimRes = res; trimGain = mm::pow(10.0, (t.db0 + (t.db1 - t.db0) * res) / 20.0); }
        }
        switch (mode)
        {
        case kFiltJuno12: case kFiltJuno24:
            y = juno.process(x * dg, fc, res, sr, mode == kFiltJuno12, type);
            comp = driveComp(dg, -0.22 + keep);
            break;
        case kFiltFat12: case kFiltFat24:
            y = 2.0 * fat.process(0.5 * x * dg, fc, res, sr, mode == kFiltFat12, type);
            comp = driveComp(dg, -0.42 + keep);
            break;
        case kFiltAcid:
            y = acid.process(0.7 * x * dg, fc, res, sr, type) / 0.7;
            comp = driveComp(dg, -0.35 + keep);
            break;
        case kFiltMS20:
        {
            y = ms20.process(0.7 * x * dg, fc, res, sr, type) / 0.7;
            // the Korg 35 keeps its bass as resonance rises (the ladders lose 7..9 dB of it), and its input stage
            // lifts the quiet parts when driven: trim both so it sits with the other models at the same settings.
            // Output level only: the squelch and self-oscillation are unchanged.
            const double r = std::clamp(res, 0.0, 1.0);
            const double fd = std::max(driveDb, 0.0);
            const double resDb = -10.0 * (1.0 - (1.0 - r) * (1.0 - r)) * (1.0 - 0.5 * fd / 24.0);
            const double drvDb = -3.5 * (1.0 - mm::exp(-fd / 6.0));
            comp = driveComp(dg, -0.25 + keep) * mm::pow(10.0, (resDb + drvDb) / 20.0);
            break;
        }
        case kFiltSH101:
            y = sh101.process(x * dg, fc, res, sr, type);
            comp = driveComp(dg, -0.95 + keep);
            break;
        case kFiltJuno106:
            y = j106.process(x * dg, fc, res, sr, type);
            comp = driveComp(dg, -0.97 + keep);
            break;
        case kFiltSpicy:
            // the model has its own drive (to +16 dB) and level makeup
            y = spicy.process(x, fc, res, sr, driveDb * (16.0 / 24.0), type);
            break;
        }
        return type == kFiltLP ? y * comp : y * comp * trimGain;
    }
};

// ---------------------------------------------------------------- oscillator (runs at the oversampled rate)

// PolyBLEP residual for a jump of +2 at t = 0 (t = phase since the jump, in cycles; dt = phase step)
static inline double polyBlep(double t, double dt)
{
    if (t < dt) { t /= dt; return t + t - t * t - 1.0; }
    if (t > 1.0 - dt) { t = (t - 1.0) / dt; return t * t + t + t + 1.0; }
    return 0.0;
}
static inline double wrap1(double x) { return x - mm::floor(x); }

// Phase convention: 0 = rising zero crossing. The saw ramps through 0 at phase 0 and resets at 0.5;
// the square jumps up at 0 and down at the duty point.
static inline double blepSaw(double p, double dt)
{
    return 2.0 * wrap1(p + 0.5) - 1.0 - polyBlep(wrap1(p + 0.5), dt);
}
static inline double blepSquare(double p, double dt, double duty)
{
    double y = p < duty ? 1.0 : -1.0;
    y += polyBlep(p, dt);
    y -= polyBlep(wrap1(p - duty), dt);
    return y;
}
// pulse of width duty with its DC removed (AC coupled, as a VCO output): average 0 at any width
static inline double pulse(double p, double dt, double duty)
{
    return blepSquare(p, dt, duty) - (2.0 * duty - 1.0);
}

struct OscState {
    double phase = 0, subPhase = 0;   // in cycles, 0..1
    double lp = 0, lp2 = 0, hp = 0;   // per-model shaping filters
    bool given = false; double raw = 0;   // hard sync has just started its cycle over, or is about to: the wave before the filters is this
    double base = 0, was = 0;         // hard sync with FM: how far the FM had gone when the cycle started, and the phase before this one
    void resetFilters() { lp = lp2 = hp = 0; base = was = 0; }
};

static inline double onePoleTPT(double& st, double x, double G)
{
    const double v = (x - st) * G; const double y = v + st; st = y + v; return y;
}
static inline double coefG(double hz, double sr)
{
    const double g = mm::tan(kPi * std::min(hz, sr * 0.45) / sr);
    return g / (1.0 + g);
}

struct Oscillator {
    // exponential "capacitor" ramp of the Acid saw: shape(r) = (1 - e^-kr) / (1 - e^-k), DC removed
    static constexpr double kAcidK = 1.6;
    double acidNorm, acidDc;
    double gFat = 0, gFatSq = 0, gAcidRound = 0;   // fixed shaping filters (set per sample rate)
    double gSHReset = 0, gSHEdge = 0, gSHCouple = 0;
    double gMSReset = 0, gMSEdge = 0, gMSCouple = 0;

    Oscillator()
    {
        acidNorm = 1.0 / (1.0 - mm::exp(-kAcidK));
        const double mean = (1.0 - (1.0 - mm::exp(-kAcidK)) / kAcidK) * acidNorm;
        acidDc = 2.0 * mean - 1.0;
    }

    void setSampleRate(double osSr)
    {
        gFat = coefG(9000.0, osSr);
        gFatSq = coefG(5000.0, osSr);
        gAcidRound = coefG(3500.0, osSr);
        gSHReset = coefG(14000.0, osSr);
        gSHEdge = coefG(20000.0, osSr);
        gSHCouple = coefG(8.0, osSr);
        gMSReset = coefG(11000.0, osSr);
        gMSEdge = coefG(16000.0, osSr);
        gMSCouple = coefG(25.0, osSr);
    }

    // the wave before the shaping filters, with its own steps smoothed
    static bool isSaw(int wave) { return wave == kWaveFatSaw || wave == kWavePolySaw || wave == kWaveSHSaw || wave == kWaveMSSaw; }
    double raw(int wave, double p, double dt, double duty) const
    {
        switch (wave)
        {
        case kWaveAcidSaw: { const double r = wrap1(p + 0.5); return 2.0 * (1.0 - mm::exp(-kAcidK * r)) * acidNorm - 1.0 - acidDc - polyBlep(r, dt); }
        case kWave808Sine: return mm::tanh(0.8 * mm::sin(2.0 * kPi * p)) / mm::tanh(0.8);
        case kWaveSine:    return mm::sin(2.0 * kPi * p);
        default:           return isSaw(wave) ? blepSaw(p, dt) : pulse(p, dt, duty);
        }
    }

    // main waveform; hz = current frequency (for the pitch-tracking droop of the Acid square)
    // duty: square width (always 0.5 now; kept for the helper); DC from the width is removed
    double main(OscState& o, int wave, double dt, double hz, double osSr, double duty = 0.5) const
    {
        const double x = o.given ? o.raw : raw(wave, o.phase, dt, duty);
        switch (wave)
        {
        default:
        case kWaveFatSaw:         // slightly rounded and saturated ramp
        {
            const double y = onePoleTPT(o.lp, x, gFat);
            return mm::tanh(1.1 * y) / mm::tanh(1.1);
        }
        case kWaveFatSquare:      // soft edges, gently clipped tops
        {
            const double y = onePoleTPT(o.lp, x, gFatSq);
            return mm::tanh(1.3 * y) / mm::tanh(1.3);
        }
        case kWaveAcidSaw:        // curved (capacitor charge) ramp with a sharp reset
            return x / (1.0 + acidDc);   // peak back to 1
        case kWaveAcidSquare:     // square made from the saw: rounded edges and tops that sag between edges
        {
            const double sq = onePoleTPT(o.lp, x, gAcidRound);
            const double low = onePoleTPT(o.hp, sq, coefG(std::max(1.0, 0.15 * hz), osSr));
            return (sq - low) * 0.8;
        }
        case kWavePolySaw:        // clean, exact digital-controlled ramp
        case kWavePolySquare:
            return x;
        // SH-101 VCO, after the structure of palmereta's at101v Vco101 (AGPL-3.0): one rising ramp core;
        // the pulse is a comparator on that same ramp, and both leave through the VCO's AC coupling.
        // Added here: the integrator's reset is not instant (a ~0.6 us discharge, a one-pole at 14 kHz on
        // the ramp), and the comparator edges slew a little (a one-pole at 20 kHz).
        case kWaveSHSaw:
        {
            const double y = onePoleTPT(o.lp, x, gSHReset);
            return y - onePoleTPT(o.hp, y, gSHCouple);
        }
        case kWaveSHSquare:
        {
            const double y = onePoleTPT(o.lp, x, gSHEdge);
            return y - onePoleTPT(o.hp, y, gSHCouple);
        }
        // MS-20 VCO: a ramp core with a slower reset than the SH-101's, the square from a comparator on it,
        // both leave through a higher AC-coupling corner (25 Hz), which makes the square's tops tilt on low notes.
        case kWaveMSSaw:
        {
            const double y = onePoleTPT(o.lp, x, gMSReset);
            return y - onePoleTPT(o.hp, y, gMSCouple);
        }
        case kWaveMSSquare:
        {
            const double y = onePoleTPT(o.lp, x, gMSEdge);
            return y - onePoleTPT(o.hp, y, gMSCouple);
        }
        case kWave808Sine:        // TR-808 bass drum style: a sine, gently rounded at the peaks (the pitch drop is in render)
        case kWaveSine:           // pure sine at the note's pitch: no harmonics, no pitch drop
            return x;
        }
    }

    // Hard sync: the wave starts over whenever the cycle of the oscillator it follows does. master: where that one is, step: how far it
    // goes in a sample, ratio: this one's pitch against it. The place in the cycle follows from that, so nothing can drift. The jump at the
    // start is rounded over the sample before and after it, like the wave's own ones (which are left out there)
    // fm: how far FM has moved it, in cycles, and fmStep: by how much in this sample
    double synced(OscState& o, int wave, double master, double step, double ratio, double hz, double osSr, double fm = 0.0, double fmStep = 0.0) const
    {
        const double dt = std::min(std::fabs(step * ratio + fmStep), 0.5);
        const bool bent = fm != 0.0 || o.base != 0.0;
        if (master < step) o.base = fm;
        o.phase = wrap1(master * ratio + fm - o.base);
        const bool after = master < step, before = !after && master + step >= 1.0;
        if (after || before)
        {
            const double t = after ? master / step : (master - 1.0) / step;
            const double jump = raw(wave, 0.0, 0.0, 0.5) - raw(wave, bent ? (after ? o.was : o.phase) : wrap1((after ? master - step + 1.0 : master) * ratio), 0.0, 0.5);
            o.raw = raw(wave, o.phase, 0.0, 0.5) + 0.5 * jump * (after ? t + t - t * t - 1.0 : t * t + t + t + 1.0);
            o.given = true;
        }
        const double y = main(o, wave, dt, hz, osSr);
        o.given = false; o.was = o.phase;
        return y;
    }

    // sub oscillator: one octave down, phase locked to the main oscillator
    static double sub(const OscState& o, int subWave, double dtSub)
    {
        if (subWave == kSubSine) return mm::sin(2.0 * kPi * o.subPhase);
        return blepSquare(o.subPhase, dtSub, 0.5);
    }

    static void advance(OscState& o, double dt)
    {
        o.phase += dt;        if (o.phase >= 1.0) o.phase -= mm::floor(o.phase);
        o.subPhase += 0.5 * dt; if (o.subPhase >= 1.0) o.subPhase -= mm::floor(o.subPhase);
    }
};

static inline double noteHz(double note) { return 440.0 * mm::exp2((note - 69.0) / 12.0); }

// ---------------------------------------------------------------- saturation models (run at the oversampled rate)

// drive tone after the saturator. darker: 12 dB/oct low pass sweeping down; brighter: high shelf boost.
struct ToneShelf {
    double s = 0, a = 0, b = 0;
    void reset() { s = a = b = 0; }
    static double pole(double& st, double x, double G) { const double v = (x - st) * G; const double y = v + st; st = y + v; return y; }
    // gShelf: one-pole coefficient of the 1.5 kHz shelf, boost: linear high gain (>= 1)
    // gLp: coefficient of the darkening low pass, dark: true when the low pass is in use
    double process(double x, double gShelf, double boost, double gLp, bool dark)
    {
        if (dark) x = pole(b, pole(a, x, gLp), gLp);
        if (boost > 1.0000001) { const double lp = pole(s, x, gShelf); x = lp + (x - lp) * boost; }
        return x;
    }
};

struct OnePole {               // one-pole low pass, zero-delay (TPT)
    double s = 0;
    void reset() { s = 0; }
    double lp(double x, double hz, double sr)
    {
        const double g = mm::tan(kPi * std::min(hz, sr * 0.45) / sr);
        const double G = g / (1.0 + g);
        const double v = (x - s) * G;
        const double y = v + s;
        s = y + v;
        return y;
    }
};

struct Saturator {
    OnePole a, b;              // model filters
    double dcx = 0, dcy = 0;   // DC blocker
    double prev = 0;           // tape memory
    double hpx = 0, hpy = 0;   // the high pass before the Decapitator

    void reset() { a.reset(); b.reset(); dcx = dcy = prev = hpx = hpy = 0; }

    double dcBlock(double x, double sr, double hz = 10.0)
    {
        const double R = 1.0 - (2.0 * kPi * hz / sr);
        const double y = x - dcx + R * dcy;
        dcx = x; dcy = y;
        return y;
    }

    float process(float xf, float driveDb, int type, double sr)
    {
        if (driveDb <= 0.0f) return xf;
        const double x = xf;
        const double g = mm::pow(10.0, driveDb * 0.05);
        const double wet = std::min(driveDb / 3.0, 1.0);   // smooth fade-in from 0 dB
        const double u = g * x;
        double y;
        switch (type)
        {
        default:
        case kDrvTanh:
            y = mm::tanh(u);
            break;
        case kDrvDiode:        // asymmetric diode pair (exponential knees)
            y = u >= 0.0 ? (1.0 - mm::exp(-u)) : -0.8 * (1.0 - mm::exp(1.25 * u));
            y = dcBlock(y, sr);
            break;
        case kDrvTube:         // biased triode-like curve: even harmonics
        {
            const double bias = 0.35;
            y = (mm::tanh(u + bias) - mm::tanh(bias)) / (1.0 - mm::tanh(bias) * mm::tanh(bias));
            y = (y >= 0.0 ? y : y * 0.85);
            y = dcBlock(mm::tanh(y), sr);
            break;
        }
        case kDrvTape:         // soft arctan with a little hysteresis feedback and head-loss low pass
        {
            const double in = u - 0.25 * prev;
            const double sat = (2.0 / kPi) * std::atan(in * kPi * 0.5);
            prev = sat;
            y = a.lp(sat * 1.15, 11000.0, sr);
            break;
        }
        case kDrvFuzz:         // transistor fuzz: soft positive clip, hard negative clip, low-level gating
        {
            y = u >= 0.0 ? 0.6 * mm::tanh(u * 2.5 / 0.6) : std::max(u * 1.5, -1.0);
            const double gate = (u * u) / (u * u + 0.0004);
            y = dcBlock(y * gate, sr);
            break;
        }
        case kDrvScreamer:     // mid-hump overdrive: lows stay clean, mids/highs go through a diode clipper
        {
            const double low = a.lp(x, 720.0, sr);
            const double high = x - low;
            const double clipped = mm::tanh(1.6 * g * high) / 1.6;
            y = b.lp(low + clipped, 6000.0, sr);
            break;
        }
        case kDrvTransformer:  // saturates the low end, highs pass with mild colour
        {
            const double low = a.lp(x, 150.0, sr);
            const double high = x - low;
            y = mm::tanh(g * low) + mm::tanh(std::sqrt(g) * high) / std::sqrt(std::sqrt(g));
            break;
        }
        case kDrvHard:
            y = std::clamp(u, -1.0, 1.0);
            break;
        case kDrvFold:         // sine wavefolder
            y = mm::sin(u * kPi * 0.5);
            break;
        case kDrvRectify:      // full-wave rectifier (octave up), mixed with the saturated signal
            y = dcBlock(0.5 * mm::tanh(u) + std::fabs(mm::tanh(u)), sr);
            break;
        case kDrvDecapitator:  // Hugo's DRIVE_Decapitator device: high pass, gain, bias, tanh, high pass, level. Its 0..100 are the 0..36 dB here
        {
            const double d = std::min(driveDb / 0.36, 100.0), over25 = 2.0 * std::max(d - 25.0, 0.0), over50 = 2.0 * std::max(d - 50.0, 0.0);
            const double gain = mm::pow(10.0, (-2.12476476 + 0.37164310 * d + 0.01044788 * over25 - 0.10140034 * over50) * 0.05);
            const double bias = -0.219 - 0.00104 * d - 0.00282 * over25 + 0.00974 * over50, level = 0.809 - 0.00264 * d + 0.00006 * over25 + 0.0009 * over50;
            hpy = x - hpx + (1.0 - 2.0 * kPi * 28.08 / sr) * hpy; hpx = x;
            y = level * dcBlock(mm::tanh(gain * hpy + bias) - mm::tanh(bias), sr, 17.31);      // without the bias's own offset a note doesn't start with a click
            break;
        }
        }
        return float(x + (y - x) * wet);
    }
};

// RBJ peaking EQ ("bell"), transposed direct form II
struct Bell {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void reset() { z1 = z2 = 0; }
    void set(double hz, double gainDb, double q, double sr)
    {
        const double A = mm::pow(10.0, gainDb / 40.0);
        const double w0 = 2.0 * kPi * std::clamp(hz, 10.0, sr * 0.45) / sr;
        const double alpha = mm::sin(w0) / (2.0 * std::max(q, 0.05));
        const double c = std::cos(w0);
        const double a0 = 1.0 + alpha / A;
        b0 = (1.0 + alpha * A) / a0; b1 = -2.0 * c / a0; b2 = (1.0 - alpha * A) / a0;
        a1 = -2.0 * c / a0;          a2 = (1.0 - alpha / A) / a0;
    }
    double process(double x)
    {
        const double y = b0 * x + z1;
        z1 = b1 * x - a1 * y + z2;
        z2 = b2 * x - a2 * y;
        return y;
    }
};

// 4x decimator: windowed-sinc FIR (127 taps, Kaiser) evaluated once per output sample
struct Decimator {
    static constexpr int kTaps = 127;
    double h[kTaps];
    double buf[2 * kTaps] = {};
    int pos = 0;

    static double besselI0(double x)
    {
        double sum = 1.0, term = 1.0;
        for (int k = 1; k < 30; ++k) { term *= (x / (2.0 * k)) * (x / (2.0 * k)); sum += term; }
        return sum;
    }

    Decimator()
    {
        const double fc = 0.45 / kOversample;      // cut-off in cycles per oversampled sample
        const double beta = 8.0;
        const int M = kTaps - 1;
        double sum = 0;
        for (int i = 0; i < kTaps; ++i)
        {
            const double n = i - M / 2.0;
            const double sinc = (n == 0.0) ? 2.0 * fc : mm::sin(2.0 * kPi * fc * n) / (kPi * n);
            const double r = 2.0 * i / M - 1.0;
            const double w = besselI0(beta * std::sqrt(std::max(0.0, 1.0 - r * r))) / besselI0(beta);
            h[i] = sinc * w;
            sum += h[i];
        }
        for (double& v : h) v /= sum;
    }

    void reset() { std::memset(buf, 0, sizeof(buf)); pos = 0; }

    void push(double x)
    {
        buf[pos] = buf[pos + kTaps] = x;
        if (++pos == kTaps) pos = 0;
    }

    double output() const
    {
        const double* b = buf + pos;          // oldest .. newest
        double acc = 0;
        for (int i = 0; i < kTaps; ++i) acc += h[i] * b[kTaps - 1 - i];
        return acc;
    }
};

struct LfoNow { double pos = 0, slip = 0; float raw = 0, out = 0, depth = 1; };   // for a note. pos in cycles since it started; slip: how far LFO Time has it from its place in the song; raw: value; out: smoothed; depth: Delay and Rise, 0..1

// Hard sync for a sound that can't start over at any moment: it runs on, and is heard a little later, by as much as it takes for a cycle of
// it to begin where one of the oscillator it follows does. With each cycle of that one the delay is another
struct SyncLine {
    static constexpr int kSize = 16384;        // a power of 2
    double lag = 0, next = 0;                  // samples; now, and after the coming jump
    float jump = 0; bool due = false;
    int count = 0; unsigned at = 0;            // samples since it is in use
    void clear() { lag = next = 0; jump = 0; due = false; count = 0; at = 0; }
    float read(const float* r, double back) const
    {
        const double p = back + 1.0; const int i = int(p); const float f = float(p - i);
        const auto x = [&](int k) { return i + k >= count ? 0.0f : r[(at - unsigned(i + k)) & (kSize - 1)]; };
        const float a = x(-1), b = x(0), c = x(1), d = x(2);
        return b + 0.5f * f * (c - a + f * (2.0f * a - 5.0f * b + 4.0f * c - d + f * (3.0f * (b - c) + d - a)));
    }
    // x: the sound's next sample, phase and dt: its place in its cycle; master and step: the same of the oscillator it follows
    float step_(float* r, float x, double phase, double dt, double master, double step)
    {
        ++at; r[at & (kSize - 1)] = x; if (count < kSize) ++count;
        float y;
        if (master < step && due)
        {
            const float t = float(master / step);
            lag = next; due = false;
            y = read(r, lag) + 0.5f * jump * (t + t - t * t - 1.0f);
        }
        else y = read(r, lag);
        if (master + step >= 1.0 && !due)
        {
            const double t = (master - 1.0) / step;
            double begun = wrap1(phase - t * dt);
            if (begun > 0.9999) begun = 0.0;
            next = std::min(begun / std::max(dt, 1e-6), double(std::max(0, std::min(count, kSize) - 4)));
            jump = read(r, next) - y; due = true;
            y += 0.5f * jump * float(t * t + t + t + 1.0);
        }
        return y;
    }
};

struct Voice {
    bool active = false;
    int note = 0;
    double lastBend = 0;       // bend (st) applied to this voice on the last sample
    int channel = 0;           // MIDI channel of the note (0..15): its pitch bend bends this voice (MPE)
    double glideFrom = 0;      // legato glide: pitch moves from glideFrom to note (in semitones)
    double glidePos = 1.0;     // 0..1, 1 = arrived
    float vel = 1.0f;          // the loudest oscillator's velocity (each has its Vel Sens)
    float velNorm = 1.0f;      // raw MIDI velocity 0..1
    OscState osc[kOscs];
    float oscVel[kOscs] = {1};   // each oscillator's velocity against the loudest's
    OscState uni[kOscs][kUniMax - 1]; // unison copies: only their shaping filters and current phase
    double uniLead[kOscs][kUniMax - 1] = {};   // how far each copy has moved away from its oscillator, in cycles (Detune and Drift)
    double uniInc[kUniMax - 1] = {};    // and how much further it moves per cycle of osc 1
    double uniOff[kUniMax - 1] = {};    // phase offset now: Uni Phase and, in Beat Sync, the beating
    float uniGain[kUniMax - 1] = {};    // level of each copy now
    float uniNorm = 1.0f;               // takes the level the copies add back out
    int wave = 0;               // what it plays: the wave that is chosen, and what the matrix makes of it
    int model() const { return wave >= kWaveSfz ? -1 : wave - kWaveCount; }      // the Plaits model, below 0 = none
    PlaitsReader plaits[kOscs]; // for the oscillators that play a Plaits wave
    // unison of a Plaits wave: every copy is a model of its own
    struct PlaitsCopy
    {
        PlaitsReader out;
        bool live = false;      // it plays, or waits to
        double wait = 0;        // seconds until it starts (the struck models, whose phase is a matter of when they start)
        double lead = 0;        // how far ahead of osc 1 its model is, in cycles; it is kept where uniLead and uniOff want it
    };
    PlaitsCopy plaitsUni[kOscs][kUniMax - 1];
    int plaitsUniModel[kOscs] = { -1, -1 };    // the model they play
    bool plaitsAligned[kOscs] = {}; // the oscillator's model started at the oscillator's phase, so the copies know where it is
    SfzVoice sfz[kOscs];       // for the SFZ shape
    SyncLine line[kUniMax];    // hard sync of osc 2 and its copies, for the shapes that can't start over at any moment (Plaits, SFZ)
    bool locked = false;       // Osc Phase isn't free: the oscillator started over when it left 0 (or with the note) ...
    double turn = 0;           // ... and is this far ahead since, in cycles
    double ahead = 0;          // Osc Phase: what is still to come of an LFO's step, which is rounded; the restart doesn't wait for it
    double fm[kOscs] = {}, owed[kOscs] = {};    // how far FM (osc 2) and X-MOD (osc 1) have moved the oscillators, in cycles; see bend() in render
    double other = 0, otherDt = 0;              // osc 2's last sample, before its level, and its step: what X-MOD takes
    bool alone = true, restarted = false;
    float lastOsc = 0, heal = 0;    // a restart during a note: the step it makes, fading out
    Envelope amp, fenv, penv, menv;
    MultiFilter filter[kFilters];
    double snapAt[kFilters] = {}; bool snapping[kFilters] = {};      // scale snap: where the cutoff is on its way to a note, log2 of Hz
    float choke = 1.0f;        // fades to 0 when stolen
    bool choking = false;
    int silentCount = 0;
    uint64_t age = 0;
    float random = 0.0f;       // mod source Random: -1..1, drawn at note on
    float mod[kModDstCount] = {};   // mod matrix: what is added to each destination now (0 when nothing is routed)
    LfoNow lfo[kLfos];
    double lfoMs = 0;          // time since the note started, for the LFOs' Delay and Rise
    float lfoGain[kOscs] = {1}; // what the LFOs make of the oscillators' levels
    double t808Ms = 0;         // time since the note started, for the 808 Sine pitch drop
    Saturator sat;
    ToneShelf tone;
    // Poly: what the notes share in the mono modes, each has for itself
    int player = 0;            // its set of Plaits models
    double bendS = 0;          // smoothed bend
    float polyPressure = 0, sWheel = 0, sPressure = 0, sSlide = 0;
    float place = 0, pan = 0;  // its place in the chord, -1 (left) .. 1 (right), and where it sounds now
    bool fresh = true;         // no sample made yet
    bool released() const { return amp.stage == Envelope::kRelease; }
    bool sounding() const { return active && !choking && !amp.done(); }
};

// ---------------------------------------------------------------- engine

// ---- what the device's needles show: a destination of the matrix and the knob that has it. The knob's travel is its parameter's, but the
// device draws levels and cutoffs in curves of its own
struct Meter { int dst, param; };
static const Meter kMeters[] = {
    { kDstPitch, pTune }, { kDstOscLevel, pOscLevel }, { kDstO2Level, pO2Level }, { kDstO2Tune, pO2Semi }, { kDstSubLevel, pSubLevel },
    { kDstO1Harm, pO1Harm }, { kDstO1Timbre, pO1Timbre }, { kDstO1Morph, pO1Morph }, { kDstO1Aux, pO1Aux }, { kDstOsc1Phase, pOscPhase },
    { kDstUniPhase, pUniPhase }, { kDstUniDetune, pUniDetune }, { kDstUniBlend, pUniBlend }, { kDstGlide, pGlide }, { kDstSpread, pSpread },
    { kDstCutoff, pCutoffHz }, { kDstResonance, pResonance }, { kDstFilterDrive, pFilterDrive }, { kDstFilterEnv, pFilterEnvAmt }, { kDstFilterKey, pFilterKeyTrack }, { kDstFilterVel, pFilterVel },
    { kDstCutoff2, pF2Cutoff }, { kDstResonance2, pF2Resonance }, { kDstFilter2Drive, pF2Drive }, { kDstFilter2Env, pF2Env }, { kDstFilter2Key, pF2Key }, { kDstFilter2Vel, pF2Vel },
    { kDstDrive, pDrive }, { kDstDriveTone, pDriveTone }, { kDstVolume, pOutput }, { kDstMud, pBellGain },
    { kDstAmpAttack, pAmpAttack }, { kDstAmpDecay, pAmpDecay }, { kDstAmpSustain, pAmpSustain }, { kDstAmpRelease, pAmpRelease },
    { kDstFilterAttack, pFAttack }, { kDstFilterDecay, pFDecay }, { kDstFilterSustain, pFSustain }, { kDstFilterRelease, pFRelease },
    { kDstPitchAttack, pPAttack }, { kDstPitchDecay, pPDecay }, { kDstPitchSustain, pPSustain }, { kDstPitchRelease, pPRelease }, { kDstPitchDepth, pPitchDepth },
    { kDstO2Fm, pO2Fm }, { kDstO2Xmod, pO2Xmod }, { kDstO2Am, pO2Am }
};
static constexpr int kMeterCount = int(sizeof(kMeters) / sizeof(kMeters[0]));
static_assert(kMeterCount <= 2 * kMeterPairs, "more meters than places");
static inline float meterPlace(int i, float x)
{
    const int p = kMeters[i].param; const ParamInfo& q = kParamInfo[p];
    const float lo = p == pCutoffHz ? 5.0f : q.min, e = q.taper < 0 ? 0.1379f : p == pCutoffHz || p == pF2Cutoff ? 4.0f : q.taper > 1 ? q.taper : 1.0f;
    return std::pow(std::clamp((x - lo) / (q.max - lo), 0.0f, 1.0f), 1.0f / e);
}
class Engine;
// How they get to the device: it asks for parameters. Each has two needles in it, 0..99 for the knob's travel and 100 for "not to be seen", and
// its own number in the higher digits, so an answer says which one it is. The next ones are bits: which of the others are worth asking for. The
// last ones have the colours, three needles in each: what moves the knob the most, going by the amounts that are set, so that a colour stays.
enum MeterHue { kHueOther = 0, kHueLfo1, kHueAmpEnv = kHueLfo1 + kLfos, kHueFilterEnv, kHuePitchEnv, kHueModEnv, kHueCount };
static_assert(kHueCount == 13 && 3 * kMeterHues >= 2 * kMeterPairs, "the colours don't fit");
static inline int hueOf(int src)
{
    return src == kSrcAmpEnv ? kHueAmpEnv : src == kSrcFilterEnv ? kHueFilterEnv : src == kSrcPitchEnv ? kHuePitchEnv : src == kSrcModEnv ? kHueModEnv : kHueOther;
}
struct Meters {
    float since = 0; int stays[kMeterPairs] = {};
    void now(const Engine& e, float* params);
    // seconds: the time that has passed. 25 times a second is as often as the device asks
    void passed(double seconds, const Engine& e, float* params) { since += float(seconds); if (since >= 0.04f) { since = std::min(since - 0.04f, 0.04f); now(e, params); } }
};

class Engine {
public:
    float params[kParamCount];

    Engine()
    {
        for (int i = 0; i < kParamCount; ++i) params[i] = kParamInfo[i].def;
    }

    void setSampleRate(double sr) { fSr = sr; fOsc.setSampleRate(sr * kOversample); for (auto& v : fVoices) for (MultiFilter& f : v.filter) f.fx.setSampleRate(sr * kOversample); reset(); }

    void reset()
    {
        for (auto& v : fVoices) { v.active = false; for (MultiFilter& f : v.filter) f.reset(); v.sat.reset(); }
        fDec.reset();
        fBell.reset();
        fWide = false; fSame = 0;
        fSmoothInit = false;
        fLines.assign(size_t(kMaxVoices) * kUniMax * SyncLine::kSize, 0.0f);
        for (int o = 0; o < kOscs; ++o)
            for (int q = 0; q < kMaxPoly; ++q) { fPlaits[o][q].reset(); fPlaitsOwner[o][q] = nullptr; }
        for (auto& osc : fPlaitsUni) for (auto& set : osc) for (PlaitsOsc& p : set) p.reset();
        for (int c = 0; c < 16; ++c) { fBend[c] = 0.0; fBendRaw[c] = 8192; fWheel[c] = fPressure[c] = fSlide[c] = 0.0f; }
        fBendS = 0.0;
        for (double& p : fLfoPos) p = 0.0;
        fRpnMsb = fRpnLsb = 127;
    }

    // ---- pitch bend / MPE
    // MIDI channel 1 (index 0) is the MPE master channel: its bend (default +-2 st) moves every note.
    // Channels 2-16 are MPE member channels: one note per channel, their bend (default +-48 st, the MPE
    // standard and what Live sends for per-note pitch expression) moves only the note on that channel.
    // MONO is monophonic, so the sounding note's channel bend + the master bend is added to its pitch.
    // RPN 0 (pitch bend sensitivity) changes the range: on channel 1 the master range, on 2-16 the member range.
    void pitchBend(int channel, int value14)          // value14: 0..16383, 8192 = centre
    {
        channel &= 15;
        fBendRaw[channel] = value14;
        fBend[channel] = bendSt(channel, value14);
    }

    void pressure(int channel, int value) { fPressure[channel & 15] = value / 127.0f; }
    // the pressure of one key: with one note at a time it is the same as the channel's
    void polyPressure(int channel, int note, int value)
    {
        if (!poly()) { pressure(channel, value); return; }
        for (auto& v : fVoices) if (v.sounding() && v.note == note && v.channel == (channel & 15)) v.polyPressure = value / 127.0f;
    }

    int playMode() const { return std::clamp(int(params[pPlayMode] + 0.5f), 0, kPlayModeCount - 1); }
    bool poly() const { return playMode() == kPlayPoly; }

    void controlChange(int channel, int cc, int value)
    {
        channel &= 15;
        if (cc == 1) fWheel[channel] = value / 127.0f;
        else if (cc == 74) fSlide[channel] = value / 127.0f;
        else if (cc == 101) fRpnMsb = value;
        else if (cc == 100) fRpnLsb = value;
        else if (cc == 6 && fRpnMsb == 0 && fRpnLsb == 0)   // RPN 0: pitch bend sensitivity in semitones
        {
            if (channel == 0) fMasterRange = double(value);
            else fMemberRange = double(value);
            for (int c = 0; c < 16; ++c) fBend[c] = bendSt(c, fBendRaw[c]);
        }
        else if (cc == 120 || cc == 123) allNotesOff();
        else if (cc == 121)                               // reset all controllers: bend back to centre
        {
            fBendRaw[channel] = 8192; fBend[channel] = 0.0;
            fWheel[channel] = fPressure[channel] = 0.0f;
        }
    }

    double bendSt(int channel, int value14) const
    {
        const double x = std::clamp((value14 - 8192) / 8192.0, -1.0, 1.0);
        return x * (channel == 0 ? fMasterRange : fMemberRange);
    }

    // bend (semitones) the note on this channel gets: its own channel + the master channel
    double bendFor(int channel) const { return (channel != 0 ? fBend[channel & 15] : 0.0) + fBend[0]; }

    void noteOn(int note, int velocity, int channel = 0)
    {
        channel &= 15;
        // Legato: a note played while another key is still held doesn't restart
        // the envelopes or the oscillator; the pitch glides to the new note over the Glide time
        const int play = playMode();
        const bool poly = play == kPlayPoly;
        takeSfz();
        if (isSfz(0) && fSfz && note >= fSfz->swLo && note <= fSfz->swHi)     // a key switch: chooses the articulation, and is silent
        {
            bool sounds = false, sw = false;
            for (const SfzRegion& r : fSfz->regions) { sounds = sounds || (note >= r.loKey && note <= r.hiKey); sw = sw || r.swLast == note; }
            if (sw) fSfzSwitch = note;
            if (!sounds) return;
        }
        const bool keyHeld = fHeldCount > 0;
        pushHeld(note, channel);
        if (keyHeld && play == kPlayLegato)
        {
            if (Voice* cur = currentVoice()) { glideTo(*cur, note, channel); return; }
        }

        // where a glide comes from: the pitch heard now, or the last note's
        double from = note;
        if (params[pGlideMode] > 0.5f || (keyHeld && play != kPlayLegato))
        {
            if (const Voice* cur = currentVoice()) from = gliding(*cur) + (poly ? 0.0 : fBendS - bendFor(channel));
            else if (fLastNote >= 0) from = fLastNote;
        }
        fLastNote = note;

        // choke what has to go, with a click-free fade: in the mono modes every voice, in Poly the same key's last note and,
        // when all voices are taken, the oldest one (a released one first)
        Voice* slot = nullptr;
        if (!poly)
        {
            for (auto& v : fVoices)
            {
                if (v.active && !v.choking) v.choking = true;
            }
        }
        else
        {
            for (auto& v : fVoices) if (v.sounding() && v.note == note && v.channel == channel) v.choking = true;
            const int limit = std::clamp(int(params[pPolyVoices] + 0.5f), 2, kMaxPoly);
            for (;;)
            {
                int count = 0; Voice* oldest = nullptr;
                for (auto& v : fVoices)
                {
                    if (!v.sounding()) continue;
                    ++count;
                    if (!oldest || (v.released() != oldest->released() ? v.released() : v.age < oldest->age)) oldest = &v;
                }
                if (count < limit) break;
                oldest->choking = true;
            }
        }
        bool alone = true;                 // nothing else sounds that a jump of a shared phase could disturb
        if (poly) for (auto& v : fVoices) if (v.active) alone = false;
        for (auto& v : fVoices) if (!v.active) { slot = &v; break; }
        if (!slot)
        {
            slot = &fVoices[0];
            for (auto& v : fVoices)
                if (v.sounding() != slot->sounding() ? !v.sounding() : v.age < slot->age) slot = &v;
        }
        Voice& v = *slot;
        v.active = true;
        v.note = note;
        v.channel = channel;
        fLastNoteCh = channel;
        fBendS = bendFor(channel);         // a new note starts at its channel's bend (no slide from the last one)
        v.glidePos = from == note ? 1.0 : 0.0; v.glideFrom = from;
        v.lastBend = v.bendS = fBendS;
        v.polyPressure = 0.0f;
        v.fresh = true;
        v.place = 0.0f;
        v.player = 0;
        if (poly)                          // a set of Plaits models nobody needs; else one whose note is fading out
        {
            int best = -1;
            for (int q = 0; q < kMaxPoly; ++q)
            {
                int use = 0;
                for (int o = 0; o < kOscs; ++o)
                    if (const Voice* w = fPlaitsOwner[o][q]) if (w != &v && w->active) use = std::max(use, w->sounding() ? 2 : 1);
                if (best < 0 || use < best) { best = use; v.player = q; }
            }
        }
        v.velNorm = velocity / 127.0f;
        v.vel = 0.0f;
        for (int o = 0; o < kOscs; ++o) v.oscVel[o] = oscVelocity(v, o);
        for (int o = 0; o < kOscs; ++o) if (oscIsOn(o)) v.vel = std::max(v.vel, v.oscVel[o]);
        if (v.vel <= 0.0f) v.vel = v.oscVel[0];
        for (float& x : v.oscVel) x = std::min(1.0f, x / v.vel);
        v.wave = chosenWave();
        for (auto& owners : fPlaitsOwner) for (Voice*& owner : owners) if (owner == &v) owner = nullptr;
        // the note joins the engine's running oscillator wherever it is; turnPhase() starts it over if Osc Phase says so
        for (int o = 0; o < kOscs; ++o)
        {
            OscState& osc = v.osc[o];
            if (poly)                      // free running, every voice has oscillators of its own
            {
                osc.subPhase = wrap1(0.5 * randomBipolar(fRandomCount + 0x5eed0000u) + 0.5);
                osc.phase = wrap1(2.0 * osc.subPhase);
            }
            else { osc.phase = fFree[o].phase; osc.subPhase = fFree[o].subPhase; }
            if (plaitsModel(o) >= 0) takePlaits(o, v, params[pUniMode] > 0.5f || syncOn() ? osc.phase : -1.0);      // with unison the copies have to know its phase
            osc.resetFilters();
            fFreeHz[o] = baseHz(note, o);
        }
        for (SfzVoice& s : v.sfz) s.clear();
        for (SyncLine& l : v.line) l.clear();
        if (fSfz)                                  // whatever the shape: it can become SFZ during the note
            v.sfz[0].choose(*fSfz, note, std::max(1, velocity), fSfzPlayed[note & 127]++, float(0.5 + 0.5 * randomBipolar(fRandomCount + 0x5f2a11u)), fSfzSwitch);
        v.sfz[1] = v.sfz[0];
        for (int o = 0; o < kOscs; ++o) v.fm[o] = v.owed[o] = 0;
        v.other = v.otherDt = 0;
        v.locked = v.restarted = false; v.turn = 0; v.lastOsc = v.heal = 0; v.alone = alone;
        // unison: with a set start phase every note's copies start together (plus Uni Phase, see turnPhase); running free, Detune and
        // Drift go on from where the last note's copies were
        for (int c = 0; c < kUniMax - 1; ++c)
        {
            for (int o = 0; o < kOscs; ++o)
            {
                v.uni[o][c].resetFilters();
                v.uniLead[o][c] = (!uniMoves(int(params[pUniMode] + 0.5f))) ? 0.0 : fUniLead[o][c];
            }
        }
        fUniSnap = true;
        if (fTransport) fUniBeat = uniBeatAtNow();
        v.random = float(randomBipolar(++fRandomCount));
        for (float& m : v.mod) m = 0.0f;
        for (LfoNow& l : v.lfo) l = LfoNow();
        v.lfoMs = 0;
        for (float& g : v.lfoGain) g = 1.0f;
        v.amp.trigger(); v.fenv.trigger(); v.penv.trigger(); v.menv.trigger();
        v.t808Ms = 0;
        for (MultiFilter& f : v.filter) f.reset();
        for (bool& s : v.snapping) s = false;
        v.sat.reset();
        v.tone.reset();
        v.choke = 1.0f; v.choking = false; v.silentCount = 0;
        v.age = ++fAgeCounter;
        if (poly) spreadChord();
    }

    // Osc Phase, with what the LFOs and the matrix add to it. At 0 the oscillator runs free; 1 is 0 degrees, 2 is 1 degree, and so on.
    // Not being 0, each note starts there, and when it leaves 0 during a note the oscillator starts over at that moment. From then on
    // changing it turns the wave. Back at 0 the oscillator goes on from where it is.
    static bool phaseFree(double knob) { return knob < 0.5; }
    static double phaseTurn(double knob) { return std::max(knob - 1.0, 0.0) / 360.0; }
    void turnPhase(Voice& v)
    {
        double knob = double(params[pOscPhase]) + 360.0 * double(v.mod[kDstOsc1Phase]);
        const bool lock = !phaseFree(knob + v.ahead);
        if (lock && !v.locked) { knob += v.ahead; v.lfo[kLfoMorph].out = v.lfo[kLfoMorph].raw; }     // it starts right where it is going
        if (lock)
        {
            v.turn = phaseTurn(knob);
            if (!v.locked)
            {
                for (int o = 0; o < kOscs; ++o)
                {
                    v.osc[o].phase = v.osc[o].subPhase = v.osc[o].base = 0.0; v.fm[o] = v.owed[o] = 0.0;
                    for (OscState& u : v.uni[o]) u.base = 0.0;
                    if (v.model() < 0 || fPlaitsOwner[o][v.player] != &v) continue;
                    v.plaits[o] = PlaitsReader();          // what was made ahead of now is dropped
                    fPlaits[o][v.player].trigger(wrap1(v.turn));
                    v.plaitsAligned[o] = true; for (auto& c : v.plaitsUni[o]) { c.live = false; c.out = PlaitsReader(); }
                }
                for (auto& leads : v.uniLead) for (double& lead : leads) lead = 0.0;
                v.other = 0.0;
                for (SyncLine& l : v.line) l.clear();
                if (v.alone && !fTransport) fUniBeat = 0.0;
                if (!v.fresh) { v.restarted = true; if (v.wave == kWaveSfz) for (SfzVoice& s : v.sfz) s.again(wrap1(v.turn)); }
            }
        }
        else if (v.locked)
        {
            for (int o = 0; o < kOscs; ++o)
            {
                v.osc[o].phase = wrap1(v.osc[o].phase + v.turn); v.osc[o].subPhase = wrap1(v.osc[o].subPhase + 0.5 * v.turn);
                if (!poly()) { fFree[o].phase = v.osc[o].phase; fFree[o].subPhase = v.osc[o].subPhase; }
            }
            v.turn = 0.0;
        }
        v.locked = lock;
    }
    // the oscillator that runs on between the notes starts over too (with the knob and the LFOs that follow the song)
    void turnFree(double knob)
    {
        const bool lock = !phaseFree(knob);
        for (int o = 0; o < kOscs; ++o)
            if (lock && !fFreeLocked) fFree[o].phase = fFree[o].subPhase = 0.0;
            else if (!lock && fFreeLocked) { fFree[o].phase = wrap1(fFree[o].phase + fFreeTurn); fFree[o].subPhase = wrap1(fFree[o].subPhase + 0.5 * fFreeTurn); }
        fFreeLocked = lock; fFreeTurn = lock ? phaseTurn(knob) : 0.0;
    }

    // Spread: the keys held now, from the lowest (left) to the highest (right) in even steps; a single one is in the middle.
    // Only a new note moves the others: letting go of a key leaves every note where it is.
    void spreadChord()
    {
        Voice* chord[kMaxVoices]; int count = 0;
        for (auto& v : fVoices)
        {
            if (!v.sounding()) continue;
            bool held = false;
            for (int i = 0; i < fHeldCount; ++i) held = held || (fHeld[i] == v.note && fHeldCh[i] == v.channel);
            if (held) chord[count++] = &v;
        }
        std::sort(chord, chord + count, [](const Voice* a, const Voice* b) { return a->note != b->note ? a->note < b->note : a->age < b->age; });
        for (int i = 0; i < count; ++i) chord[i]->place = count > 1 ? 2.0f * i / (count - 1) - 1.0f : 0.0f;
    }

    float oscVelocity(const Voice& v, int o) const
    {
        const float sens = params[oscParam(o, kOscVelSens)] * 0.01f;
        return 1.0f - sens + sens * v.velNorm;
    }
    bool oscIsOn(int o) const { return params[oscParam(o, kOscLevel)] > -59.99f || (o == 0 && params[pSubLevel] > -59.99f); }
    bool syncOn() const { return params[pO2Sync] > 0.5f; }
    float o2Tune() const { return params[pO2Semi] + 0.01f * params[pO2Cents]; }     // semitones above osc 1

    // ---- Plaits waves. Each oscillator has a set of models (in Poly one for each voice), played by the newest note, as on the module (so strings ring
    // on into the next note and the arpeggio goes on). The note before keeps the samples it needs for its fade.
    int plaitsModel(int o) const               // chosen for this oscillator; below 0 = one of MONO's own waves
    {
        const int w = int(params[oscParam(o, kOscWave)] + 0.5f);
        return w >= kWaveSfz ? -1 : w - kWaveCount;
    }
    int chosenWave() const { return std::clamp(int(params[pWave] + 0.5f), 0, kWaveTotal - 1); }
    bool waveRouted() const
    {
        for (int i = 0; i < kModSlots; ++i) if (int(params[pMod1Dst + 3 * i] + 0.5f) == kDstWave) return true;
        return int(params[pMDst] + 0.5f) == kDstWave;
    }
    // Wave in the matrix: steps through the list, for each voice on its own. It has to go a little past the middle between two waves to change,
    // so that it doesn't flutter there. During a note the step this makes fades out, as with a restart
    void turnWave(Voice& v, int chosen, bool copies)
    {
        const float by = v.mod[kDstWave];
        int w = chosen;
        if (by != 0.0f)
        {
            const float at = std::clamp(float(chosen) + by, 0.0f, float(kWaveTotal - 1));
            w = v.fresh || std::fabs(at - float(v.wave)) > 0.6f ? int(at + 0.5f) : v.wave;
        }
        if (w == v.wave) return;
        v.wave = w;
        if (!v.fresh) v.restarted = true;
        for (int o = 0; o < kOscs; ++o)
        {
            if (fPlaitsOwner[o][v.player] == &v) fPlaitsOwner[o][v.player] = nullptr;
            if (v.model() >= 0) takePlaits(o, v, modelStart(v, o, copies));
            if (w == kWaveSfz && !v.fresh) v.sfz[o].again(wrap1(v.turn));
        }
        for (SyncLine& l : v.line) l.clear();
    }
    static double modelStart(const Voice& v, int o, bool copies) { return copies || v.locked ? wrap1(v.osc[o].phase + v.turn) : -1.0; }
    bool isSfz(int o) const { return int(params[oscParam(o, kOscWave)] + 0.5f) == kWaveSfz; }

    // ---- the SFZ shape's instrument. Handed over by the thread that loads it: the audio thread takes it with the next block, and
    // from then on sfzInUse says so, and the one before can be deleted
    void setSfz(const SfzInstrument* i) { fSfzNext.store(i); }
    bool sfzInUse(const SfzInstrument* i) const { return i && (i == fSfzSeen.load() || i == fSfzNext.load()); }
    void takeSfz()
    {
        const SfzInstrument* const next = fSfzNext.load();
        if (next == fSfz) return;
        for (Voice& v : fVoices) for (SfzVoice& s : v.sfz) s.clear();
        fSfz = next; fSfzSwitch = next ? next->swDefault : -1;
        for (unsigned& n : fSfzPlayed) n = 0;
        fSfzSeen.store(next);
    }

    void takePlaits(int o, Voice& v, double startPhase)
    {
        const int q = v.player;
        Voice* const old = fPlaitsOwner[o][q];
        if (old && old != &v && old->active && (o == 0 || !old->plaits[o].unused()))
        {
            PlaitsReader& r = old->plaits[o];
            const int fade = int(0.004 * PlaitsOsc::rate()) + PlaitsReader::kTaps;
            while (int(r.written - r.pos) < fade) fPlaits[o][q].render(fPlaitsModel[o][q], fPlaitsLast[o][q], r);
            for (int c = 0; c < kUniMax - 1; ++c)
            {
                Voice::PlaitsCopy& u = old->plaitsUni[o][c];
                if (u.live && u.wait <= 0.0) while (int(u.out.written - u.out.pos) < fade) fPlaitsUni[o][q][c].render(fPlaitsModel[o][q], fPlaitsUniLast[o][q][c], u.out);
                u.live = false;
            }
        }
        v.plaits[o] = PlaitsReader();
        fPlaitsOwner[o][q] = &v;
        fPlaits[o][q].trigger(startPhase);
        for (auto& c : v.plaitsUni[o]) c = Voice::PlaitsCopy();
        v.plaitsUniModel[o] = -1; v.plaitsAligned[o] = startPhase >= 0.0;
    }

    // where a copy at this ratio is: whole ratios follow the oscillator's cycle, the halves its double cycle (the sub's phase)
    static double cycleOf(const OscState& s, double r) { return r == mm::floor(r) ? r * s.phase : 2.0 * r * s.subPhase; }
    // unison for a Plaits wave: the copies' sum. Each is a model of its own, a little faster or slower whenever it isn't where it should be
    // lines: osc 2 with hard sync; then master is osc 1 and masterDt its step
    double plaitsCopies(int o, Voice& v, int model, double hz, double dt, double step, double osSr, float* lines, const OscState& master, double masterDt)
    {
        const OscState& st = v.osc[o];
        const int q = v.player;
        const bool own = fPlaitsOwner[o][q] == &v;
        if (own && v.plaitsUniModel[o] != model)              // another model: the copies start again with it
        {
            if (v.plaitsUniModel[o] >= 0) v.plaitsAligned[o] = false;
            v.plaitsUniModel[o] = model;
            for (auto& u : v.plaitsUni[o]) u = Voice::PlaitsCopy();
        }
        const bool steady = PlaitsOsc::steady(model);
        double sum = 0.0;
        for (int c = 0; c < kUniMax - 1; ++c)
        {
            Voice::PlaitsCopy& u = v.plaitsUni[o][c];
            if (v.uniGain[c] <= 0.0f) { u.live = false; continue; }
            const double r = uniRatio(fUniMode, c);
            v.uniLead[o][c] += dt * v.uniInc[c];
            const double want = v.uniLead[o][c] + v.uniOff[c];
            if (own && !u.live)
            {
                if (steady && !v.plaitsAligned[o])            // unison was switched on during the note: osc 1 starts over too
                {
                    v.plaits[o] = PlaitsReader(); fPlaits[o][q].trigger(st.phase);
                    v.plaitsAligned[o] = v.restarted = true;
                }
                u = Voice::PlaitsCopy();
                u.live = true; u.lead = want;
                u.wait = steady ? 0.0 : wrap1(-want) / std::max(r * hz, 20.0);
                fPlaitsUni[o][q][c].trigger(steady ? wrap1(cycleOf(st, r) + want) : -1.0);
            }
            if (u.wait > 0.0) { u.wait -= 1.0 / osSr; continue; }
            if (own)
                while (u.out.needs())
                {
                    constexpr double block = 12.0;
                    const double base = r * hz, off = want - u.lead, by = off - mm::floor(off + 0.5);
                    PlaitsParams& p = fPlaitsUniLast[o][q][c];
                    p = fPlaitsLast[o][q];
                    p.hz = by == 0.0 ? base : std::clamp(base + by * PlaitsOsc::rate() / block, 0.5 * base, 2.0 * base);
                    u.lead += (p.hz - base) * block / PlaitsOsc::rate();
                    fPlaitsUni[o][q][c].render(model, p, u.out);
                }
            float y = u.out.next(step);
            if (lines)
                y = v.line[c + 1].step_(lines + (c + 1) * SyncLine::kSize, y, wrap1(cycleOf(st, r) + want), std::min(r * dt, 0.5),
                                        wrap1(cycleOf(master, r) + v.uniLead[0][c] + v.uniOff[c]), std::min((r + v.uniInc[c]) * masterDt, 0.5));
            sum += y * v.uniGain[c];
        }
        return sum;
    }

    double plaitsSample(int o, Voice& v, int model, double hz, double step)
    {
        PlaitsReader& r = v.plaits[o];
        const int q = v.player;
        if (fPlaitsOwner[o][q] == &v)
            while (r.needs())
            {
                PlaitsParams& p = fPlaitsLast[o][q];
                const float* const m = &v.mod[kDstO1Harm];
                p.hz = hz;
                p.harmonics = sPlaits[o][0] + m[0]; p.timbre = sPlaits[o][1] + m[1]; p.morph = sPlaits[o][2] + m[2];
                p.aux = std::clamp(sPlaits[o][3] + v.mod[kDstO1Aux], 0.0f, 1.0f);
                p.accent = 0.8f * v.vel * v.oscVel[o];
                fPlaitsModel[o][q] = model;
                fPlaits[o][q].render(model, p, r);
            }
        return r.next(step);
    }

    // the voice that is sounding now (not fading out after a retrigger), if any
    Voice* currentVoice()
    {
        Voice* best = nullptr;
        for (auto& v : fVoices)
            if (v.active && !v.choking && !v.amp.done() && (!best || v.age > best->age)) best = &v;
        return best;
    }

    static double gliding(const Voice& v) { return v.glideFrom + (v.note - v.glideFrom) * v.glidePos; }

    void glideTo(Voice& v, int note, int channel)
    {
        // the glide starts from the pitch heard now (note + bend of the old channel) and ends on the new
        // note, which from then on follows its own channel's bend
        const double newBend = bendFor(channel);
        v.glideFrom = gliding(v) + fBendS - newBend;
        fBendS = newBend;
        v.note = note;
        v.channel = channel;
        fLastNoteCh = channel;
        v.glidePos = 0.0;
        for (int o = 0; o < kOscs; ++o) fFreeHz[o] = baseHz(note, o);
    }

    void pushHeld(int note, int channel)
    {
        removeHeld(note, channel);
        if (fHeldCount < 128) { fHeld[fHeldCount] = note; fHeldCh[fHeldCount] = channel; ++fHeldCount; }
    }

    void removeHeld(int note, int channel)
    {
        int n = 0;
        for (int i = 0; i < fHeldCount; ++i)
            if (fHeld[i] != note || fHeldCh[i] != channel) { fHeld[n] = fHeld[i]; fHeldCh[n] = fHeldCh[i]; ++n; }
        fHeldCount = n;
    }

    // pitch of a note before the pitch envelope
    double baseHz(int note, int o) const
    {
        return noteHz(note + double(params[pTune]) + (o ? double(o2Tune()) : 0.0));
    }

    void noteOff(int note, int channel = 0)
    {
        channel &= 15;
        const bool wasTop = fHeldCount > 0 && fHeld[fHeldCount - 1] == note && fHeldCh[fHeldCount - 1] == channel;
        removeHeld(note, channel);
        // Ignore Note Off: key releases change nothing; the amp envelope's decay ends the note
        if (params[pIgnoreNoteOff] > 0.5f) return;
        if (poly())
        {
            for (auto& v : fVoices) if (v.sounding() && !v.released() && v.note == note && v.channel == channel) endNote(v);
            return;
        }
        // releasing the newest key while older ones are still down glides back to the last of them
        if (wasTop && fHeldCount > 0)
            if (Voice* cur = currentVoice()) glideTo(*cur, fHeld[fHeldCount - 1], fHeldCh[fHeldCount - 1]);
        // letting go of the last key starts the release. Without one the note ends at once (a 3 ms fade, so it doesn't click)
        if (fHeldCount == 0)
            for (auto& v : fVoices) if (v.active) endNote(v);
    }

    void endNote(Voice& v)
    {
        if (params[pAmpRelease] <= Envelope::kMinRelease && v.mod[kDstAmpRelease] == 0.0f && v.mod[kDstEnvTime] <= 0.0f) v.choking = true;
        else { v.amp.release(); v.fenv.release(); v.penv.release(); v.menv.release(); }
    }

    // host transport, once per audio block, before render(): playing + song position in quarter notes
    void setTransport(bool playing, double ppq, double bpm)
    {
        fBpm = (bpm > 1.0 && bpm < 1000.0) ? bpm : 120.0;
        fTransport = playing;
        fPpqBlock = ppq;
        fSampInBlock = 0;
        if (!playing) return;
        // keep Beat Sync's phase on the grid: the rates match, so the error is tiny unless the song position
        // jumped (loop, locate). A jump is applied now only when no note sounds; otherwise at the next note.
        bool sounding = false;
        for (auto& v : fVoices) if (v.active) sounding = true;
        const double uniTarget = uniBeatAtNow();
        double err = uniTarget - fUniBeat;
        err -= mm::floor(err + 0.5);
        if (std::fabs(err) < 0.01 || !sounding) fUniBeat = uniTarget;
    }

    double uniQuarters() const { return kDetuneQuarters[std::clamp(int(params[pUniRate] + 0.5f) + 1, 1, kDetuneCount - 1)]; }
    double uniBeatAtNow() const { return wrap1((fPpqBlock + fSampInBlock / fSr * fBpm / 60.0) / uniQuarters()); }

    // unison: this voice's copies for the next output sample
    void updateUnison(Voice& v, int uniMode)
    {
        const double phase = double(sUniPhase) + double(v.mod[kDstUniPhase]);
        const double cents = std::clamp(double(sUniDetune) + double(v.mod[kDstUniDetune]), 0.0, 50.0);
        const float blend = std::clamp(sUniBlend + v.mod[kDstUniBlend], 0.0f, 1.0f);
        float power = 1.0f;
        for (int c = 0; c < kUniMax - 1; ++c)
        {
            v.uniGain[c] = sUniOn[c] * blend;
            if (v.uniGain[c] <= 0.0f) continue;
            power += v.uniGain[c] * v.uniGain[c];
            v.uniOff[c] = (c + 1) * phase;
            double ct = 0.0;
            if (uniMode == kUniBeat) v.uniOff[c] += uniPlace(c) * fUniBeat;
            else if (uniMode == kUniDetune) ct = cents * uniPlace(c) / double(fUniPlaces);
            else if (uniMode == kUniDrift)
                ct = cents * (0.6 * mm::sin(2.0 * kPi * (0.11 + 0.037 * c) * fUniTime + 1.7 * c) + 0.4 * mm::sin(2.0 * kPi * (0.43 - 0.041 * c) * fUniTime + 2.9 * c));
            const double x = ct * (0.69314718055994531 / 1200.0);
            v.uniInc[c] = x * (1.0 + 0.5 * x);            // 2^(ct / 1200) - 1, exact enough up to 50 cents
        }
        v.uniNorm = 1.0f / std::sqrt(power);
    }

    // ---- mod matrix sources
    static double randomBipolar(uint32_t n)          // the same n always gives the same value, -1..1
    {
        n = (n ^ 61u) ^ (n >> 16); n *= 9u; n ^= n >> 4; n *= 0x27d4eb2du; n ^= n >> 15;
        return double(n) * (2.0 / 4294967295.0) - 1.0;
    }

    // what an LFO moves after a note has started: from 0 after Delay, to its full depth over Rise
    float lfoDepth(int l, double ms) const
    {
        const double delay = params[lfoParam(l, kLfoDelay)], rise = params[lfoParam(l, kLfoRise)];
        return ms < delay ? 0.0f : rise < 0.05 ? 1.0f : float(std::min(1.0, (ms - delay) / rise));
    }

    // a controller for the note on this channel: its own channel's value or the MPE master channel's, whichever is higher
    static float perNote(const float* values, int channel) { return std::max(values[channel & 15], values[0]); }

    // Poly: the controllers that each note has for itself, one sample further
    void moveOwnSources(Voice& v, float a)
    {
        const float ease = v.fresh ? 1.0f : a;      // a note starts with the values as they are
        if (v.released() && v.channel != 0) return;      // as with the bend
        v.sWheel += (perNote(fWheel, v.channel) - v.sWheel) * ease;
        v.sPressure += (std::max(perNote(fPressure, v.channel), v.polyPressure) - v.sPressure) * ease;
        v.sSlide += (perNote(fSlide, v.channel) - v.sSlide) * ease;
    }

    void allNotesOff() { fHeldCount = 0; for (auto& v : fVoices) if (v.active) v.choking = true; }

    // a time as if its knob was turned further by this share of its travel
    float turned(int p, float by) const
    {
        const float v = params[p];
        if (by == 0.0f) return v;
        const ParamInfo& i = kParamInfo[p];
        const double at = mm::pow(std::max(1e-12, double(v - i.min) / double(i.max - i.min)), 1.0 / i.taper) + by;
        return i.min + (i.max - i.min) * float(mm::pow(std::clamp(at, 1e-4, 1.0), double(i.taper)));
    }

    struct ModKnobs { float osc[kOscs], sub[kOscs], res[kFilters], filterDrive[kFilters], filterEnv[kFilters], key[kFilters], vel[kFilters], filterDecay, drive, ampDecay, volume;
                      float cross[3], ampAttack, filterAttack, pitchAttack, pitchDecay, pitchDepth, glide, curve[9], sustain[3], release[3]; };
    // LFO Time: how many times as fast the LFOs go
    static double lfoTime(const Voice& v) { const double m = double(v.mod[kDstLfoTime]); return std::fabs(m) < 1e-3 ? 1.0 : mm::exp2(-std::clamp(m, -8.0, 8.0)); }
    // Env Time. A release at 0 counts as the 3 ms it lasts, so it gets longer too; an amp decay never becomes endless by it
    static float timeFactor(const float* m) { return float(mm::exp2(std::clamp(double(m[kDstEnvTime]), -16.0, 16.0))); }
    static float longer(float ms, float by, int p)
    {
        const bool rel = p == pAmpRelease || p == pFRelease || p == pPRelease || p == pMRelease;
        return std::clamp((rel ? std::max(ms, Envelope::kMinRelease) : ms) * by, 1.0f, kParamInfo[p].max - (p == pAmpDecay ? 1.0f : 0.0f));
    }
    ModKnobs modulated(const float* m) const
    {
        ModKnobs k = { { sOsc[0], sOsc[1] }, { sSub[0], 0.0f }, { sRes[0], sRes[1] }, { sFDrive[0], sFDrive[1] },
                       { std::max(0.0f, params[pFilterEnvAmt]), params[pF2Env] }, { params[pFilterKeyTrack], params[pF2Key] }, { params[pFilterVel], params[pF2Vel] }, params[pFDecay], sDrive, params[pAmpDecay], 1.0f, { sCross[0], sCross[1], sCross[2] },
                       params[pAmpAttack], params[pFAttack], params[pPAttack], params[pPDecay], params[pPitchDepth],
                       params[pGlide],
                       { params[pAmpAttackCurve] * 0.01f, params[pAmpDecayCurve] * 0.01f, params[pFAttackCurve] * 0.01f,
                         params[pFDecayCurve] * 0.01f, params[pPAttackCurve] * 0.01f, params[pPDecayCurve] * 0.01f,
                         params[pAmpReleaseCurve] * 0.01f, params[pFReleaseCurve] * 0.01f, params[pPReleaseCurve] * 0.01f },
                       { sSustain[0], sSustain[1], sSustain[2] }, { params[pAmpRelease], params[pFRelease], params[pPRelease] } };
        if (!fModActive) return k;
        for (int o = 0; o < kOscs; ++o)
            k.osc[o] = std::clamp(k.osc[o] + m[kDstLevelOf[o]], 0.0f, 2.0f);
        k.sub[0] = std::clamp(k.sub[0] + m[kDstSubLevel], 0.0f, 2.0f);
        for (int f = 0; f < kFilters; ++f)
        {
            const int* const to = kDstFilterOf[f];
            k.res[f] = std::clamp(k.res[f] + m[to[1]], 0.0f, 1.0f);
            k.filterDrive[f] = std::clamp(k.filterDrive[f] + m[to[2]], 0.0f, 24.0f);
            k.filterEnv[f] = std::clamp(k.filterEnv[f] + m[to[3]], 0.0f, 96.0f);
            k.vel[f] = std::clamp(k.vel[f] + m[to[4]], 0.0f, 100.0f);
            k.key[f] = std::clamp(k.key[f] + m[to[5]], 0.0f, 100.0f);
        }
        for (int i = 0; i < 3; ++i) k.cross[i] = std::clamp(k.cross[i] + m[kDstO2Fm + i], 0.0f, 1.0f);
        k.drive = std::clamp(sDrive + m[kDstDrive], 0.0f, 36.0f);
        k.volume = std::clamp(1.0f + m[kDstVolume], 0.0f, 2.0f);
        if (m[kDstFilterDecay] != 0.0f) k.filterDecay = std::clamp(k.filterDecay * float(mm::exp2(double(m[kDstFilterDecay]))), 1.0f, 10000.0f);
        // an endless amp decay stays endless, and a modulated one never becomes it
        if (m[kDstAmpDecay] != 0.0f && !decayIsInf(k.ampDecay))
            k.ampDecay = std::clamp(k.ampDecay * float(mm::exp2(double(m[kDstAmpDecay]))), 1.0f, kAmpDecayInf - 1.0f);
        k.ampAttack = turned(pAmpAttack, m[kDstAmpAttack]);
        k.filterAttack = turned(pFAttack, m[kDstFilterAttack]);
        k.pitchAttack = turned(pPAttack, m[kDstPitchAttack]);
        k.pitchDecay = turned(pPDecay, m[kDstPitchDecay]);
        k.glide = turned(pGlide, m[kDstGlide]);
        k.pitchDepth = std::clamp(k.pitchDepth + m[kDstPitchDepth], -48.0f, 48.0f);
        for (int i = 0; i < 9; ++i) k.curve[i] = std::clamp(k.curve[i] + m[i < 6 ? kDstAmpACurve + i : kDstAmpRCurve + i - 6], -1.0f, 1.0f);
        for (int i = 0; i < 3; ++i)
        {
            k.sustain[i] = std::clamp(k.sustain[i] + m[kDstAmpSustain + 2 * i], 0.0f, 1.0f);
            k.release[i] = turned(pAmpRelease + 2 * i, m[kDstAmpRelease + 2 * i]);
        }
        if (m[kDstEnvTime] != 0.0f)
        {
            const float by = timeFactor(m);
            if (!decayIsInf(k.ampDecay)) k.ampDecay = longer(k.ampDecay, by, pAmpDecay);
            k.filterDecay = longer(k.filterDecay, by, pFDecay); k.pitchDecay = longer(k.pitchDecay, by, pPDecay);
            for (int i = 0; i < 3; ++i) k.release[i] = longer(k.release[i], by, pAmpRelease + 2 * i);
        }
        return k;
    }

    // overwrites out with the left side and outR with the right one. Without outR it renders mono, with Spread off.
    void render(float* out, uint32_t frames, float* outR = nullptr)
    {
        takeSfz();
        const float tSpread = outR ? params[pSpread] * 0.01f : 0.0f;
        const float panA = float(1.0 - mm::exp(-1.0 / (0.010 * fSr)));
        // smoothed targets
        float tOsc[kOscs], tSub[kOscs];
        for (int o = 0; o < kOscs; ++o) { tOsc[o] = dbToGain(params[oscParam(o, kOscLevel)]); tSub[o] = o ? 0.0f : dbToGain(params[pSubLevel]); }
        const float tO2Tune = o2Tune();
        const bool sync = syncOn();
        if (sync != fSync)                                 // the step this makes in a note fades out, as with a restart
        {
            fSync = sync;
            for (auto& v : fVoices) { for (SyncLine& l : v.line) l.clear(); if (v.active && !v.fresh && sOsc[1] > 0.00001f) v.restarted = true; }
        }
        const float tOut = dbToGain(params[pOutput]);
        int mode[kFilters], filterType[kFilters];
        for (int f = 0; f < kFilters; ++f)
        {
            const int m = std::clamp(int(params[f ? pF2Mode : pFilterMode] + 0.5f), 0, int(kFilterTotal) - 1);
            const bool model = m > kFiltBypass && m < kFiltFx;
            mode[f] = model ? 1 + (m - 1) % kFiltModeCount : m;
            filterType[f] = model ? (m - 1) / kFiltModeCount : int(kFiltLP);
        }
        // parallel: each filter at -3 dB. One that is Off is left out, and the other keeps its level
        const float parGain[kFilters] = { mode[1] == kFiltBypass ? 1.0f : mode[0] == kFiltBypass ? 0.0f : 0.70710678f, mode[1] == kFiltBypass ? 0.0f : mode[0] == kFiltBypass ? 1.0f : 0.70710678f };
        const float tCut[kFilters] = { float(mm::log2(params[pCutoffHz] > kCutoffHzOff + 0.5f ? double(params[pCutoffHz]) : cutoffKnobHz(mode[0], params[pCutoff] * 0.01))),
                                       float(mm::log2(double(params[pF2Cutoff]))) };
        const float tRes[kFilters] = { params[pResonance] * 0.01f, params[pF2Resonance] * 0.01f };
        for (int f = 0; f < kFilters; ++f)
            fSnap[f].set(std::clamp(int(params[f ? pF2Scale : pF1Scale] + 0.5f), 0, kScaleCount - 1), std::clamp(int(params[pScaleKey] + 0.5f), 0, 11));
        const double snapEase = 1.0 - mm::exp(-1.0 / (0.001 * fSr * kOversample));     // from note to note in about 1 ms, so the steps don't click
        const float tPar = params[pFilterRoute] > 0.5f ? 1.0f : 0.0f;
        // unison: each copy fades in and out over 5 ms, so changing Unison or Uni Voices doesn't click
        const int uniMode = std::clamp(int(params[pUniMode] + 0.5f), 0, kUniModeCount - 1);
        const int uniCopies = uniMode == kUniOff ? 0 : std::clamp(int(params[pUniVoices] + 0.5f), 2, kUniMax) - 1;
        if (uniCopies > 0) fUniPlaces = (uniCopies + 1) / 2;
        float tUniOn[kUniMax - 1];                        // higher copies are quieter in the ratio modes
        for (int c = 0; c < kUniMax - 1; ++c)
            tUniOn[c] = c >= uniCopies ? 0.0f : float(1.0 / std::sqrt(std::max(1.0, uniRatio(uniMode, c))));
        const float tUniPhase = params[pUniPhase] / 360.0f, tUniDetune = params[pUniDetune], tUniBlend = params[pUniBlend] * 0.01f;
        // another mode during a note: the copies fade out as they were (about 30 ms), then the new ones fade in.
        // A new note starts with the new mode at once.
        if (fUniSnap || !fSmoothInit)
        {
            fUniSnap = false; fUniMode = uniMode;
            for (int c = 0; c < kUniMax - 1; ++c) sUniOn[c] = tUniOn[c];
        }
        const double uniBeatInc = fBpm / 60.0 / uniQuarters() / (fSr * kOversample);
        const float tDrive = params[pDrive];
        const float tFDrive[kFilters] = { params[pFilterDrive], params[pF2Drive] };
        const float tTone = params[pDriveTone];   // -100 darker .. 0 flat .. +100 brighter
        if (!fSmoothInit)
        {
            for (int o = 0; o < kOscs; ++o) { sOsc[o] = tOsc[o]; sSub[o] = tSub[o]; }
            for (int f = 0; f < kFilters; ++f) { sCut[f] = tCut[f]; sRes[f] = tRes[f]; sFDrive[f] = tFDrive[f]; }
            sPar = tPar; sOut = tOut; sO2Tune = tO2Tune; for (int i = 0; i < 3; ++i) sCross[i] = params[pO2Fm + i] * 0.01f;
            sDrive = tDrive; sTone = tTone;
            sUniPhase = tUniPhase; sUniDetune = tUniDetune; sUniBlend = tUniBlend;
            for (int o = 0; o < kOscs; ++o)
                for (int k = 0; k < 4; ++k) sPlaits[o][k] = params[oscParam(o, kOscHarm + k)] * 0.01f;
            sModSustain = params[pMSustain] * 0.01f;
            for (int i = 0; i < 3; ++i) sSustain[i] = params[pAmpSustain + 2 * i] * 0.01f;
            fSmoothInit = true;
        }
        const float a = 1.0f - mm::exp(-1.0f / float(0.005 * fSr));   // 5 ms smoothing

        const int driveRoute = int(params[pDriveRoute] + 0.5f);
        const double plaitsStep = PlaitsOsc::rate() / (fSr * kOversample);
        int subWave[kOscs];
        const int chosen = chosenWave();
        for (int o = 0; o < kOscs; ++o)
        {
            subWave[o] = std::clamp(int(params[oscParam(o, kOscSubWave)] + 0.5f), 0, kSubWaveCount - 1);
        }
        const float outSign = params[pOutPhase] > 0.5f ? -1.0f : 1.0f;
        const double osSr = fSr * kOversample;
        const double chokeStep = 1.0 / (0.003 * osSr);
        const float healBy = float(mm::exp(-1.0 / (0.0007 * osSr)));
        const bool oneShot = params[pIgnoreNoteOff] > 0.5f;
        const double msPerOs = 1000.0 / osSr;
        const double fmLeak = 2.0 * kPi * 5.0 / osSr;       // what isn't symmetrical in a wave would move the pitch: gone below 5 Hz
        const int driveType = std::clamp(int(params[pDriveType] + 0.5f), 0, kDrvTypeCount - 1);
        const double toneGc = mm::tan(kPi * 1500.0 / osSr);
        const double toneG = toneGc / (1.0 + toneGc);
        // Play Mode was changed: into a mono mode only the newest note stays, into Poly it takes the shared state along
        const bool isPoly = poly();
        if (isPoly != fPolyNow)
        {
            fPolyNow = isPoly;
            Voice* const cur = currentVoice();
            for (auto& v : fVoices)
            {
                if (!isPoly && v.active && &v != cur) v.choking = true;
                if (!isPoly) v.place = 0.0f;
                if (!isPoly) continue;
                v.bendS = fBendS;
            }
            if (!isPoly && cur) fBendS = cur->bendS;
        }
        Voice* bendVoice = currentVoice();
        const double bendTarget = bendFor(bendVoice ? bendVoice->channel : fLastChannel());
        const double bendA = 1.0 - mm::exp(-1.0 / (0.002 * fSr));   // 2 ms: smooths stepped bend messages

        // mod matrix: the slots in use. Nothing routed = no extra work, and the sound is exactly the one without it.
        // The LFOs' own amounts come after the slots of the matrix.
        struct { int src, dst, lfo, level; float target; float* amt; } slots[kModRoutes];
        int slotCount = 0;
        for (bool& r : fRouted) r = false;
        for (float& r : fDeepest) r = 0.0f;
        for (int& r : fHue) r = kHueOther;
        bool lfoUsed[kLfos] = {}, lfoBi[kLfos];
        for (int l = 0; l < kLfos; ++l) lfoBi[l] = params[lfoParam(l, kLfoBipolar)] > 0.5f;
        for (int i = 0; i < kModRoutes; ++i)
        {
            const bool menv = i == kModSlots;            // the mod envelope's own destination
            const int own = i - kModSlots - 1;           // 0 or more: an LFO's amount
            int src, dst, lfo = -1, level = -1; float target;     // level: 0 = the LFO moves the oscillators' level
            if (own >= 0)
            {
                lfo = own; src = -1;
                dst = kLfoWires[lfo].dst;
                if (lfo == kLfoMorph && plaitsModel(0) < 0) dst = kDstOsc1Phase;
                target = params[lfoAmount(lfo, 0)] * kLfoWires[lfo].scale;
                if (lfo == kLfoLevel) level = 0;                  // and with it osc 2's
            }
            else
            {
                src = menv ? int(kSrcModEnv) : std::clamp(int(params[pMod1Src + 3 * i] + 0.5f), 0, kModSrcCount - 1);
                dst = std::clamp(int(params[menv ? int(pMDst) : pMod1Dst + 3 * i] + 0.5f), 0, kModDstCount - 1);
                target = (src == kSrcOff || dst == kDstOff) ? 0.0f : params[menv ? int(pMAmt) : pMod1Amt + 3 * i] * 0.01f * kModScale[dst];
            }
            // the amount glides like a knob, but not when the slot is switched to something else
            if (src != fModSrc[i] || dst != fModDst[i]) { fModSrc[i] = src; fModDst[i] = dst; fModAmt[i] = target; }
            if (target == 0.0f && std::fabs(fModAmt[i]) < 1e-4f) { fModAmt[i] = 0.0f; continue; }
            fRouted[dst] = true;
            if (std::fabs(target) >= fDeepest[dst]) { fDeepest[dst] = std::fabs(target); fHue[dst] = lfo >= 0 ? kHueLfo1 + lfo : hueOf(src); }
            slots[slotCount++] = { src, dst, lfo, level, target, &fModAmt[i] };
            if (lfo >= 0) lfoUsed[lfo] = true;
        }
        if (slotCount == 0 && fModActive)
            for (auto& v : fVoices) { for (float& m : v.mod) m = 0.0f; for (float& g : v.lfoGain) g = 1.0f; v.ahead = 0.0; }
        fModActive = slotCount > 0;
        double lfoInc[kLfos]; int lfoMode[kLfos]; float lfoEase[kLfos];
        const double slipBack = 1.0 - mm::exp(-1.0 / (0.05 * fSr));
        for (int l = 0; l < kLfos; ++l)
        {
            const int rate = std::clamp(int(params[lfoParam(l, kLfoRate)] + 0.5f), 0, kLfoRateCount - 1);
            const bool sync = rate < kLfoSyncCount;
            const double q = kLfoRateValues[rate];
            lfoMode[l] = std::clamp(int(params[lfoParam(l, kLfoMode)] + 0.5f), 0, kLfoModeCount - 1);
            lfoInc[l] = (sync ? fBpm / 60.0 / q : q) / fSr;
            // the song position decides where it is, so the same place in the song always sounds the same
            if (sync && fTransport) fLfoPos[l] = (fPpqBlock + fSampInBlock / fSr * fBpm / 60.0) / q;
            if (!lfoUsed[l]) continue;
            fLfoShape[l].set(params + lfoPoint(l, 0));
            lfoEase[l] = float(1.0 - mm::exp(-1.0 / (0.001 * std::max(1.0, double(params[lfoParam(l, kLfoSmooth)])) * fSr)));   // 1 ms rounds the edges
        }
        const int modCh = bendVoice ? bendVoice->channel : fLastChannel();
        const float tWheel = perNote(fWheel, modCh), tPressure = perNote(fPressure, modCh), tSlide = perNote(fSlide, modCh);

        for (uint32_t n = 0; n < frames; ++n)
        {
            float toneNow = 0.0f, mudNow = 0.0f;     // Drive Tone and Mud modulation, from the newest voice
            float lfoShared[kLfos], lfoFree[kLfos];  // Sync: the same for every note, but for LFO Time; and for the free-running oscillators, as the newest note has it
            for (int l = 0; l < kLfos; ++l)
            {
                if (lfoUsed[l] && lfoMode[l] == kLfoSync) lfoShared[l] = lfoFree[l] = float(fLfoShape[l].at(wrap1(fLfoPos[l])));
                fLfoPos[l] += lfoInc[l];
            }
            for (auto& v : fVoices)
                if (v.active)
                {
                    const bool timed = fModActive && v.mod[kDstEnvTime] != 0.0f; const float by = timed ? timeFactor(v.mod) : 1.0f;
                    v.menv.process(fSr, params[pMAttack], timed ? longer(params[pMDecay], by, pMDecay) : params[pMDecay], sModSustain, timed ? longer(params[pMRelease], by, pMRelease) : params[pMRelease], params[pMAttackCurve] * 0.01f, params[pMDecayCurve] * 0.01f, params[pMReleaseCurve] * 0.01f, oneShot);
                }
            if (fModActive)
            {
                sWheel += (tWheel - sWheel) * a; sPressure += (tPressure - sPressure) * a; sSlide += (tSlide - sSlide) * a;
                for (int i = 0; i < slotCount; ++i) *slots[i].amt += (slots[i].target - *slots[i].amt) * a;
                uint64_t newest = 0;
                for (auto& v : fVoices)
                {
                    if (!v.active) continue;
                    for (float& m : v.mod) m = 0.0f;
                    for (float& g : v.lfoGain) g = 1.0f;
                    v.ahead = 0.0;
                    if (isPoly) moveOwnSources(v, a);
                    const auto source = [&](int i)
                    {
                        float x = 0.0f;
                        switch (slots[i].src)
                        {
                        case kSrcAmpEnv:    x = v.amp.value; break;
                        case kSrcFilterEnv: x = v.fenv.value; break;
                        case kSrcPitchEnv:  x = v.penv.value; break;
                        case kSrcModEnv:    x = v.menv.value; break;
                        case kSrcVelocity:  x = v.velNorm; break;
                        case kSrcKey:       x = float((gliding(v) + v.lastBend - kRootNote) / 60.0); break;
                        case kSrcRandom:    x = v.random; break;
                        case kSrcWheel:     x = isPoly ? v.sWheel : sWheel; break;
                        case kSrcPressure:  x = isPoly ? v.sPressure : sPressure; break;
                        case kSrcSlide:     x = isPoly ? v.sSlide : sSlide; break;
                        default: break;
                        }
                        return x;
                    };
                    for (int i = 0; i < slotCount; ++i) if (slots[i].dst == kDstLfoTime) v.mod[kDstLfoTime] += source(i) * *slots[i].amt;
                    const double byTime = lfoTime(v);        // 1 = the rate that is set
                    for (int l = 0; l < kLfos; ++l)
                    {
                        LfoNow& now = v.lfo[l];
                        // LFO Time and the song: a note starts where an LFO of that length would be now. From there on the length changes how fast
                        // it goes, so that it never jumps, and back at the set rate it slides into its place in the song again
                        if (v.fresh) now.slip = (fLfoPos[l] - lfoInc[l]) * (byTime - 1.0);
                        if (lfoUsed[l])
                        {
                            float x = lfoMode[l] == kLfoSync ? (now.slip == 0.0 ? lfoShared[l] : float(fLfoShape[l].at(wrap1(fLfoPos[l] - lfoInc[l] + now.slip))))
                                    : float(fLfoShape[l].at(lfoMode[l] == kLfoEnvelope ? std::min(now.pos, 1.0) : wrap1(now.pos)));
                            if (lfoBi[l]) x = 2.0f * x - 1.0f;
                            now.raw = x;
                            now.out = v.fresh ? x : now.out + (x - now.out) * lfoEase[l];
                            now.depth = lfoDepth(l, v.lfoMs);
                        }
                        now.pos += lfoInc[l] * byTime;
                        if (byTime != 1.0) now.slip += lfoInc[l] * (byTime - 1.0);
                        else if (now.slip != 0.0) { const double off = now.slip - std::floor(now.slip + 0.5); now.slip = std::fabs(off) < 1e-6 ? 0.0 : off * (1.0 - slipBack); }
                    }
                    // the wave first: what LFO 4 moves depends on it
                    for (int i = 0; i < slotCount; ++i) if (slots[i].dst == kDstWave) v.mod[kDstWave] += source(i) * *slots[i].amt;
                    if (!v.choking) turnWave(v, chosen, uniMode != kUniOff || sync);
                    for (int i = 0; i < slotCount; ++i)
                    {
                        if (slots[i].dst == kDstWave || slots[i].dst == kDstLfoTime) continue;
                        float x = source(i);
                        const int dst = slots[i].lfo == kLfoMorph ? (v.model() < 0 ? int(kDstOsc1Phase) : int(kDstO1Morph)) : slots[i].dst;
                        float amt = *slots[i].amt;
                        if (slots[i].lfo >= 0) { x = v.lfo[slots[i].lfo].out; amt *= v.lfo[slots[i].lfo].depth; }
                        // a level is a factor. From 0 to 1 the LFO is a gate: at +100 % the oscillator is as loud as the shape is high,
                        // at -100 % the shape ducks it. A bipolar one makes it louder and quieter (tremolo)
                        if (slots[i].level >= 0) v.lfoGain[slots[i].level] *= std::max(0.0f, 1.0f + (amt > 0.0f && !lfoBi[slots[i].lfo] ? x - 1.0f : x) * amt);
                        else v.mod[dst] += x * amt;
                        if (slots[i].lfo >= 0 && dst == kDstOsc1Phase) v.ahead += 360.0 * double(v.lfo[slots[i].lfo].raw - x) * double(amt);
                    }
                    if (v.age >= newest) { newest = v.age; for (int l = 0; l < kLfos; ++l) if (lfoUsed[l] && lfoMode[l] == kLfoSync && v.lfo[l].slip != 0.0) lfoFree[l] = lfoBi[l] ? 0.5f * v.lfo[l].raw + 0.5f : v.lfo[l].raw; if (!isPoly) toneNow = v.mod[kDstDriveTone]; mudNow = v.mod[kDstMud]; }
                }
            }
            else for (auto& v : fVoices) if (v.active && !v.choking) turnWave(v, chosen, uniMode != kUniOff || sync);
            {
                double knob = params[pOscPhase];
                for (int i = 0; i < slotCount; ++i)
                    if (slots[i].lfo >= 0 && slots[i].dst == kDstOsc1Phase && lfoMode[slots[i].lfo] == kLfoSync)
                        knob += 360.0 * double(*slots[i].amt) * (lfoBi[slots[i].lfo] ? 2.0 * lfoFree[slots[i].lfo] - 1.0 : double(lfoFree[slots[i].lfo]));
                turnFree(knob);
                for (auto& v : fVoices) if (v.active && !v.choking) turnPhase(v);
            }
            for (int o = 0; o < kOscs; ++o) { sOsc[o] += (tOsc[o] - sOsc[o]) * a; sSub[o] += (tSub[o] - sSub[o]) * a; }
            sOut += (tOut - sOut) * a;
            for (int i = 0; i < 3; ++i) { const float to = params[pO2Fm + i] * 0.01f; sCross[i] += (to - sCross[i]) * a; if (std::fabs(to - sCross[i]) < 1e-5f) sCross[i] = to; }
            sO2Tune += (tO2Tune - sO2Tune) * a; if (std::fabs(tO2Tune - sO2Tune) < 1e-5f) sO2Tune = tO2Tune;
            for (int f = 0; f < kFilters; ++f) { sCut[f] += (tCut[f] - sCut[f]) * a; sRes[f] += (tRes[f] - sRes[f]) * a; sFDrive[f] += (tFDrive[f] - sFDrive[f]) * a; }
            sPar += (tPar - sPar) * a; if (std::fabs(tPar - sPar) < 1e-5f) sPar = tPar;
            sDrive += (tDrive - sDrive) * a; sTone += (tTone - sTone) * a;
            const float tone = std::clamp(sTone + toneNow, -100.0f, 100.0f);
            // brighter: shelf +0..+12 dB at 1.5 kHz / darker: low pass 20 kHz .. 400 Hz (exponential)
            struct ToneNow { double boost, lpG; bool dark; };
            const auto toneAt = [&](float amount)
            {
                ToneNow t = { amount > 0.0f ? mm::pow(10.0, 0.12 * double(amount) / 20.0) : 1.0, 1.0, amount < -0.05f };
                if (t.dark)
                {
                    const double hz = 20000.0 * mm::pow(400.0 / 20000.0, -double(amount) * 0.01);
                    const double g = mm::tan(kPi * std::min(hz, osSr * 0.45) / osSr);
                    t.lpG = g / (1.0 + g);
                }
                return t;
            };
            const ToneNow sharedTone = toneAt(tone);
            fBendS += (bendTarget - fBendS) * bendA;
            if (isPoly)                   // a released note of an MPE channel keeps its bend: the channel may have a new note
                for (auto& v : fVoices)
                    if (v.active && !(v.released() && v.channel != 0)) v.bendS += (bendFor(v.channel) - v.bendS) * bendA;
            sBellF += (params[pBellFreq] - sBellF) * a; sBellG += (params[pBellGain] - sBellG) * a; sBellQ += (params[pBellQ] - sBellQ) * a;
            const float mud = mudNow == 0.0f ? sBellG : std::clamp(sBellG + mudNow, -24.0f, 0.0f);
            const bool bellOn = std::fabs(mud) > 0.01f;
            if (bellOn) fBell.set(sBellF, mud, sBellQ, osSr);

            sUniPhase += (tUniPhase - sUniPhase) * a; sUniDetune += (tUniDetune - sUniDetune) * a; sUniBlend += (tUniBlend - sUniBlend) * a;
            bool uniOn = false;
            for (int c = 0; c < kUniMax - 1; ++c)
            {
                const float target = fUniMode == uniMode ? tUniOn[c] : 0.0f;
                sUniOn[c] += (target - sUniOn[c]) * a;
                if (target == 0.0f && sUniOn[c] < 2e-3f) sUniOn[c] = 0.0f;
                if (sUniOn[c] > 0.0f) uniOn = true;
            }
            if (!uniOn && fUniMode != uniMode)
            {
                fUniMode = uniMode;
                if (!uniMoves(uniMode))                   // back in lock with osc 1 while the copies are silent
                    for (auto& v : fVoices) for (auto& leads : v.uniLead) for (double& lead : leads) lead = 0.0;
            }
            for (int o = 0; o < kOscs; ++o)
                for (int k = 0; k < 4; ++k) sPlaits[o][k] += (params[oscParam(o, kOscHarm + k)] * 0.01f - sPlaits[o][k]) * a;
            sModSustain += (params[pMSustain] * 0.01f - sModSustain) * a;
            for (int i = 0; i < 3; ++i) sSustain[i] += (params[pAmpSustain + 2 * i] * 0.01f - sSustain[i]) * a;
            fUniTime += 1.0 / fSr;
            if (uniOn)
                for (auto& v : fVoices) if (v.active) updateUnison(v, fUniMode);

            // each voice's knobs with its modulation added, limited to the knob's range
            ModKnobs knobs[kMaxVoices];
            ToneNow tones[kMaxVoices];
            float panL[kMaxVoices], panR[kMaxVoices];   // 1 in the middle, equal power towards the sides
            bool panned = false;
            sSpread += (tSpread - sSpread) * a;
            if (std::fabs(tSpread - sSpread) < 1e-5f) sSpread = tSpread;
            for (int vi = 0; vi < kMaxVoices; ++vi)
                if (fVoices[vi].active)
                {
                    knobs[vi] = modulated(fVoices[vi].mod);
                    const float toneMod = isPoly ? fVoices[vi].mod[kDstDriveTone] : 0.0f;
                    tones[vi] = toneMod == 0.0f ? sharedTone : toneAt(std::clamp(sTone + toneMod, -100.0f, 100.0f));
                    Voice& pv = fVoices[vi];
                    // Vel Sens follows its knobs during the note; the loudest oscillator's share comes after the filters
                    float loudest = 0.0f, vel[kOscs];
                    for (int o = 0; o < kOscs; ++o) { vel[o] = oscVelocity(pv, o); if (oscIsOn(o)) loudest = std::max(loudest, vel[o]); }
                    if (loudest <= 0.0f) loudest = vel[0];
                    if (loudest != pv.vel) { pv.vel += (loudest - pv.vel) * a; if (std::fabs(loudest - pv.vel) < 1e-6f) pv.vel = loudest; }
                    for (int o = 0; o < kOscs; ++o)
                    {
                        const float to = std::min(1.0f, vel[o] / loudest);
                        if (to != pv.oscVel[o]) { pv.oscVel[o] += (to - pv.oscVel[o]) * a; if (std::fabs(to - pv.oscVel[o]) < 1e-6f) pv.oscVel[o] = to; }
                        knobs[vi].osc[o] *= pv.lfoGain[0] * pv.oscVel[o]; knobs[vi].sub[o] *= pv.oscVel[o];
                    }
                    const float to = outR ? pv.place * std::clamp(sSpread + pv.mod[kDstSpread], 0.0f, 1.0f) : 0.0f;
                    pv.pan = pv.fresh || std::fabs(to - pv.pan) < 1e-5f ? to : pv.pan + (to - pv.pan) * panA;
                    panL[vi] = panR[vi] = 1.0f;
                    if (pv.pan != 0.0f)
                    {
                        const double t = (1.0 + double(pv.pan)) * kPi * 0.25;
                        panL[vi] = float(1.4142135623730951 * mm::sin(0.5 * kPi - t)); panR[vi] = float(1.4142135623730951 * mm::sin(t));
                        panned = true;
                    }
                    pv.fresh = false;
                    pv.lfoMs += 1000.0 / fSr;
                    if (!fVoices[vi].choking)     // a Plaits wave was chosen during the note
                        for (int o = 0; o < kOscs; ++o)
                            if (fVoices[vi].model() >= 0 && fPlaitsOwner[o][fVoices[vi].player] != &fVoices[vi]) takePlaits(o, fVoices[vi], modelStart(fVoices[vi], o, uniOn || sync));
                }

            // the right side has its own Mud and decimator only while it differs from the left
            if (panned && !fWide) { fWide = true; fDecR = fDec; fBellR = fBell; }
            if (fWide && bellOn) { fBellR.b0 = fBell.b0; fBellR.b1 = fBell.b1; fBellR.b2 = fBell.b2; fBellR.a1 = fBell.a1; fBellR.a2 = fBell.a2; }
            for (int os = 0; os < kOversample; ++os)
            {
            // the free-running oscillators keep turning between notes, at the last note's pitch
            for (int o = 0; o < kOscs; ++o) Oscillator::advance(fFree[o], std::min(fFreeHz[o] / osSr, 0.5));
            fUniBeat += uniBeatInc; if (fUniBeat >= 1.0) fUniBeat -= 1.0;
            float mix = 0.0f, mixR = 0.0f;
            for (int vi = 0; vi < kMaxVoices; ++vi)
            {
                Voice& v = fVoices[vi];
                if (!v.active) continue;
                const ModKnobs& k = knobs[vi];
                const ToneNow& tn = tones[vi];

                const float ampE = v.amp.process(osSr, k.ampAttack, k.ampDecay, k.sustain[0], k.release[0], k.curve[0], k.curve[1], k.curve[6], oneShot, true);
                const float filE = v.fenv.process(osSr, k.filterAttack, k.filterDecay, k.sustain[1], k.release[1], k.curve[2], k.curve[3], k.curve[7], oneShot);
                const float pitE = v.penv.process(osSr, k.pitchAttack, k.pitchDecay, k.sustain[2], k.release[2], k.curve[4], k.curve[5], k.curve[8], oneShot);

                float osc = 0.0f;
                {
                    if (v.glidePos < 1.0)
                        v.glidePos = std::min(1.0, v.glidePos + (k.glide > 0.05f ? 1.0 / (0.001 * k.glide * fSr * kOversample) : 1.0));
                    // pitch bend follows the sounding note; a voice fading out after a retrigger keeps its pitch
                    const double bend = v.choking ? v.lastBend : isPoly ? v.bendS : fBendS;
                    v.lastBend = bend;
                    double drop = 0.0;
                    bool dropped = false;          // the 808 Sine's pitch drop, for the oscillators that play it
                    if (v.wave == kWave808Sine) dropped = true;
                    if (dropped) { drop = drop808(v.t808Ms); v.t808Ms += msPerOs; }
                    double sum = 0.0;
                    const bool on2 = k.osc[1] > 0.00001f;
                    // FM (osc 1 moves osc 2) and X-MOD (osc 2 moves osc 1): the frequency goes up and down by the other one's wave, linear and also
                    // backwards, so the pitch stays. The knob's square gives the index, up to 8 (radians, for a sine). AM: osc 1 on osc 2's level
                    const double depth[kOscs] = { 8.0 * double(k.cross[1]) * k.cross[1], 8.0 * double(k.cross[0]) * k.cross[0] }, am = k.cross[2];
                    const bool use2 = on2 || k.cross[1] > 0.0f, use1 = use2 && (k.cross[0] > 0.0f || am > 0.0);       // to be made even if it isn't heard
                    double tone1 = 0.0, step1 = 0.0;
                    if (use2 && !v.sfz[1].started && v.sfz[0].started) v.sfz[1] = v.sfz[0];      // osc 2 came up during the note
                    OscState lead; double leadDt = 0.0, leadFm = 0.0;            // where osc 1 is, for hard sync
                    const double apart = o2Apart(v);
                    for (int o = 0; o < kOscs; ++o)
                    {
                        OscState& st = v.osc[o];
                        double note = gliding(v) + bend
                                    + params[pTune] + double(pitE) * k.pitchDepth + double(v.mod[kDstPitch]);
                        if (v.wave == kWave808Sine) note += drop;
                        if (o) note += apart;
                        const double hz = noteHz(note);
                        const double dt = std::min(hz / osSr, 0.5);
                        const bool on = k.osc[o] > 0.00001f;
                        if (o && !use2) { v.sfz[o].started = false; v.other = 0.0; v.fm[o] = v.owed[o] = 0.0; Oscillator::advance(st, dt); continue; }
                        const double turning = st.phase, subTurning = st.subPhase;    // Osc Phase turns the wave, not the pitch
                        double fmStep = 0.0, speed = 1.0;              // speed: for the sounds that only run forwards (Plaits, SFZ)
                        if (depth[o] > 0.0 || v.fm[o] != 0.0)
                        {
                            fmStep = depth[o] * (o ? tone1 * step1 : v.other * v.otherDt) - v.fm[o] * fmLeak;
                            v.fm[o] += fmStep;
                            if (depth[o] == 0.0 && std::fabs(v.fm[o]) < 1e-7) v.fm[o] = v.owed[o] = 0.0;
                            v.owed[o] += fmStep / std::max(dt, 1e-9);
                            speed = std::clamp(1.0 + v.owed[o], 0.0, 8.0); v.owed[o] -= speed - 1.0;      // what it can't do now it does later
                        }
                        const double edge = std::min(std::fabs(dt + fmStep), 0.5);
                        const double shift = v.turn + v.fm[o];
                        double tone = 0.0;                             // before the level: what goes to the other oscillator
                        if (shift != 0.0) { st.subPhase = wrap1(subTurning + 0.5 * shift); st.phase = wrap1(turning + shift); }
                        const bool synced = o && sync;
                        float* const lines = synced ? &fLines[size_t(vi) * kUniMax * SyncLine::kSize] : nullptr;
                        if (o == 0) { lead.phase = st.phase; lead.subPhase = st.subPhase; leadDt = dt; leadFm = fmStep; }
                        const double leadStep = std::min(std::fabs(leadDt + leadFm), 0.5);
                        const double ratio = synced ? semiToRatio(apart) : 1.0;
                        double x = 0.0;
                        if (v.wave == kWaveSfz)      // Osc Phase: where in the samples a note starts
                        {
                            SfzVoice& sfz = v.sfz[o];
                            if (!sfz.started) sfz.start(wrap1(v.turn));
                            if (sfz.count > 0) x = sfz.next(hz * speed, gliding(v), osSr, v.released() || v.choking, fSinc);
                            if (lines) x = v.line[0].step_(lines, float(x), st.phase, dt, lead.phase, leadStep);
                            tone = x; x *= k.osc[o];
                        }
                        else if (v.model() < 0 && synced) x = (tone = fOsc.synced(st, v.wave, lead.phase, leadStep, ratio, hz, osSr, v.fm[o], fmStep)) * k.osc[o];
                        else if (v.model() < 0) x = (tone = fOsc.main(st, v.wave, edge, hz, osSr)) * k.osc[o];
                        else if (on || (o ? use2 : use1))
                        {
                            if (o && v.plaits[o].unused() && fPlaitsOwner[o][v.player] == &v)      // its models start when osc 2 is heard
                                fPlaits[o][v.player].trigger(v.plaitsAligned[o] ? st.phase : -1.0);
                            x = plaitsSample(o, v, v.model(), hz, plaitsStep * speed);
                            if (lines) x = v.line[0].step_(lines, float(x), st.phase, dt, lead.phase, leadStep);
                            tone = x; x *= k.osc[o];
                            if (uniOn && (on || (o == 0 && sync && on2))) x = (x + plaitsCopies(o, v, v.model(), hz, dt, plaitsStep * speed, osSr, lines, lead, leadStep) * k.osc[o]) * v.uniNorm;
                        }
                        else if (o == 0 && uniOn && sync && on2)        // osc 1 is silent, but osc 2's copies follow its copies
                            for (int c = 0; c < kUniMax - 1; ++c) if (v.uniGain[c] > 0.0f) v.uniLead[0][c] += dt * v.uniInc[c];
                        if (uniOn && (o == 0 || on) && v.model() < 0 && v.wave != kWaveSfz)      // the Plaits models: plaitsCopies(). The sampler has no copies
                        {
                            double copies = 0.0;
                            for (int c = 0; c < kUniMax - 1; ++c)
                            {
                                if (v.uniGain[c] <= 0.0f) continue;
                                const double r = uniRatio(fUniMode, c), rate = r + v.uniInc[c];
                                OscState& u = v.uni[o][c];
                                v.uniLead[o][c] += dt * v.uniInc[c];
                                if (synced)                       // each copy follows osc 1's copy
                                {
                                    const double m = wrap1(cycleOf(lead, r) + v.uniLead[0][c] + v.uniOff[c]);
                                    copies += fOsc.synced(u, v.wave, m, std::min(std::fabs(rate * leadDt + r * leadFm), 0.5), ratio, rate * hz, osSr, r * v.fm[o], r * fmStep) * v.uniGain[c];
                                    continue;
                                }
                                u.phase = wrap1(cycleOf(st, r) + v.uniLead[o][c] + v.uniOff[c]);
                                copies += fOsc.main(u, v.wave, std::min(std::fabs(rate * dt + r * fmStep), 0.5), rate * hz, osSr) * v.uniGain[c];
                            }
                            x = (x + copies * k.osc[o]) * v.uniNorm;
                        }
                        if (o == 0) { tone1 = std::clamp(tone, -1.5, 1.5); step1 = dt; }
                        else
                        {
                            v.other = std::clamp(tone, -1.5, 1.5); v.otherDt = dt;
                            if (am > 0.0) x *= (1.0 + am * tone1) / std::sqrt(1.0 + 0.5 * am * am);      // about as loud as without
                        }
                        if (v.fm[o] != 0.0) st.subPhase = wrap1(subTurning + 0.5 * v.turn);      // the sub stays as it is
                        if (k.sub[o] > 0.0f) x += Oscillator::sub(st, subWave[o], 0.5 * dt) * k.sub[o];
                        if (shift != 0.0 || synced) { st.phase = turning; st.subPhase = subTurning; }
                        sum += x;
                        Oscillator::advance(st, dt);
                    }
                    osc = float(sum);
                    if (v.restarted) { v.restarted = false; v.heal = v.lastOsc - osc; }
                    if (v.heal != 0.0f) { osc += v.heal; v.heal *= healBy; if (std::fabs(v.heal) < 1e-6f) v.heal = 0.0f; }
                    v.lastOsc = osc;
                }

                float s = osc;
                s *= ampE;

                if (driveRoute == kRoutePreFilter) s = float(v.tone.process(v.sat.process(s, k.drive, driveType, osSr), toneG, tn.boost, tn.lpG, tn.dark));

                // serial: filter 2 after filter 1. Parallel: both get the oscillators, and their outputs are added
                float dry = s, first = s;
                for (int f = 0; f < kFilters; ++f)
                {
                    if (f == 1 && mode[1] == kFiltBypass && sPar == 0.0f) break;       // not in use
                    const double keyOct = k.key[f] * 0.01
                                        * (gliding(v) + v.lastBend - kRootNote) / 12.0;
                    const double envOct = double(filE) * k.filterEnv[f] / 12.0;
                    // velocity: full velocity = cutoff as set; softer notes close the filter (up to 4 octaves at 100 %)
                    const double velOct = (double(v.velNorm) - 1.0) * k.vel[f] * 0.01 * 4.0;
                    double oct = double(sCut[f]) + keyOct + envOct + velOct + double(v.mod[kDstFilterOf[f][0]]);
                    if (fSnap[f].on())             // after everything that moves the cutoff, so all of it goes in steps of the scale
                    {
                        const double to = fSnap[f].octaves(oct);
                        if (!v.snapping[f]) { v.snapping[f] = true; v.snapAt[f] = to; }
                        oct = v.snapAt[f] += (to - v.snapAt[f]) * snapEase;
                    }
                    else v.snapping[f] = false;
                    const double cutoff = mm::exp2(oct);
                    s = float(v.filter[f].process(s, mode[f], cutoff, k.res[f], osSr, k.filterDrive[f], filterType[f]));
                    if (f == 0) { first = s; if (sPar > 0.0f) s += (dry - s) * sPar; }
                    else if (sPar > 0.0f) s += (parGain[0] * first + parGain[1] * s - s) * sPar;
                }

                if (driveRoute == kRoutePostFilter) s = float(v.tone.process(v.sat.process(s, k.drive, driveType, osSr), toneG, tn.boost, tn.lpG, tn.dark));

                s *= v.vel * k.volume;

                if (v.choking)
                {
                    v.choke -= float(chokeStep);
                    if (v.choke <= 0.0f) { v.active = false; continue; }
                    s *= v.choke;
                }

                // voice ends when the amp envelope is finished and the filter tail is silent
                const bool sourcesDone = v.amp.done();
                if (sourcesDone)
                {
                    if (std::fabs(s) < 1e-5f) { if (++v.silentCount > 2048 * kOversample) { v.active = false; } }
                    else v.silentCount = 0;
                }
                mix += s * panL[vi]; mixR += s * panR[vi];
            }
            fDec.push(bellOn ? fBell.process(mix) : mix);
            if (fWide) fDecR.push(bellOn ? fBellR.process(mixR) : mixR);
            }
            out[n] = float(fDec.output()) * sOut * outSign;
            if (outR)
            {
                outR[n] = fWide ? float(fDecR.output()) * sOut * outSign : out[n];
                if (fWide) fSame = panned || std::fabs(out[n] - outR[n]) > 1e-7f ? 0 : fSame + 1;
                if (fSame > 4096) { fWide = false; fSame = 0; }
            }
        }
        if (bendVoice)                                    // for the next free-running note
            for (int c = 0; c < kUniMax - 1; ++c)
                for (int o = 0; o < kOscs; ++o) fUniLead[o][c] = bendVoice->uniLead[o][c] = wrap1(bendVoice->uniLead[o][c]);
        fSampInBlock += frames;
    }

    // Whose colour a knob's needle has (MeterHue): the matrix, the LFOs and what is always connected, in the destination's unit
    int hue(int dst) const
    {
        float most = fDeepest[dst]; int is = fHue[dst];
        const auto also = [&](float amount, int whose) { if (std::fabs(amount) > most) { most = std::fabs(amount); is = whose; } };
        const auto set = [&](int param, int d) { return std::max(std::fabs(params[param]), fDeepest[d]); };
        switch (dst)
        {
        case kDstPitch: also(set(pPitchDepth, kDstPitchDepth), kHuePitchEnv); break;
        case kDstO2Level: also(params[lfoAmount(kLfoLevel, 0)] * 0.01f, kHueLfo1 + kLfoLevel); break;
        case kDstCutoff: case kDstCutoff2:
        {
            const bool two = dst == kDstCutoff2;
            also(set(two ? pF2Env : pFilterEnvAmt, two ? kDstFilter2Env : kDstFilterEnv) / 12.0f, kHueFilterEnv);
            also(set(two ? pF2Key : pFilterKeyTrack, two ? kDstFilter2Key : kDstFilterKey) * 0.02f, kHueOther);       // over two octaves
            also(set(two ? pF2Vel : pFilterVel, two ? kDstFilter2Vel : kDstFilterVel) * 0.04f, kHueOther);
            break;
        }
        case kDstAmpDecay: case kDstFilterDecay: also(fDeepest[kDstEnvTime], fHue[kDstEnvTime]); break;
        case kDstPitchDecay: case kDstAmpRelease: case kDstFilterRelease: case kDstPitchRelease: also(fDeepest[kDstEnvTime] / kModScale[kDstEnvTime], fHue[kDstEnvTime]); break;
        default: break;
        }
        return is;
    }

    // Where the modulation has the device's knobs now: for the newest note, 0..1 of each knob's travel as it is drawn there, and -1 for the
    // ones that nothing moves. The envelopes, the key and the velocity count for the cutoffs, the pitch envelope for TUNE.
    void meters(float* to) const
    {
        for (int i = 0; i < kMeterCount; ++i) to[i] = -1.0f;
        const Voice* v = nullptr;
        for (const auto& w : fVoices) if (w.active && !w.choking && !w.amp.done() && (!v || w.age > v->age)) v = &w;
        if (!v || !fSmoothInit) return;
        const float* const m = v->mod;
        const ModKnobs k = modulated(m);
        const auto db = [](float gain) { return gain < 0.001f ? -60.0f : 20.0f * float(std::log10(double(gain))); };
        const auto around = [](float deg) { return deg - 360.0f * std::floor(deg / 360.0f); };
        const float louder = v->lfoGain[0];
        for (int i = 0; i < kMeterCount; ++i)
        {
            const int dst = kMeters[i].dst;
            bool on = fRouted[dst]; float x = 0.0f;
            switch (dst)
            {
            case kDstPitch:       on = on || k.pitchDepth != 0.0f; x = params[pTune] + m[dst] + v->penv.value * k.pitchDepth; break;
            case kDstOscLevel:    x = db(k.osc[0] * louder); break;
            case kDstO2Level:     on = on || (fRouted[kDstOscLevel] && louder != 1.0f && sOsc[1] > 0.0f); x = db(k.osc[1] * louder); break;
            case kDstO2Tune:      x = sO2Tune + m[dst]; break;
            case kDstO2Fm: case kDstO2Xmod: case kDstO2Am: x = 100.0f * k.cross[dst - kDstO2Fm]; break;
            case kDstSubLevel:    x = db(k.sub[0]); break;
            case kDstCutoff: case kDstCutoff2:
            {
                const int f = dst == kDstCutoff2;
                if (int(params[f ? pF2Mode : pFilterMode] + 0.5f) == kFiltBypass) { on = false; break; }
                on = on || k.filterEnv[f] > 0.0f || k.key[f] > 0.0f || k.vel[f] > 0.0f;
                double oct = double(sCut[f]) + k.key[f] * 0.01 * (gliding(*v) + v->lastBend - kRootNote) / 12.0 + double(v->fenv.value) * k.filterEnv[f] / 12.0
                           + (double(v->velNorm) - 1.0) * k.vel[f] * 0.04 + double(m[dst]);
                if (fSnap[f].on()) oct = fSnap[f].octaves(oct);
                x = float(mm::exp2(std::clamp(oct, 0.0, 16.0)));
                break;
            }
            case kDstResonance: case kDstResonance2:       x = 100.0f * k.res[dst == kDstResonance2]; break;
            case kDstFilterDrive: case kDstFilter2Drive:   x = k.filterDrive[dst == kDstFilter2Drive]; break;
            case kDstFilterEnv: case kDstFilter2Env:       x = k.filterEnv[dst == kDstFilter2Env]; break;
            case kDstFilterKey: case kDstFilter2Key:       x = k.key[dst == kDstFilter2Key]; break;
            case kDstFilterVel: case kDstFilter2Vel:       x = k.vel[dst == kDstFilter2Vel]; break;
            case kDstFilterDecay: on = on || fRouted[kDstEnvTime]; x = k.filterDecay; break;
            case kDstDrive:       x = k.drive; break;
            case kDstDriveTone:   x = sTone + m[dst]; break;
            case kDstAmpDecay:    on = on || (fRouted[kDstEnvTime] && !decayIsInf(k.ampDecay)); x = k.ampDecay; break;
            case kDstVolume:      x = params[pOutput] + db(k.volume); break;
            case kDstMud:         x = sBellG + m[dst]; break;
            case kDstUniPhase:    x = around(360.0f * (sUniPhase + m[dst])); break;
            case kDstUniDetune:   x = sUniDetune + m[dst]; break;
            case kDstUniBlend:    x = 100.0f * (sUniBlend + m[dst]); break;
            case kDstO1Harm: case kDstO1Timbre: case kDstO1Morph: case kDstO1Aux:
                x = 100.0f * (sPlaits[0][dst - kDstO1Harm] + m[dst]); break;
            case kDstOsc1Phase:   x = params[pOscPhase] + 360.0f * m[dst]; x = x > 360.0f ? around(x) : x; break;
            case kDstGlide:       x = k.glide; break;
            case kDstSpread:      x = 100.0f * (sSpread + m[dst]); break;
            case kDstAmpAttack:   x = k.ampAttack; break;
            case kDstFilterAttack: x = k.filterAttack; break;
            case kDstPitchAttack: x = k.pitchAttack; break;
            case kDstPitchDecay:  on = on || fRouted[kDstEnvTime]; x = k.pitchDecay; break;
            case kDstPitchDepth:  x = k.pitchDepth; break;
            case kDstAmpSustain: case kDstFilterSustain: case kDstPitchSustain: x = 100.0f * k.sustain[(dst - kDstAmpSustain) / 2]; break;
            case kDstAmpRelease: case kDstFilterRelease: case kDstPitchRelease: on = on || fRouted[kDstEnvTime]; x = k.release[(dst - kDstAmpRelease) / 2]; break;
            default: on = false; break;
            }
            if (on) to[i] = meterPlace(i, x);
        }
    }

private:
    double fSr = 48000.0;
    ScaleSnap fSnap[kFilters];
    bool fRouted[kModDstCount] = {};    // something is connected to it
    float fDeepest[kModDstCount] = {}; int fHue[kModDstCount] = {};     // the largest amount of all that is, and whose it is
    Voice fVoices[kMaxVoices];
    Oscillator fOsc;
    OscState fFree[kOscs];          // free-running oscillator phases (used while Osc Phase is 0)
    bool fFreeLocked = false; double fFreeTurn = 0;
    double fFreeHz[kOscs] = { noteHz(kRootNote), noteHz(kRootNote) };
    std::vector<float> fLines;      // the memory of every voice's SyncLines
    bool fSync = false;
    float sO2Tune = 0, sCross[3] = {};      // sCross: FM, X-MOD, AM, 0..1
    double o2Apart(const Voice& v) const { return double(sO2Tune) + double(v.mod[kDstO2Tune]); }     // osc 2 above osc 1, semitones
    int fHeld[128];                 // keys held down, oldest first (for legato)
    int fHeldCh[128];               // their MIDI channels (MPE: each note has its own)
    double fBend[16] = {};          // pitch bend per MIDI channel, semitones
    int fBendRaw[16] = {8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192};
    float fWheel[16] = {}, fPressure[16] = {}, fSlide[16] = {};   // mod sources per MIDI channel, 0..1
    float sWheel = 0, sPressure = 0, sSlide = 0;                    // smoothed, for the sounding note
    double fLfoPos[kLfos] = {};     // where they are when they don't start with the notes, in cycles
    LfoShape fLfoShape[kLfos];
    uint32_t fRandomCount = 0;
    int fModSrc[kModRoutes] = {}, fModDst[kModRoutes] = {};
    float fModAmt[kModRoutes] = {};  // smoothed amounts, in the destination's unit
    double fUniLead[kOscs][kUniMax - 1] = {};                    // unison: the last note's leads
    double fUniBeat = 0, fUniTime = 0;                      // Beat Sync's phase in cycles, Drift's clock in seconds
    PlaitsOsc fPlaits[kOscs][kMaxPoly];                         // for each oscillator; the mono modes use the first
    Voice* fPlaitsOwner[kOscs][kMaxPoly] = {};                  // the voice each one plays for
    int fPlaitsModel[kOscs][kMaxPoly] = {};
    PlaitsParams fPlaitsLast[kOscs][kMaxPoly];
    PlaitsOsc fPlaitsUni[kOscs][kMaxPoly][kUniMax - 1];                // the unison copies
    PlaitsParams fPlaitsUniLast[kOscs][kMaxPoly][kUniMax - 1];
    float sPlaits[kOscs][4] = {};                               // harmonics, timbre, morph and aux, smoothed
    const SfzSinc& fSinc = SfzSinc::get();
    const SfzInstrument* fSfz = nullptr;                    // playing now
    std::atomic<const SfzInstrument*> fSfzNext{nullptr}, fSfzSeen{nullptr};
    unsigned fSfzPlayed[128] = {}; int fSfzSwitch = -1;     // round robin; the last key switch
    bool fUniSnap = false;                                  // a note has just started
    int fUniMode = kUniOff, fUniPlaces = 1;                 // the mode sounding now; copies on the fuller side of the spread
    float sUniOn[kUniMax - 1] = {}, sUniPhase = 0, sUniDetune = 0, sUniBlend = 1;   // smoothed
    float sModSustain = 0;
    float sSustain[3] = {};         // amp, filter and pitch envelope, smoothed
    bool fModActive = false;        // at least one slot routes something
    double fMasterRange = 2.0;      // MPE master channel (MIDI ch 1) bend range, semitones
    double fMemberRange = 48.0;     // MPE member channels (2-16) bend range, semitones (MPE default)
    double fBendS = 0.0;            // smoothed bend of the sounding note
    int fRpnMsb = 127, fRpnLsb = 127;
    int fLastChannel() const { return fHeldCount > 0 ? fHeldCh[fHeldCount - 1] : fLastNoteCh; }
    int fLastNoteCh = 0;
    int fLastNote = -1;
    bool fPolyNow = false;
    int fHeldCount = 0;
    float sSpread = 0;
    bool fWide = false; int fSame = 0;      // left and right differ; samples since they stopped to
    Decimator fDecR;
    Bell fBellR;
    Decimator fDec;
    Bell fBell;
    float sBellF = 300, sBellG = 0, sBellQ = 1;
    uint64_t fAgeCounter = 0;
    bool fSmoothInit = false;
    double fBpm = 120.0, fPpqBlock = 0;
    bool fTransport = false;
    uint64_t fSampInBlock = 0;
    float sOsc[kOscs] = {1}, sSub[kOscs] = {}, sCut[kFilters] = {14, 14}, sRes[kFilters] = {}, sFDrive[kFilters] = {};   // smoothed knobs
    float sPar = 0, sOut = 1, sDrive = 0, sTone = 0;
};

inline void Meters::now(const Engine& e, float* params)
{
    float at[2 * kMeterPairs];
    for (float& x : at) x = -1.0f;
    e.meters(at);
    int bits[kMeterMasks] = {};
    for (int g = 0; g < kMeterPairs; ++g)
    {
        const auto place = [](float x) { return x < 0.0f ? 100 : int(x * 99.0f + 0.5f); };
        const int a = place(at[2 * g]), b = place(at[2 * g + 1]);
        params[pMeterFirst + g] = float(g * kMeterRoom + a * 101 + b);
        if (a < 100 || b < 100) stays[g] = 25;              // after they are gone, a second for the device to see that
        else if (stays[g] > 0) --stays[g];
        if (stays[g] > 0) bits[g / 8] |= 1 << (g % 8);
    }
    for (int k = 0; k < kMeterMasks; ++k) params[pMeterFirst + kMeterPairs + k] = float((kMeterPairs + k) * kMeterRoom + bits[k]);
    const auto hue = [&e](int i) { return i < kMeterCount ? e.hue(kMeters[i].dst) : 0; };
    for (int k = 0; k < kMeterHues; ++k)
        params[pMeterFirst + kMeterPairs + kMeterMasks + k] = float((kMeterPairs + kMeterMasks + k) * kMeterRoom + (hue(3 * k) * 13 + hue(3 * k + 1)) * 13 + hue(3 * k + 2));
}

} // namespace mono
