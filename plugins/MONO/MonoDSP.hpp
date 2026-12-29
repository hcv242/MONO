// SPDX-License-Identifier: GPL-3.0-only
// MONO - DSP engine (framework independent)
#pragma once

#include "MonoVersion.hpp"
#include "MonoMath.hpp"
#include "MonoPlaits.hpp"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include "jc303/dfl_DiodeLadderFilter.h"
#include "jc303/dfl_TB303OutputNetwork.h"

namespace mono {

static constexpr double kPi = 3.14159265358979323846;
static constexpr int kRootNote = 31;   // G1 (49 Hz) with C4 = 60: the note the oscillator plays with key track off
static constexpr int kMaxVoices = 16;      // room for the notes that sound (up to kMaxPoly) and those fading out
static constexpr int kMaxPoly = 8;

// ---------------------------------------------------------------- parameters

enum Param {   // same order as the Max for Live panel: left to right, top to bottom
    // OSC
    pWave = 0, pOscLevel, pOscPhase, pTune, pVelSens,
    pPhaseReset, pSubLevel, pSubWave, pGlide,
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
    pOsc2Level,        // OSC: second oscillator (a copy of the selected wave), -60 = off
    pOsc2Detune,       // OSC: osc 2 sits this many Hz above osc 1 so the two beat at a tempo-synced rate
    pOsc2Beat,         // OSC 2: where in the division the beating is loudest (0..100 %, 0 = on the grid line)
    pOsc2Octave,       // OSC 2: on = osc 2 one octave up
    pSaveSlot,         // presets (plugin only): the slot (1..32) that Save Preset writes to; not part of a preset
    pSavePreset,       // presets (plugin only): trigger, stores the current sound in Save Slot; not part of a preset
    pVersion,          // no function: its name is the plugin's version number (the plugin has no panel of its own)
    // PHASE SEQ: every new note starts at the phase of the sequencer step it lands on (see seqStepForNote)
    pSeqOn,            // on = the sequencer sets the start phase of each note, whatever Phase Reset says
    pSeqRate,          // length of one step (kSeqRateNames); Per Note = every note played moves on one step
    pSeqSteps,         // number of steps before the pattern starts again, 1..kSeqMaxSteps
    pSeqPhase1,        // start phase of step 1, degrees, added to Osc Phase; steps 2..32 follow
    pSeqPhaseLast = pSeqPhase1 + 31,
    pUniMode,          // UNISON: kUniModeNames (1.0.4 and 1.0.5 had Filter Type here; it is part of Filter Mode now)
    // MOD: two LFOs and the matrix, kModSlots x (source, destination, amount)
    pLfo1Shape, pLfo1Rate, pLfo1Retrig, pLfo2Shape, pLfo2Rate, pLfo2Retrig,
    pMod1Src, pMod1Dst, pMod1Amt, pMod2Src, pMod2Dst, pMod2Amt, pMod3Src, pMod3Dst, pMod3Amt,
    pMod4Src, pMod4Dst, pMod4Amt, pMod5Src, pMod5Dst, pMod5Amt, pMod6Src, pMod6Dst, pMod6Amt,
    // UNISON, with pUniMode above
    pUniVoices, pUniPhase, pUniDetune, pUniRate, pUniBlend,
    pOsc2Semi,         // up to 1.2.0 osc 2's pitch was a parameter for semitones and one for cents. Both are hidden and only
    pOsc2Cents,        // keep old songs in tune: they add to pOsc2Tune until that is set
    pOsc2Sync,         // OSC 2: hard sync, osc 2 starts its cycle again with every cycle of osc 1
    pCutoffHz,         // FILTER: the cutoff in Hz, the same range for every filter (what the device sends since 1.0.8).
                       // At its minimum (Off) Cutoff sets it, a position on the panel knob of the chosen filter's original
    pOsc2Wave,         // OSC 2: 0 = a copy of osc 1's wave, else kWaveNames from 1
    // PLAITS: the models' controls, for each oscillator (only used by the Plaits waves)
    pO1Harm, pO1Timbre, pO1Morph, pO1Aux, pO2Harm, pO2Timbre, pO2Morph, pO2Aux,
    // LANES (laneParam and lanePoint find them): destination, amount, length and mode of each, then the points
    pLane1Dst, pLaneSettingsLast = pLane1Dst + 4 * 3 - 1,
    pLanePoint1, pLanePointLast = pLanePoint1 + 3 * 16 * 3 - 1,
    pAmpSustain, pAmpRelease, pFSustain, pFRelease, pPSustain, pPRelease,   // ENVELOPES, with pAmpAttack above
    pOsc2Tune,         // OSC 2: osc 2's pitch against osc 1 in semitones, with decimals for the cents (Osc 2 Octave adds 12)
    // VOICE: how notes that overlap are played
    pPlayMode, pPolyVoices, pGlideMode,
    pSpread,            // the notes of a chord from left (lowest) to right (highest)
    // LANES: points 17..32 of each (lanePoint finds them)
    pLanePoint17, pLanePointsLast = pLanePoint17 + 3 * 3 * 16 - 1,
    // MOD ENV: a fourth envelope, for a destination of its own and for the mod matrix
    pMAttack, pMDecay, pMSustain, pMRelease, pMAttackCurve, pMDecayCurve, pMDst, pMAmt,
    kParamCount
};
static constexpr int kSeqMaxSteps = 32;

enum PlayMode {
    kPlayLegato = 0,    // one note at a time. A note played while a key is held takes over the one that sounds: no new attack
    kPlayRetrig,        // one note at a time, every note has its own attack
    kPlayPoly,          // up to Poly Voices notes at the same time
    kPlayModeCount
};
static const char* const kPlayModeNames[kPlayModeCount] = { "Legato", "Retrig", "Poly" };
static const char* const kGlideModeNames[2] = { "Legato", "Always" };   // glide only while a key is held, or from every note to the next

// ---- LANES: three multi-point envelopes, drawn in the sequencer panel. Each has its own destination and amount, and is
// also a source of the mod matrix.
static constexpr int kLanes = 3, kLanePoints = 32;
static inline int laneParam(int lane, int field) { return pLane1Dst + 4 * lane + field; }            // 0 dst, 1 amt, 2 rate, 3 mode
static inline int lanePoint(int lane, int point, int field)      // field: 0 x, 1 y, 2 curve. Points 1..16 of the three lanes, then 17..32
{
    return (point < 16 ? pLanePoint1 : pLanePoint17) + 3 * (16 * lane + point % 16) + field;
}
static constexpr int kLaneRateCount = 26, kLaneRateSeq = 25;   // the LFOs' rates, then Seq: as long as the phase sequencer's steps
enum LaneMode { kLaneLoop = 0, kLaneRetrig, kLaneOnce, kLaneModeCount };
static const char* const kLaneModeNames[kLaneModeCount] = {
    "Loop",         // over and over, locked to the song position while the host plays
    "Retrig",       // over and over, from the start again with every note that isn't legato
    "Once"          // once for every note that isn't legato, then it stays at its last point
};

// ---- mod matrix. The lists are append-only: sets and presets store the index.
static constexpr int kModSlots = 6;
static constexpr int kModRoutes = kModSlots + kLanes + 1;     // the slots of the matrix, then the own destinations of the lanes and the mod envelope
enum ModSource {
    kSrcOff = 0, kSrcLfo1, kSrcLfo2,          // LFOs: -1..1
    kSrcAmpEnv, kSrcFilterEnv, kSrcPitchEnv,  // envelopes: 0..1
    kSrcVelocity,                             // 0..1
    kSrcKey,                                  // semitones above G1 / 60 (glide and bend included): Key -> Cutoff 100 % tracks 1:1
    kSrcRandom,                               // -1..1, a new value for each note
    kSrcWheel, kSrcPressure, kSrcSlide,       // 0..1: CC 1, channel or poly pressure, CC 74; per note with MPE
    kSrcLane1, kSrcLane2, kSrcLane3,          // the multi-point envelopes: 0..1
    kSrcModEnv,                               // 0..1
    kModSrcCount
};
static const char* const kModSrcNames[kModSrcCount] = {
    "Off", "LFO 1", "LFO 2", "Amp Env", "Filter Env", "Pitch Env", "Velocity", "Key", "Random", "Mod Wheel", "Pressure", "Slide",
    "Lane 1", "Lane 2", "Lane 3", "Mod Env"
};
enum ModDest {
    kDstOff = 0, kDstPitch, kDstOscLevel, kDstOsc2Level, kDstSubLevel, kDstCutoff, kDstResonance, kDstFilterDrive,
    kDstFilterEnv, kDstFilterDecay, kDstDrive, kDstDriveTone, kDstAmpDecay, kDstVolume,
    kDstUniPhase, kDstUniDetune, kDstUniBlend,
    kDstOsc2Pitch,                             // osc 2 only: with Osc 2 Sync on, the classic sync sweep
    kDstO1Harm, kDstO1Timbre, kDstO1Morph, kDstO2Harm, kDstO2Timbre, kDstO2Morph,   // the Plaits waves
    kDstO1Aux, kDstO2Aux,
    kDstOsc2Phase,                             // osc 2 against osc 1 (with Osc 2 Detune, the same as Osc 2 Beat)
    kDstGlide, kDstFilterKey, kDstFilterVel, kDstMud,
    kDstAmpAttack, kDstFilterAttack, kDstPitchAttack, kDstPitchDecay, kDstPitchDepth,
    kDstAmpACurve, kDstAmpDCurve, kDstFilterACurve, kDstFilterDCurve, kDstPitchACurve, kDstPitchDCurve,
    kDstAmpSustain, kDstAmpRelease, kDstFilterSustain, kDstFilterRelease, kDstPitchSustain, kDstPitchRelease,
    kDstSpread,
    kModDstCount
};
static const char* const kModDstNames[kModDstCount] = {
    "Off", "Pitch", "Osc Level", "Osc 2 Level", "Sub Level", "Cutoff", "Resonance", "Filter Drive",
    "Filter Env", "Filter Decay", "Drive", "Drive Tone", "Amp Decay", "Volume",
    "Uni Phase", "Uni Detune", "Uni Blend", "Osc 2 Pitch",
    "O1 Harmonics", "O1 Timbre", "O1 Morph", "O2 Harmonics", "O2 Timbre", "O2 Morph",
    "O1 Aux", "O2 Aux", "Osc 2 Phase", "Glide", "Filter Key", "Filter Vel", "Mud",
    "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth",
    "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve",
    "Amp Sustain", "Amp Release", "Flt Sustain", "Flt Release", "Pit Sustain", "Pit Release", "Spread"
};
// what a source at 1 adds with the amount at 100 %, in the unit used in Engine::render
static const float kModScale[kModDstCount] = {
    0, 12,          // semitones
    1, 1, 1,        // linear gain (1 = 0 dB)
    5,              // octaves
    1, 24, 96,      // whole knob range: 0..1, dB, semitones
    4,              // octaves of time: x16 / :16
    36, 100, 4, 1,  // dB, %, octaves of time, gain factor 1 + mod
    0.5f, 50, 1,    // cycles (180 degrees), cents, 0..1
    24,             // semitones
    1, 1, 1, 1, 1, 1,  // whole knob range
    1, 1, 1,           // whole knob range, cycles
    1, 100, 100, 24,   // the knob's travel (kDstGlide and the times below), %, %, dB
    1, 1, 1, 1, 48,    // the knobs' travel, semitones
    1, 1, 1, 1, 1, 1,  // curves: from the middle to the end of the knob
    1, 1, 1, 1, 1, 1,  // the knobs' travel
    1                  // 0..1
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

enum LfoShape { kLfoSine = 0, kLfoTriangle, kLfoSawUp, kLfoSawDown, kLfoSquare, kLfoRandom, kLfoShapeCount };
static const char* const kLfoShapeNames[kLfoShapeCount] = { "Sine", "Triangle", "Saw Up", "Saw Down", "Square", "Random" };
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
    kFiltFat12 = 0, kFiltFat24, kFiltAcid, kFiltSpicy, kFiltJuno12, kFiltJuno24, kFiltJuno106, kFiltSH101, kFiltMS20,
    kFiltModeCount,
    kFilterCount = 3 * kFiltModeCount,    // entries of the Filter Mode parameter: model + kFiltModeCount * FilterType
    kFiltBypass = kFilterCount            // not a menu entry: the offline tests use it to hear the raw oscillator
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

static const ParamInfo kParamInfo[kParamCount] = {
    // OSC
    { "osc_wave",     "Wave",              "",   0, 35, 0,        0, true  },   // kWaveTotal - 1
    { "osc_level",   "Osc Level",         "dB", -60, 6.0206f, 0, -1, false },  // amplitude taper: centre = 0 dB, top = x2
    { "osc_phase",    "Osc Phase",         "deg", 0, 360, 0,     0, false },   // start phase when Phase Reset is on
    { "tune",         "Tune",              "st", -24, 24, 0,     0, false },
    { "vel_sens",     "Vel Sens",     "%",  0, 100, 50,     0, false },
    { "phase_reset",  "Phase Reset",       "",   0, 1, 0,        0, true  },   // off = free running
    { "sub_level",    "Sub Level",         "dB", -60, 6.0206f, -60, -1, false }, // -60 = off
    { "sub_wave",     "Sub Wave",          "",   0, 1, 1,        0, true  },   // one octave down
    { "glide",        "Glide",             "ms", 0, 2000, 0,     3, false },   // legato notes slide over this time
    // FILTER
    { "filter_mode",  "Filter Mode",       "",   0, kFilterCount - 1, kFiltFat12, 0, true },
    { "cutoff",       "Cutoff",            "%",  0, 100, 25,      0, false },   // knob position; Hz per filter (cutoffKnobHz)
    { "resonance",    "Resonance",         "%",  0, 100, 50,     0, false },
    { "filter_drive", "Filter Drive",      "dB", 0, 24, 0,       0, false },
    { "filter_env",   "Filter Env", "st", 0, 96, 48,      0, false },
    { "filter_vel",   "Filter Vel",   "%",  0, 100, 0,      0, false },
    { "filter_track", "Filter Key",  "%",  0, 100, 0,      0, false },
    // DRIVE
    { "drive_type",   "Drive Type",        "",   0, 9, 0,        0, true  },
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
    { "osc2_level",   "Osc 2 Level",       "dB", -60, 6.0206f, -60, -1, false }, // -60 = off
    { "osc2_detune",  "Osc 2 Detune",      "",   0, 16, 0,       0, true  },   // kDetuneCount - 1; 0 = no detune
    { "osc2_beat",    "Osc 2 Beat",        "%",  0, 100, 0,      0, false },   // loudest point, as a share of the division
    { "osc2_octave",  "Osc 2 Octave",      "",   0, 1, 0,        0, true  },   // on = one octave up
    { "save_slot",    "Save Slot",         "",   1, 32, 1,       0, true  },   // preset slot Save Preset writes to
    { "save_preset",  "Save Preset",       "",   0, 1, 0,        0, true  },   // trigger: store the sound in Save Slot
    // shown by hosts that list the plugin's parameters, e.g. "MONO 1.0.1"; the device finds the plugin's version by this name
    { "version",      "MONO " MONO_VERSION, "",  0, 1, 0,        0, true  },
    // PHASE SEQ
    { "seq_on",       "Phase Seq",         "",   0, 1, 0,        0, true  },
    { "seq_rate",     "Seq Rate",          "",   0, 15, 12,      0, true  },   // kSeqRateCount - 1; default 1/16
    { "seq_steps",    "Seq Steps",         "",   1, kSeqMaxSteps, 16,      0, true  },
    { "seq_phase_01", "Seq 01",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_02", "Seq 02",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_03", "Seq 03",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_04", "Seq 04",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_05", "Seq 05",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_06", "Seq 06",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_07", "Seq 07",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_08", "Seq 08",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_09", "Seq 09",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_10", "Seq 10",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_11", "Seq 11",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_12", "Seq 12",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_13", "Seq 13",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_14", "Seq 14",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_15", "Seq 15",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_16", "Seq 16",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_17", "Seq 17",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_18", "Seq 18",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_19", "Seq 19",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_20", "Seq 20",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_21", "Seq 21",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_22", "Seq 22",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_23", "Seq 23",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_24", "Seq 24",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_25", "Seq 25",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_26", "Seq 26",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_27", "Seq 27",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_28", "Seq 28",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_29", "Seq 29",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_30", "Seq 30",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_31", "Seq 31",            "deg", 0, 360, 0,     0, false },
    { "seq_phase_32", "Seq 32",            "deg", 0, 360, 0,     0, false },
    { "unison",       "Unison",            "",   0, kUniModeCount - 1, 0, 0, true },
    // MOD
    { "lfo1_shape", "LFO1 Shape", "", 0, kLfoShapeCount - 1, 0, 0, true }, { "lfo1_rate", "LFO1 Rate", "", 0, kLfoRateCount - 1, 8, 0, true }, { "lfo1_retrig", "LFO1 Retrig", "", 0, 1, 0, 0, true },
    { "lfo2_shape", "LFO2 Shape", "", 0, kLfoShapeCount - 1, 0, 0, true }, { "lfo2_rate", "LFO2 Rate", "", 0, kLfoRateCount - 1, 3, 0, true }, { "lfo2_retrig", "LFO2 Retrig", "", 0, 1, 0, 0, true },
    { "mod1_src", "Mod1 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod1_dst", "Mod1 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod1_amt", "Mod1 Amt", "%", -100, 100, 0, 0, false },
    { "mod2_src", "Mod2 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod2_dst", "Mod2 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod2_amt", "Mod2 Amt", "%", -100, 100, 0, 0, false },
    { "mod3_src", "Mod3 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod3_dst", "Mod3 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod3_amt", "Mod3 Amt", "%", -100, 100, 0, 0, false },
    { "mod4_src", "Mod4 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod4_dst", "Mod4 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod4_amt", "Mod4 Amt", "%", -100, 100, 0, 0, false },
    { "mod5_src", "Mod5 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod5_dst", "Mod5 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod5_amt", "Mod5 Amt", "%", -100, 100, 0, 0, false },
    { "mod6_src", "Mod6 Src", "", 0, kModSrcCount - 1, 0, 0, true }, { "mod6_dst", "Mod6 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "mod6_amt", "Mod6 Amt", "%", -100, 100, 0, 0, false },
    // UNISON
    { "uni_voices",   "Uni Voices",        "",   2, kUniMax, 3,  0, true  },   // osc 1 included
    { "uni_phase",    "Uni Phase",         "deg", 0, 360, 60,    0, false },   // from each copy to the next
    { "uni_detune",   "Uni Detune",        "ct", 0, 50, 12,      0, false },
    { "uni_rate",     "Uni Rate",          "",   0, 15, 2,       0, true  },   // kDetuneNames without Off; default 1 Bar
    { "uni_blend",    "Uni Blend",         "%",  0, 100, 100,    0, false },   // level of the copies against osc 1
    { "osc2_semi",    "Osc 2 Semi",        "st", -24, 24, 0,     0, true  },   // OSC 2
    { "osc2_cents",   "Osc 2 Cents",       "ct", -100, 100, 0,   0, false },
    { "osc2_sync",    "Osc 2 Sync",        "",   0, 1, 0,        0, true  },
    { "cutoff_hz",    "Cutoff Hz",         "Hz", kCutoffHzOff, 20000, kCutoffHzOff, 1, false },
    { "osc2_wave",    "Osc 2 Wave",        "",   0, 36, 0,       0, true  },   // kWaveTotal
    { "osc1_harm",    "O1 Harmonics",      "%",  0, 100, 50,     0, false },
    { "osc1_timbre",  "O1 Timbre",         "%",  0, 100, 50,     0, false },
    { "osc1_morph",   "O1 Morph",          "%",  0, 100, 50,     0, false },
    { "osc1_aux",     "O1 Aux",            "%",  0, 100, 0,      0, false },   // from the model's main output to its second one
    { "osc2_harm",    "O2 Harmonics",      "%",  0, 100, 50,     0, false },
    { "osc2_timbre",  "O2 Timbre",         "%",  0, 100, 50,     0, false },
    { "osc2_morph",   "O2 Morph",          "%",  0, 100, 50,     0, false },
    { "osc2_aux",     "O2 Aux",            "%",  0, 100, 0,      0, false },
    // LANES
    { "lane1_dst", "Lane1 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "lane1_amt", "Lane1 Amt", "%", -100, 100, 100, 0, false }, { "lane1_rate", "Lane1 Rate", "", 0, kLaneRateCount - 1, kLaneRateSeq, 0, true }, { "lane1_mode", "Lane1 Mode", "", 0, kLaneModeCount - 1, 0, 0, true },
    { "lane2_dst", "Lane2 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "lane2_amt", "Lane2 Amt", "%", -100, 100, 100, 0, false }, { "lane2_rate", "Lane2 Rate", "", 0, kLaneRateCount - 1, kLaneRateSeq, 0, true }, { "lane2_mode", "Lane2 Mode", "", 0, kLaneModeCount - 1, 0, 0, true },
    { "lane3_dst", "Lane3 Dst", "", 0, kModDstCount - 1, 0, 0, true }, { "lane3_amt", "Lane3 Amt", "%", -100, 100, 100, 0, false }, { "lane3_rate", "Lane3 Rate", "", 0, kLaneRateCount - 1, kLaneRateSeq, 0, true }, { "lane3_mode", "Lane3 Mode", "", 0, kLaneModeCount - 1, 0, 0, true },
    // the lanes' points. X: 0..32 in steps (the lane is as wide as Seq Steps), -1 = no point; Y: 0..1; C: curve of the line that ends at the point
    { "lane1_x01", "L1 P01 X", "", -1, 32, 0, 0, false }, { "lane1_y01", "L1 P01 Y", "", 0, 1, 1, 0, false }, { "lane1_c01", "L1 P01 C", "", -1, 1, 0, 0, false },
    { "lane1_x02", "L1 P02 X", "", -1, 32, 16, 0, false }, { "lane1_y02", "L1 P02 Y", "", 0, 1, 0, 0, false }, { "lane1_c02", "L1 P02 C", "", -1, 1, 0, 0, false },
    { "lane1_x03", "L1 P03 X", "", -1, 32, -1, 0, false }, { "lane1_y03", "L1 P03 Y", "", 0, 1, 0, 0, false }, { "lane1_c03", "L1 P03 C", "", -1, 1, 0, 0, false },
    { "lane1_x04", "L1 P04 X", "", -1, 32, -1, 0, false }, { "lane1_y04", "L1 P04 Y", "", 0, 1, 0, 0, false }, { "lane1_c04", "L1 P04 C", "", -1, 1, 0, 0, false },
    { "lane1_x05", "L1 P05 X", "", -1, 32, -1, 0, false }, { "lane1_y05", "L1 P05 Y", "", 0, 1, 0, 0, false }, { "lane1_c05", "L1 P05 C", "", -1, 1, 0, 0, false },
    { "lane1_x06", "L1 P06 X", "", -1, 32, -1, 0, false }, { "lane1_y06", "L1 P06 Y", "", 0, 1, 0, 0, false }, { "lane1_c06", "L1 P06 C", "", -1, 1, 0, 0, false },
    { "lane1_x07", "L1 P07 X", "", -1, 32, -1, 0, false }, { "lane1_y07", "L1 P07 Y", "", 0, 1, 0, 0, false }, { "lane1_c07", "L1 P07 C", "", -1, 1, 0, 0, false },
    { "lane1_x08", "L1 P08 X", "", -1, 32, -1, 0, false }, { "lane1_y08", "L1 P08 Y", "", 0, 1, 0, 0, false }, { "lane1_c08", "L1 P08 C", "", -1, 1, 0, 0, false },
    { "lane1_x09", "L1 P09 X", "", -1, 32, -1, 0, false }, { "lane1_y09", "L1 P09 Y", "", 0, 1, 0, 0, false }, { "lane1_c09", "L1 P09 C", "", -1, 1, 0, 0, false },
    { "lane1_x10", "L1 P10 X", "", -1, 32, -1, 0, false }, { "lane1_y10", "L1 P10 Y", "", 0, 1, 0, 0, false }, { "lane1_c10", "L1 P10 C", "", -1, 1, 0, 0, false },
    { "lane1_x11", "L1 P11 X", "", -1, 32, -1, 0, false }, { "lane1_y11", "L1 P11 Y", "", 0, 1, 0, 0, false }, { "lane1_c11", "L1 P11 C", "", -1, 1, 0, 0, false },
    { "lane1_x12", "L1 P12 X", "", -1, 32, -1, 0, false }, { "lane1_y12", "L1 P12 Y", "", 0, 1, 0, 0, false }, { "lane1_c12", "L1 P12 C", "", -1, 1, 0, 0, false },
    { "lane1_x13", "L1 P13 X", "", -1, 32, -1, 0, false }, { "lane1_y13", "L1 P13 Y", "", 0, 1, 0, 0, false }, { "lane1_c13", "L1 P13 C", "", -1, 1, 0, 0, false },
    { "lane1_x14", "L1 P14 X", "", -1, 32, -1, 0, false }, { "lane1_y14", "L1 P14 Y", "", 0, 1, 0, 0, false }, { "lane1_c14", "L1 P14 C", "", -1, 1, 0, 0, false },
    { "lane1_x15", "L1 P15 X", "", -1, 32, -1, 0, false }, { "lane1_y15", "L1 P15 Y", "", 0, 1, 0, 0, false }, { "lane1_c15", "L1 P15 C", "", -1, 1, 0, 0, false },
    { "lane1_x16", "L1 P16 X", "", -1, 32, -1, 0, false }, { "lane1_y16", "L1 P16 Y", "", 0, 1, 0, 0, false }, { "lane1_c16", "L1 P16 C", "", -1, 1, 0, 0, false },
    { "lane2_x01", "L2 P01 X", "", -1, 32, 0, 0, false }, { "lane2_y01", "L2 P01 Y", "", 0, 1, 1, 0, false }, { "lane2_c01", "L2 P01 C", "", -1, 1, 0, 0, false },
    { "lane2_x02", "L2 P02 X", "", -1, 32, 16, 0, false }, { "lane2_y02", "L2 P02 Y", "", 0, 1, 0, 0, false }, { "lane2_c02", "L2 P02 C", "", -1, 1, 0, 0, false },
    { "lane2_x03", "L2 P03 X", "", -1, 32, -1, 0, false }, { "lane2_y03", "L2 P03 Y", "", 0, 1, 0, 0, false }, { "lane2_c03", "L2 P03 C", "", -1, 1, 0, 0, false },
    { "lane2_x04", "L2 P04 X", "", -1, 32, -1, 0, false }, { "lane2_y04", "L2 P04 Y", "", 0, 1, 0, 0, false }, { "lane2_c04", "L2 P04 C", "", -1, 1, 0, 0, false },
    { "lane2_x05", "L2 P05 X", "", -1, 32, -1, 0, false }, { "lane2_y05", "L2 P05 Y", "", 0, 1, 0, 0, false }, { "lane2_c05", "L2 P05 C", "", -1, 1, 0, 0, false },
    { "lane2_x06", "L2 P06 X", "", -1, 32, -1, 0, false }, { "lane2_y06", "L2 P06 Y", "", 0, 1, 0, 0, false }, { "lane2_c06", "L2 P06 C", "", -1, 1, 0, 0, false },
    { "lane2_x07", "L2 P07 X", "", -1, 32, -1, 0, false }, { "lane2_y07", "L2 P07 Y", "", 0, 1, 0, 0, false }, { "lane2_c07", "L2 P07 C", "", -1, 1, 0, 0, false },
    { "lane2_x08", "L2 P08 X", "", -1, 32, -1, 0, false }, { "lane2_y08", "L2 P08 Y", "", 0, 1, 0, 0, false }, { "lane2_c08", "L2 P08 C", "", -1, 1, 0, 0, false },
    { "lane2_x09", "L2 P09 X", "", -1, 32, -1, 0, false }, { "lane2_y09", "L2 P09 Y", "", 0, 1, 0, 0, false }, { "lane2_c09", "L2 P09 C", "", -1, 1, 0, 0, false },
    { "lane2_x10", "L2 P10 X", "", -1, 32, -1, 0, false }, { "lane2_y10", "L2 P10 Y", "", 0, 1, 0, 0, false }, { "lane2_c10", "L2 P10 C", "", -1, 1, 0, 0, false },
    { "lane2_x11", "L2 P11 X", "", -1, 32, -1, 0, false }, { "lane2_y11", "L2 P11 Y", "", 0, 1, 0, 0, false }, { "lane2_c11", "L2 P11 C", "", -1, 1, 0, 0, false },
    { "lane2_x12", "L2 P12 X", "", -1, 32, -1, 0, false }, { "lane2_y12", "L2 P12 Y", "", 0, 1, 0, 0, false }, { "lane2_c12", "L2 P12 C", "", -1, 1, 0, 0, false },
    { "lane2_x13", "L2 P13 X", "", -1, 32, -1, 0, false }, { "lane2_y13", "L2 P13 Y", "", 0, 1, 0, 0, false }, { "lane2_c13", "L2 P13 C", "", -1, 1, 0, 0, false },
    { "lane2_x14", "L2 P14 X", "", -1, 32, -1, 0, false }, { "lane2_y14", "L2 P14 Y", "", 0, 1, 0, 0, false }, { "lane2_c14", "L2 P14 C", "", -1, 1, 0, 0, false },
    { "lane2_x15", "L2 P15 X", "", -1, 32, -1, 0, false }, { "lane2_y15", "L2 P15 Y", "", 0, 1, 0, 0, false }, { "lane2_c15", "L2 P15 C", "", -1, 1, 0, 0, false },
    { "lane2_x16", "L2 P16 X", "", -1, 32, -1, 0, false }, { "lane2_y16", "L2 P16 Y", "", 0, 1, 0, 0, false }, { "lane2_c16", "L2 P16 C", "", -1, 1, 0, 0, false },
    { "lane3_x01", "L3 P01 X", "", -1, 32, 0, 0, false }, { "lane3_y01", "L3 P01 Y", "", 0, 1, 1, 0, false }, { "lane3_c01", "L3 P01 C", "", -1, 1, 0, 0, false },
    { "lane3_x02", "L3 P02 X", "", -1, 32, 16, 0, false }, { "lane3_y02", "L3 P02 Y", "", 0, 1, 0, 0, false }, { "lane3_c02", "L3 P02 C", "", -1, 1, 0, 0, false },
    { "lane3_x03", "L3 P03 X", "", -1, 32, -1, 0, false }, { "lane3_y03", "L3 P03 Y", "", 0, 1, 0, 0, false }, { "lane3_c03", "L3 P03 C", "", -1, 1, 0, 0, false },
    { "lane3_x04", "L3 P04 X", "", -1, 32, -1, 0, false }, { "lane3_y04", "L3 P04 Y", "", 0, 1, 0, 0, false }, { "lane3_c04", "L3 P04 C", "", -1, 1, 0, 0, false },
    { "lane3_x05", "L3 P05 X", "", -1, 32, -1, 0, false }, { "lane3_y05", "L3 P05 Y", "", 0, 1, 0, 0, false }, { "lane3_c05", "L3 P05 C", "", -1, 1, 0, 0, false },
    { "lane3_x06", "L3 P06 X", "", -1, 32, -1, 0, false }, { "lane3_y06", "L3 P06 Y", "", 0, 1, 0, 0, false }, { "lane3_c06", "L3 P06 C", "", -1, 1, 0, 0, false },
    { "lane3_x07", "L3 P07 X", "", -1, 32, -1, 0, false }, { "lane3_y07", "L3 P07 Y", "", 0, 1, 0, 0, false }, { "lane3_c07", "L3 P07 C", "", -1, 1, 0, 0, false },
    { "lane3_x08", "L3 P08 X", "", -1, 32, -1, 0, false }, { "lane3_y08", "L3 P08 Y", "", 0, 1, 0, 0, false }, { "lane3_c08", "L3 P08 C", "", -1, 1, 0, 0, false },
    { "lane3_x09", "L3 P09 X", "", -1, 32, -1, 0, false }, { "lane3_y09", "L3 P09 Y", "", 0, 1, 0, 0, false }, { "lane3_c09", "L3 P09 C", "", -1, 1, 0, 0, false },
    { "lane3_x10", "L3 P10 X", "", -1, 32, -1, 0, false }, { "lane3_y10", "L3 P10 Y", "", 0, 1, 0, 0, false }, { "lane3_c10", "L3 P10 C", "", -1, 1, 0, 0, false },
    { "lane3_x11", "L3 P11 X", "", -1, 32, -1, 0, false }, { "lane3_y11", "L3 P11 Y", "", 0, 1, 0, 0, false }, { "lane3_c11", "L3 P11 C", "", -1, 1, 0, 0, false },
    { "lane3_x12", "L3 P12 X", "", -1, 32, -1, 0, false }, { "lane3_y12", "L3 P12 Y", "", 0, 1, 0, 0, false }, { "lane3_c12", "L3 P12 C", "", -1, 1, 0, 0, false },
    { "lane3_x13", "L3 P13 X", "", -1, 32, -1, 0, false }, { "lane3_y13", "L3 P13 Y", "", 0, 1, 0, 0, false }, { "lane3_c13", "L3 P13 C", "", -1, 1, 0, 0, false },
    { "lane3_x14", "L3 P14 X", "", -1, 32, -1, 0, false }, { "lane3_y14", "L3 P14 Y", "", 0, 1, 0, 0, false }, { "lane3_c14", "L3 P14 C", "", -1, 1, 0, 0, false },
    { "lane3_x15", "L3 P15 X", "", -1, 32, -1, 0, false }, { "lane3_y15", "L3 P15 Y", "", 0, 1, 0, 0, false }, { "lane3_c15", "L3 P15 C", "", -1, 1, 0, 0, false },
    { "lane3_x16", "L3 P16 X", "", -1, 32, -1, 0, false }, { "lane3_y16", "L3 P16 Y", "", 0, 1, 0, 0, false }, { "lane3_c16", "L3 P16 C", "", -1, 1, 0, 0, false },
    // ENVELOPES. With no sustain and no release a note is the attack and decay it was up to 1.1.0
    { "amp_sustain",  "Amp Sustain",       "%",  0, 100, 0,      0, false },
    { "amp_release",  "Amp Release",       "ms", 0, 10000, 0,    3, false },   // the shortest is a 3 ms fade
    { "fenv_sustain", "Flt Sustain",       "%",  0, 100, 0,      0, false },
    { "fenv_release", "Flt Release",       "ms", 0, 10000, 200,  3, false },
    { "penv_sustain", "Pit Sustain",       "%",  0, 100, 0,      0, false },
    { "penv_release", "Pit Release",       "ms", 0, 5000, 60,    3, false },
    { "osc2_tune",    "Osc 2 Tune",        "st", -24, 24, 0,     0, false },   // OSC 2
    // VOICE
    { "play_mode",    "Play Mode",         "",   0, kPlayModeCount - 1, 0, 0, true },
    { "poly_voices",  "Poly Voices",       "",   2, kMaxPoly, kMaxPoly, 0, true },
    { "glide_mode",   "Glide Mode",        "",   0, 1, 0,        0, true  },
    { "spread",       "Spread",            "%",  0, 100, 0,      0, false },
    // LANES, points 17..32
    { "lane1_x17", "L1 P17 X", "", -1, 32, -1, 0, false }, { "lane1_y17", "L1 P17 Y", "", 0, 1, 0, 0, false }, { "lane1_c17", "L1 P17 C", "", -1, 1, 0, 0, false },
    { "lane1_x18", "L1 P18 X", "", -1, 32, -1, 0, false }, { "lane1_y18", "L1 P18 Y", "", 0, 1, 0, 0, false }, { "lane1_c18", "L1 P18 C", "", -1, 1, 0, 0, false },
    { "lane1_x19", "L1 P19 X", "", -1, 32, -1, 0, false }, { "lane1_y19", "L1 P19 Y", "", 0, 1, 0, 0, false }, { "lane1_c19", "L1 P19 C", "", -1, 1, 0, 0, false },
    { "lane1_x20", "L1 P20 X", "", -1, 32, -1, 0, false }, { "lane1_y20", "L1 P20 Y", "", 0, 1, 0, 0, false }, { "lane1_c20", "L1 P20 C", "", -1, 1, 0, 0, false },
    { "lane1_x21", "L1 P21 X", "", -1, 32, -1, 0, false }, { "lane1_y21", "L1 P21 Y", "", 0, 1, 0, 0, false }, { "lane1_c21", "L1 P21 C", "", -1, 1, 0, 0, false },
    { "lane1_x22", "L1 P22 X", "", -1, 32, -1, 0, false }, { "lane1_y22", "L1 P22 Y", "", 0, 1, 0, 0, false }, { "lane1_c22", "L1 P22 C", "", -1, 1, 0, 0, false },
    { "lane1_x23", "L1 P23 X", "", -1, 32, -1, 0, false }, { "lane1_y23", "L1 P23 Y", "", 0, 1, 0, 0, false }, { "lane1_c23", "L1 P23 C", "", -1, 1, 0, 0, false },
    { "lane1_x24", "L1 P24 X", "", -1, 32, -1, 0, false }, { "lane1_y24", "L1 P24 Y", "", 0, 1, 0, 0, false }, { "lane1_c24", "L1 P24 C", "", -1, 1, 0, 0, false },
    { "lane1_x25", "L1 P25 X", "", -1, 32, -1, 0, false }, { "lane1_y25", "L1 P25 Y", "", 0, 1, 0, 0, false }, { "lane1_c25", "L1 P25 C", "", -1, 1, 0, 0, false },
    { "lane1_x26", "L1 P26 X", "", -1, 32, -1, 0, false }, { "lane1_y26", "L1 P26 Y", "", 0, 1, 0, 0, false }, { "lane1_c26", "L1 P26 C", "", -1, 1, 0, 0, false },
    { "lane1_x27", "L1 P27 X", "", -1, 32, -1, 0, false }, { "lane1_y27", "L1 P27 Y", "", 0, 1, 0, 0, false }, { "lane1_c27", "L1 P27 C", "", -1, 1, 0, 0, false },
    { "lane1_x28", "L1 P28 X", "", -1, 32, -1, 0, false }, { "lane1_y28", "L1 P28 Y", "", 0, 1, 0, 0, false }, { "lane1_c28", "L1 P28 C", "", -1, 1, 0, 0, false },
    { "lane1_x29", "L1 P29 X", "", -1, 32, -1, 0, false }, { "lane1_y29", "L1 P29 Y", "", 0, 1, 0, 0, false }, { "lane1_c29", "L1 P29 C", "", -1, 1, 0, 0, false },
    { "lane1_x30", "L1 P30 X", "", -1, 32, -1, 0, false }, { "lane1_y30", "L1 P30 Y", "", 0, 1, 0, 0, false }, { "lane1_c30", "L1 P30 C", "", -1, 1, 0, 0, false },
    { "lane1_x31", "L1 P31 X", "", -1, 32, -1, 0, false }, { "lane1_y31", "L1 P31 Y", "", 0, 1, 0, 0, false }, { "lane1_c31", "L1 P31 C", "", -1, 1, 0, 0, false },
    { "lane1_x32", "L1 P32 X", "", -1, 32, -1, 0, false }, { "lane1_y32", "L1 P32 Y", "", 0, 1, 0, 0, false }, { "lane1_c32", "L1 P32 C", "", -1, 1, 0, 0, false },
    { "lane2_x17", "L2 P17 X", "", -1, 32, -1, 0, false }, { "lane2_y17", "L2 P17 Y", "", 0, 1, 0, 0, false }, { "lane2_c17", "L2 P17 C", "", -1, 1, 0, 0, false },
    { "lane2_x18", "L2 P18 X", "", -1, 32, -1, 0, false }, { "lane2_y18", "L2 P18 Y", "", 0, 1, 0, 0, false }, { "lane2_c18", "L2 P18 C", "", -1, 1, 0, 0, false },
    { "lane2_x19", "L2 P19 X", "", -1, 32, -1, 0, false }, { "lane2_y19", "L2 P19 Y", "", 0, 1, 0, 0, false }, { "lane2_c19", "L2 P19 C", "", -1, 1, 0, 0, false },
    { "lane2_x20", "L2 P20 X", "", -1, 32, -1, 0, false }, { "lane2_y20", "L2 P20 Y", "", 0, 1, 0, 0, false }, { "lane2_c20", "L2 P20 C", "", -1, 1, 0, 0, false },
    { "lane2_x21", "L2 P21 X", "", -1, 32, -1, 0, false }, { "lane2_y21", "L2 P21 Y", "", 0, 1, 0, 0, false }, { "lane2_c21", "L2 P21 C", "", -1, 1, 0, 0, false },
    { "lane2_x22", "L2 P22 X", "", -1, 32, -1, 0, false }, { "lane2_y22", "L2 P22 Y", "", 0, 1, 0, 0, false }, { "lane2_c22", "L2 P22 C", "", -1, 1, 0, 0, false },
    { "lane2_x23", "L2 P23 X", "", -1, 32, -1, 0, false }, { "lane2_y23", "L2 P23 Y", "", 0, 1, 0, 0, false }, { "lane2_c23", "L2 P23 C", "", -1, 1, 0, 0, false },
    { "lane2_x24", "L2 P24 X", "", -1, 32, -1, 0, false }, { "lane2_y24", "L2 P24 Y", "", 0, 1, 0, 0, false }, { "lane2_c24", "L2 P24 C", "", -1, 1, 0, 0, false },
    { "lane2_x25", "L2 P25 X", "", -1, 32, -1, 0, false }, { "lane2_y25", "L2 P25 Y", "", 0, 1, 0, 0, false }, { "lane2_c25", "L2 P25 C", "", -1, 1, 0, 0, false },
    { "lane2_x26", "L2 P26 X", "", -1, 32, -1, 0, false }, { "lane2_y26", "L2 P26 Y", "", 0, 1, 0, 0, false }, { "lane2_c26", "L2 P26 C", "", -1, 1, 0, 0, false },
    { "lane2_x27", "L2 P27 X", "", -1, 32, -1, 0, false }, { "lane2_y27", "L2 P27 Y", "", 0, 1, 0, 0, false }, { "lane2_c27", "L2 P27 C", "", -1, 1, 0, 0, false },
    { "lane2_x28", "L2 P28 X", "", -1, 32, -1, 0, false }, { "lane2_y28", "L2 P28 Y", "", 0, 1, 0, 0, false }, { "lane2_c28", "L2 P28 C", "", -1, 1, 0, 0, false },
    { "lane2_x29", "L2 P29 X", "", -1, 32, -1, 0, false }, { "lane2_y29", "L2 P29 Y", "", 0, 1, 0, 0, false }, { "lane2_c29", "L2 P29 C", "", -1, 1, 0, 0, false },
    { "lane2_x30", "L2 P30 X", "", -1, 32, -1, 0, false }, { "lane2_y30", "L2 P30 Y", "", 0, 1, 0, 0, false }, { "lane2_c30", "L2 P30 C", "", -1, 1, 0, 0, false },
    { "lane2_x31", "L2 P31 X", "", -1, 32, -1, 0, false }, { "lane2_y31", "L2 P31 Y", "", 0, 1, 0, 0, false }, { "lane2_c31", "L2 P31 C", "", -1, 1, 0, 0, false },
    { "lane2_x32", "L2 P32 X", "", -1, 32, -1, 0, false }, { "lane2_y32", "L2 P32 Y", "", 0, 1, 0, 0, false }, { "lane2_c32", "L2 P32 C", "", -1, 1, 0, 0, false },
    { "lane3_x17", "L3 P17 X", "", -1, 32, -1, 0, false }, { "lane3_y17", "L3 P17 Y", "", 0, 1, 0, 0, false }, { "lane3_c17", "L3 P17 C", "", -1, 1, 0, 0, false },
    { "lane3_x18", "L3 P18 X", "", -1, 32, -1, 0, false }, { "lane3_y18", "L3 P18 Y", "", 0, 1, 0, 0, false }, { "lane3_c18", "L3 P18 C", "", -1, 1, 0, 0, false },
    { "lane3_x19", "L3 P19 X", "", -1, 32, -1, 0, false }, { "lane3_y19", "L3 P19 Y", "", 0, 1, 0, 0, false }, { "lane3_c19", "L3 P19 C", "", -1, 1, 0, 0, false },
    { "lane3_x20", "L3 P20 X", "", -1, 32, -1, 0, false }, { "lane3_y20", "L3 P20 Y", "", 0, 1, 0, 0, false }, { "lane3_c20", "L3 P20 C", "", -1, 1, 0, 0, false },
    { "lane3_x21", "L3 P21 X", "", -1, 32, -1, 0, false }, { "lane3_y21", "L3 P21 Y", "", 0, 1, 0, 0, false }, { "lane3_c21", "L3 P21 C", "", -1, 1, 0, 0, false },
    { "lane3_x22", "L3 P22 X", "", -1, 32, -1, 0, false }, { "lane3_y22", "L3 P22 Y", "", 0, 1, 0, 0, false }, { "lane3_c22", "L3 P22 C", "", -1, 1, 0, 0, false },
    { "lane3_x23", "L3 P23 X", "", -1, 32, -1, 0, false }, { "lane3_y23", "L3 P23 Y", "", 0, 1, 0, 0, false }, { "lane3_c23", "L3 P23 C", "", -1, 1, 0, 0, false },
    { "lane3_x24", "L3 P24 X", "", -1, 32, -1, 0, false }, { "lane3_y24", "L3 P24 Y", "", 0, 1, 0, 0, false }, { "lane3_c24", "L3 P24 C", "", -1, 1, 0, 0, false },
    { "lane3_x25", "L3 P25 X", "", -1, 32, -1, 0, false }, { "lane3_y25", "L3 P25 Y", "", 0, 1, 0, 0, false }, { "lane3_c25", "L3 P25 C", "", -1, 1, 0, 0, false },
    { "lane3_x26", "L3 P26 X", "", -1, 32, -1, 0, false }, { "lane3_y26", "L3 P26 Y", "", 0, 1, 0, 0, false }, { "lane3_c26", "L3 P26 C", "", -1, 1, 0, 0, false },
    { "lane3_x27", "L3 P27 X", "", -1, 32, -1, 0, false }, { "lane3_y27", "L3 P27 Y", "", 0, 1, 0, 0, false }, { "lane3_c27", "L3 P27 C", "", -1, 1, 0, 0, false },
    { "lane3_x28", "L3 P28 X", "", -1, 32, -1, 0, false }, { "lane3_y28", "L3 P28 Y", "", 0, 1, 0, 0, false }, { "lane3_c28", "L3 P28 C", "", -1, 1, 0, 0, false },
    { "lane3_x29", "L3 P29 X", "", -1, 32, -1, 0, false }, { "lane3_y29", "L3 P29 Y", "", 0, 1, 0, 0, false }, { "lane3_c29", "L3 P29 C", "", -1, 1, 0, 0, false },
    { "lane3_x30", "L3 P30 X", "", -1, 32, -1, 0, false }, { "lane3_y30", "L3 P30 Y", "", 0, 1, 0, 0, false }, { "lane3_c30", "L3 P30 C", "", -1, 1, 0, 0, false },
    { "lane3_x31", "L3 P31 X", "", -1, 32, -1, 0, false }, { "lane3_y31", "L3 P31 Y", "", 0, 1, 0, 0, false }, { "lane3_c31", "L3 P31 C", "", -1, 1, 0, 0, false },
    { "lane3_x32", "L3 P32 X", "", -1, 32, -1, 0, false }, { "lane3_y32", "L3 P32 Y", "", 0, 1, 0, 0, false }, { "lane3_c32", "L3 P32 C", "", -1, 1, 0, 0, false },
    // MOD ENV
    { "menv_attack",  "Mod Attack",        "ms", 0, 2000, 0.5f,  3, false },
    { "menv_decay",   "Mod Decay",         "ms", 1, 10000, 500,  3, false },
    { "menv_sustain", "Mod Sustain",       "%",  0, 100, 0,      0, false },
    { "menv_release", "Mod Release",       "ms", 0, 10000, 200,  3, false },
    { "menv_a_curve", "Mod A Curve",       "%",  -100, 100, 0,   0, false },
    { "menv_d_curve", "Mod D Curve",       "%",  -100, 100, 50,  0, false },
    { "menv_dst",     "Mod Env Dst",       "",   0, kModDstCount - 1, 0, 0, true },
    { "menv_amt",     "Mod Env Amt",       "%",  -100, 100, 50,  0, false },
};

static constexpr int kPresetCount = 32;   // preset slots: MIDI program change 0..31 recalls slot 1..32
static inline bool isPresetParam(int p) { return p != pSaveSlot && p != pSavePreset && p != pVersion; }

// Osc 2 detune: osc 2 runs a fixed number of Hz above osc 1, so the two beat (and the whole combined wave
// repeats) at that rate on every note. The rate is one cycle per note division at the host tempo:
// 1/4 = bpm / 60 Hz. While the host plays, the beating is locked to the song position (a beat peak on
// the grid); stopped, it free-runs at the same rate.
static constexpr int kDetuneCount = 17;
static const char* const kDetuneNames[kDetuneCount] = {
    "Off", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
    "1/16", "1/16T", "1/32"
};
// length of one beating cycle in quarter notes (0 = off), slowest to fastest
static const double kDetuneQuarters[kDetuneCount] = {
    0, 16, 8, 4, 3, 2, 1.5, 4.0 / 3.0, 1, 0.75, 2.0 / 3.0, 0.5, 0.375, 1.0 / 3.0, 0.25, 1.0 / 6.0, 0.125
};

// Phase sequencer: length of one step. 0 quarters = Per Note (one step for every note played).
static constexpr int kSeqRateCount = 16;
static const char* const kSeqRateNames[kSeqRateCount] = {
    "Per Note", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T", "1/16", "1/16T", "1/32", "1/64"
};
static const double kSeqRateQuarters[kSeqRateCount] = {
    0, 4, 3, 2, 1.5, 4.0 / 3.0, 1, 0.75, 2.0 / 3.0, 0.5, 0.375, 1.0 / 3.0, 0.25, 1.0 / 6.0, 0.125, 0.0625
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
static const char* const kFilterModeNames[kFilterCount] = {
    "Moog 12 LP", "Moog 24 LP", "TB-303 LP", "TB-303 JC LP", "Juno-60 12 LP", "Juno-60 24 LP", "Juno-106 LP", "SH-101 LP", "MS-20 LP",
    "Moog 12 BP", "Moog 24 BP", "TB-303 BP", "TB-303 JC BP", "Juno-60 12 BP", "Juno-60 24 BP", "Juno-106 BP", "SH-101 BP", "MS-20 BP",
    "Moog 12 HP", "Moog 24 HP", "TB-303 HP", "TB-303 JC HP", "Juno-60 12 HP", "Juno-60 24 HP", "Juno-106 HP", "SH-101 HP", "MS-20 HP"
};

// Fat = ladder-synth style (rounded, a little saturated), Acid = bass-line style (curved ramp,
// drooping square), Poly = DCO style (clean and exact)
enum Wave { kWaveFatSaw = 0, kWaveFatSquare, kWaveAcidSaw, kWaveAcidSquare, kWavePolySaw, kWavePolySquare, kWaveSHSaw, kWaveSHSquare, kWaveMSSaw, kWaveMSSquare, kWave808Sine, kWaveSine, kWaveCount };
static constexpr int kWaveTotal = kWaveCount + kPlaitsCount;   // MONO's own waves, then the Plaits models
static_assert(kWaveTotal == 36, "update the osc_wave and osc2_wave ranges in kParamInfo");
static const char* const kWaveNames[kWaveCount] = {
    "Moog Saw", "Moog Square", "TB-303 Saw", "TB-303 Square", "Juno-60 Saw", "Juno-60 Square", "SH-101 Saw", "SH-101 Square",
    "MS-20 Saw", "MS-20 Square", "808 Sine", "Sine"
};
static inline const char* waveName(int w) { return w < kWaveCount ? kWaveNames[w] : kPlaitsNames[w - kWaveCount]; }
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
    kDrvScreamer, kDrvTransformer, kDrvHard, kDrvFold, kDrvRectify,
    kDrvTypeCount
};
static const char* const kDriveTypeNames[kDrvTypeCount] = {
    "Tanh", "Diode", "Tube", "Tape", "Fuzz", "Screamer", "Transformer", "Hard Clip", "Fold", "Rectify"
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

    // times in ms, curves in -1..1 (the release has the decay's), sustain 0..1; oneShot: the release follows the decay
    // by itself; holdAtInf: a decay of kAmpDecayInf never ends (amp envelope only)
    float process(double sr, float attackMs, float decayMs, float sustain, float releaseMs, float aCurve, float dCurve,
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
            value = from * (1.0f - curveShape(x, dCurve));
            break;
        }
        return value;
    }
    static constexpr float kMinRelease = 3.0f;
};

// ---------------------------------------------------------------- lanes (multi-point envelopes)

// The points of a lane, ready to play. The line that ends at a point bends by the point's curve with the formula of
// Max's function object (the device's editor): above 0 it starts flat and ends steep, below 0 the other way round.
struct LaneShape {
    int n = 0;
    double x[kLanePoints], y[kLanePoints], k[kLanePoints], d[kLanePoints];   // k: exponent (0 = straight), d: 1 / (e^|k| - 1)
    void set(const float* params, int lane, int steps)     // steps: the width of the lane. Points to the right of it are left out
    {
        n = 0;
        for (int i = 0; i < kLanePoints; ++i)
        {
            const float* p = params + lanePoint(lane, i, 0);
            if (p[0] < -0.001f || p[0] > float(steps) + 0.001f) continue;
            x[n] = n ? std::max(x[n - 1], p[0] / double(steps)) : p[0] / double(steps);
            y[n] = p[1];
            const double c = std::min(std::fabs(double(p[2])), 1.0);
            const double h = c < 0.001 ? 0.0 : mm::pow(c * 1.2, 0.41) * 0.91, e = h / (1.0 - h);
            k[n] = p[2] < 0.0f ? -e : e;
            d[n] = e > 0.0 ? 1.0 / (mm::exp(e) - 1.0) : 0.0;
            ++n;
        }
    }
    double at(double t) const                             // t: 0..1 across the lane; flat before the first and after the last point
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
    int lastMode = -1, lastType = kFiltLP;
    double trimRes = -1.0, trimGain = 1.0;                // BP / HP level, recomputed only when the resonance moves
    double lastDriveDb = 0.0, driveGain = 1.0;            // the drive's gain, recomputed only when the drive moves

    void reset() { juno.reset(); fat.reset(); acid.reset(); sh101.reset(); j106.reset(); spicy.reset(); ms20.reset(); }

    static double driveComp(double dg, double e) { return dg == 1.0 ? 1.0 : mm::pow(dg, e); }   // no drive: nothing to take back

    // driveDb: filter drive, 0..24 dB. Pushes the signal harder into the model's own non-linearities.
    double process(double x, int mode, double cutoffHz, double res, double sr, double driveDb = 0.0, int type = kFiltLP)
    {
        if (mode != lastMode || type != lastType) { reset(); lastMode = mode; lastType = type; trimRes = -1.0; }
        if (mode == kFiltBypass) return x;
        if (driveDb != lastDriveDb) { lastDriveDb = driveDb; driveGain = mm::pow(10.0, driveDb / 20.0); }
        const double dg = driveGain;
        const double fc = std::max(cutoffHz, 10.0);
        // level: each model saturates differently, so each takes back a different share of the drive
        // (measured so the knob keeps about the same loudness; self-oscillation is not squashed)
        double y = x, comp = 1.0, keep = 0.0;
        if (type != kFiltLP)
        {
            const TypeTrim& t = kTypeTrim[mode][type - 1];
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
    void resetFilters() { lp = lp2 = hp = 0; }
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

// Hard sync, seen from one sample of the synced oscillator: where in the wave it was cut off and started again, and how
// far away that is. Everything follows from osc 1's phase, so the jump can be band-limited on both of its sides.
struct SyncEdge {
    double since = 0, until = 0;   // since the last and until the next restart, in cycles of the synced oscillator
    double t = 0, dt = 0;          // osc 1's phase (the restart is at 0) and its step
    double from = 0, to = 0;       // the wave's phase just before and just after a restart
};

struct Oscillator {
    // the ideal wave, edges and all (only its jump at a sync restart is taken from here)
    double ideal(int wave, double p) const
    {
        switch (wave)
        {
        case kWaveFatSquare: case kWaveAcidSquare: case kWavePolySquare: case kWaveSHSquare: case kWaveMSSquare: return p < 0.5 ? 1.0 : -1.0;
        case kWaveAcidSaw: return (2.0 * (1.0 - mm::exp(-kAcidK * wrap1(p + 0.5))) * acidNorm - 1.0 - acidDc) / (1.0 + acidDc);
        case kWave808Sine: return mm::tanh(0.8 * mm::sin(2.0 * kPi * p)) / mm::tanh(0.8);
        case kWaveSine:    return mm::sin(2.0 * kPi * p);
        default:           return 2.0 * wrap1(p + 0.5) - 1.0;
        }
    }

    // what sync adds to the wave main() makes at phase p: the restart's own band-limited jump, and minus the corrections
    // for edges of the wave that are not there, because the restart comes before them
    double syncFix(const SyncEdge& s, int wave, double p, double dt) const
    {
        // an edge right at the restart is part of the restart's jump, so look just before and just after it
        constexpr double kNear = 1e-9;
        double y = 0.5 * (ideal(wave, wrap1(s.to + kNear)) - ideal(wave, wrap1(s.from - kNear))) * polyBlep(s.t, s.dt);
        const auto drop = [&](double edge, double half)          // an edge at this phase, jumping by 2 x half
        {
            const double q = wrap1(p - edge);
            if ((q < dt && q > s.since - kNear) || (1.0 - q < dt && 1.0 - q > s.until - kNear)) y -= half * polyBlep(q, dt);
        };
        switch (wave)
        {
        case kWave808Sine: case kWaveSine: break;
        case kWaveFatSquare: case kWaveAcidSquare: case kWavePolySquare: case kWaveSHSquare: case kWaveMSSquare: drop(0.0, 1.0); drop(0.5, -1.0); break;
        case kWaveAcidSaw: drop(0.5, -1.0 / (1.0 + acidDc)); break;
        default: drop(0.5, -1.0); break;
        }
        return y;
    }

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

    // main waveform; hz = current frequency (for the pitch-tracking droop of the Acid square)
    // duty: square width (always 0.5 now; kept for the helper); DC from the width is removed
    double main(OscState& o, int wave, double dt, double hz, double osSr, double duty = 0.5, const SyncEdge* sync = nullptr) const
    {
        const double p = o.phase;
        const double fix = sync ? syncFix(*sync, wave, p, dt) : 0.0;
        switch (wave)
        {
        default:
        case kWaveFatSaw:         // slightly rounded and saturated ramp
        {
            const double y = onePoleTPT(o.lp, blepSaw(p, dt) + fix, gFat);
            return mm::tanh(1.1 * y) / mm::tanh(1.1);
        }
        case kWaveFatSquare:      // soft edges, gently clipped tops
        {
            const double y = onePoleTPT(o.lp, pulse(p, dt, duty) + fix, gFatSq);
            return mm::tanh(1.3 * y) / mm::tanh(1.3);
        }
        case kWaveAcidSaw:        // curved (capacitor charge) ramp with a sharp reset
        {
            const double r = wrap1(p + 0.5);
            const double y = 2.0 * (1.0 - mm::exp(-kAcidK * r)) * acidNorm - 1.0 - acidDc;
            return (y - polyBlep(r, dt)) / (1.0 + acidDc) + fix;   // peak back to 1
        }
        case kWaveAcidSquare:     // square made from the saw: rounded edges and tops that sag between edges
        {
            const double sq = onePoleTPT(o.lp, pulse(p, dt, duty) + fix, gAcidRound);
            const double low = onePoleTPT(o.hp, sq, coefG(std::max(1.0, 0.15 * hz), osSr));
            return (sq - low) * 0.8;
        }
        case kWavePolySaw:        // clean, exact digital-controlled ramp
            return blepSaw(p, dt) + fix;
        case kWavePolySquare:
            return pulse(p, dt, duty) + fix;
        // SH-101 VCO, after the structure of palmereta's at101v Vco101 (AGPL-3.0): one rising ramp core;
        // the pulse is a comparator on that same ramp, and both leave through the VCO's AC coupling.
        // Added here: the integrator's reset is not instant (a ~0.6 us discharge, a one-pole at 14 kHz on
        // the ramp), and the comparator edges slew a little (a one-pole at 20 kHz).
        case kWaveSHSaw:
        {
            const double y = onePoleTPT(o.lp, blepSaw(p, dt) + fix, gSHReset);
            return y - onePoleTPT(o.hp, y, gSHCouple);
        }
        case kWaveSHSquare:
        {
            const double y = onePoleTPT(o.lp, pulse(p, dt, duty) + fix, gSHEdge);
            return y - onePoleTPT(o.hp, y, gSHCouple);
        }
        // MS-20 VCO: a ramp core with a slower reset than the SH-101's, the square from a comparator on it,
        // both leave through a higher AC-coupling corner (25 Hz), which makes the square's tops tilt on low notes.
        case kWaveMSSaw:
        {
            const double y = onePoleTPT(o.lp, blepSaw(p, dt) + fix, gMSReset);
            return y - onePoleTPT(o.hp, y, gMSCouple);
        }
        case kWaveMSSquare:
        {
            const double y = onePoleTPT(o.lp, pulse(p, dt, duty) + fix, gMSEdge);
            return y - onePoleTPT(o.hp, y, gMSCouple);
        }
        case kWave808Sine:        // TR-808 bass drum style: a sine, gently rounded at the peaks (the pitch drop is in render)
            return mm::tanh(0.8 * mm::sin(2.0 * kPi * p)) / mm::tanh(0.8) + fix;
        case kWaveSine:           // pure sine at the note's pitch: no harmonics, no pitch drop
            return mm::sin(2.0 * kPi * p) + fix;
        }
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

    void reset() { a.reset(); b.reset(); dcx = dcy = prev = 0; }

    double dcBlock(double x, double sr)
    {
        const double R = 1.0 - (2.0 * kPi * 10.0 / sr);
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

struct Lfo { double pos = 0; uint32_t seed = 0; float out = 0; };   // pos in cycles; out: value, edges rounded over 1 ms
struct LaneNow { double pos = 0; float out = 0; };                  // the same for a lane

struct Voice {
    bool active = false;
    int note = 0;
    double lastBend = 0;       // bend (st) applied to this voice on the last sample
    int channel = 0;           // MIDI channel of the note (0..15): its pitch bend bends this voice (MPE)
    double glideFrom = 0;      // legato glide: pitch moves from glideFrom to note (in semitones)
    double glidePos = 1.0;     // 0..1, 1 = arrived
    float vel = 1.0f;
    float velNorm = 1.0f;      // raw MIDI velocity 0..1
    OscState osc;
    OscState uni[kUniMax - 1]; // unison copies: only their shaping filters and current phase
    double uniLead[kUniMax - 1] = {};   // how far each copy has moved away from osc 1, in cycles (Detune and Drift)
    double uniInc[kUniMax - 1] = {};    // and how much further it moves per cycle of osc 1
    double uniOff[kUniMax - 1] = {};    // phase offset now: Uni Phase and, in Beat Sync, the beating
    float uniGain[kUniMax - 1] = {};    // level of each copy now
    float uniNorm = 1.0f;               // takes the level the copies add back out
    OscState osc2;             // second oscillator: its phase is osc2Pos plus the engine's beat phase
    double osc2Pos = 0;        // osc 2's place in its cycle without the beating
    double osc2Ratio = 1.0;    // its pitch against osc 1's now, modulation included
    PlaitsReader plaits[2];    // osc 1 and osc 2 when they play a Plaits wave
    bool osc2Snap = true;      // osc 2 is starting: take osc2Pos straight from osc 1
    Envelope amp, fenv, penv, menv;
    MultiFilter filter;
    float choke = 1.0f;        // fades to 0 when stolen
    bool choking = false;
    int silentCount = 0;
    uint64_t age = 0;
    float random = 0.0f;       // mod source Random: -1..1, drawn at note on
    float mod[kModDstCount] = {};   // mod matrix: what is added to each destination now (0 when nothing is routed)
    double t808Ms = 0;         // time since the note started, for the 808 Sine pitch drop
    Saturator sat;
    ToneShelf tone;
    // Poly: what the notes share in the mono modes, each has for itself
    int player = 0;            // its set of Plaits models
    double bendS = 0;          // smoothed bend
    float polyPressure = 0, sWheel = 0, sPressure = 0, sSlide = 0;
    Lfo lfo[2];                // with Retrig on
    LaneNow lane[kLanes];      // in Retrig and Once
    float place = 0, pan = 0;  // its place in the chord, -1 (left) .. 1 (right), and where it sounds now
    bool fresh = true;         // no sample made yet
    bool released() const { return amp.stage == Envelope::kRelease; }
    bool sounding() const { return active && !choking && !amp.done(); }
};

// ---------------------------------------------------------------- engine

class Engine {
public:
    float params[kParamCount];

    Engine()
    {
        for (int i = 0; i < kParamCount; ++i) params[i] = kParamInfo[i].def;
    }

    void setSampleRate(double sr) { fSr = sr; fOsc.setSampleRate(sr * kOversample); reset(); }

    void reset()
    {
        for (auto& v : fVoices) { v.active = false; v.filter.reset(); v.sat.reset(); }
        fDec.reset();
        fBell.reset();
        fWide = false; fSame = 0;
        fSmoothInit = false;
        for (int o = 0; o < 2; ++o)
            for (int q = 0; q < kMaxPoly; ++q) { fPlaits[o][q].reset(); fPlaitsOwner[o][q] = nullptr; }
        for (int c = 0; c < 16; ++c) { fBend[c] = 0.0; fBendRaw[c] = 8192; fWheel[c] = fPressure[c] = fSlide[c] = 0.0f; }
        fBendS = 0.0;
        for (Lfo& l : fLfo) l = Lfo();
        for (Lane& l : fLane) l = Lane();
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
        const bool keyHeld = fHeldCount > 0;
        pushHeld(note, channel);
        const int seqStep = seqStepForNote();   // every note counts, so a legato note uses up its step too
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
                for (int o = 0; o < 2; ++o)
                    if (const Voice* w = fPlaitsOwner[o][q]) if (w != &v && w->active) use = std::max(use, w->sounding() ? 2 : 1);
                if (best < 0 || use < best) { best = use; v.player = q; }
            }
        }
        const float sens = params[pVelSens] * 0.01f;
        v.vel = 1.0f - sens + sens * (velocity / 127.0f);
        v.velNorm = velocity / 127.0f;
        // free running: the note joins the engine's running oscillator wherever it is.
        // phase reset: the note starts from the Osc Phase knob (sub aligned so both rise together at 0 deg).
        // phase sequencer: like phase reset, plus the phase of the step this note lands on.
        const bool seqOn = params[pSeqOn] > 0.5f;
        if (seqOn || params[pPhaseReset] > 0.5f)
        {
            const double seqDeg = seqOn ? double(params[pSeqPhase1 + seqStep]) : 0.0;
            v.osc.phase = wrap1((double(params[pOscPhase]) + seqDeg) / 360.0);
            v.osc.subPhase = 0.5 * v.osc.phase;
        }
        else
        {
            v.osc.phase = fFree.phase;
            v.osc.subPhase = fFree.subPhase;
            if (poly)                      // free running, every voice has an oscillator of its own
            {
                v.osc.subPhase = wrap1(0.5 * randomBipolar(fRandomCount + 0x5eed0000u) + 0.5);
                v.osc.phase = wrap1(2.0 * v.osc.subPhase);
            }
        }
        for (int o = 0; o < 2; ++o)
            if (plaitsModel(o) >= 0) takePlaits(o, v, seqOn || params[pPhaseReset] > 0.5f ? v.osc.phase : -1.0);
        v.osc.resetFilters();
        v.osc2.resetFilters();
        v.osc2Snap = true;
        // unison: with a set start phase every note's copies start together (plus Uni Phase); running free, Detune and
        // Drift go on from where the last note's copies were
        for (int c = 0; c < kUniMax - 1; ++c)
        {
            v.uni[c].resetFilters();
            v.uniLead[c] = (seqOn || params[pPhaseReset] > 0.5f || !uniMoves(int(params[pUniMode] + 0.5f))) ? 0.0 : fUniLead[c];
        }
        fUniSnap = true;
        fSyncSnap = true;
        if (fTransport) fUniBeat = uniBeatAtNow();
        else if (alone && (seqOn || params[pPhaseReset] > 0.5f)) fUniBeat = 0.0;
        // osc 2: while the host plays, the beating restarts from the song position (locked to the grid);
        // stopped, a phase-reset note starts both oscillators together, a free-running one keeps the beat going
        if (fTransport) fBeatPhase = beatPhaseAtNow();
        else if (alone && (seqOn || params[pPhaseReset] > 0.5f)) fBeatPhase = 0.0;
        fFreeHz = baseHz(note);
        v.random = float(randomBipolar(++fRandomCount));
        for (float& m : v.mod) m = 0.0f;
        for (int l = 0; l < 2; ++l)      // Retrig: the LFO starts again with every note that isn't legato
            if (params[l ? pLfo2Retrig : pLfo1Retrig] > 0.5f) { fLfo[l].pos = 0.0; fLfo[l].seed = fRandomCount; }
        for (int l = 0; l < kLanes; ++l)
            if (laneMode(l) != kLaneLoop) fLane[l].pos = 0.0;
        for (Lfo& l : v.lfo) { l = Lfo(); l.seed = fRandomCount; }
        for (LaneNow& l : v.lane) l = LaneNow();
        v.amp.trigger(); v.fenv.trigger(); v.penv.trigger(); v.menv.trigger();
        v.t808Ms = 0;
        v.filter.reset();
        v.sat.reset();
        v.tone.reset();
        v.choke = 1.0f; v.choking = false; v.silentCount = 0;
        v.age = ++fAgeCounter;
        if (poly) spreadChord();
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

    // ---- Plaits waves. Each oscillator has a set of models (in Poly one for each voice), played by the newest note, as on the module (so strings ring
    // on into the next note and the arpeggio goes on). The note before keeps the samples it needs for its fade.
    int plaitsModel(int o) const               // chosen for osc 1 (o = 0) or osc 2; below 0 = one of MONO's own waves
    {
        const int w = o && params[pOsc2Wave] > 0.5f ? int(params[pOsc2Wave] + 0.5f) - 1 : int(params[pWave] + 0.5f);
        return std::min(w, kWaveTotal - 1) - kWaveCount;
    }

    void takePlaits(int o, Voice& v, double startPhase)
    {
        const int q = v.player;
        Voice* const old = fPlaitsOwner[o][q];
        if (old && old != &v && old->active)
        {
            PlaitsReader& r = old->plaits[o];
            const int fade = int(0.004 * PlaitsOsc::rate()) + PlaitsReader::kTaps;
            while (int(r.written - r.pos) < fade) fPlaits[o][q].render(fPlaitsModel[o][q], fPlaitsLast[o][q], r);
        }
        v.plaits[o] = PlaitsReader();
        fPlaitsOwner[o][q] = &v;
        fPlaits[o][q].trigger(startPhase);
    }

    double plaitsSample(int o, Voice& v, int model, double hz, int row, double step)
    {
        PlaitsReader& r = v.plaits[o];
        const int q = v.player;
        if (fPlaitsOwner[o][q] == &v)
            while (r.needs())
            {
                PlaitsParams& p = fPlaitsLast[o][q];
                const float* const m = &v.mod[row ? kDstO2Harm : kDstO1Harm];
                p.hz = hz;
                p.harmonics = sPlaits[row][0] + m[0]; p.timbre = sPlaits[row][1] + m[1]; p.morph = sPlaits[row][2] + m[2];
                p.aux = std::clamp(sPlaits[row][3] + v.mod[row ? kDstO2Aux : kDstO1Aux], 0.0f, 1.0f);
                p.accent = 0.8f * v.vel;
                fPlaitsModel[o][q] = model;
                fPlaits[o][q].render(model, p, r);
            }
        return r.next(step);
    }

    // ---- phase sequencer
    // The step (0-based) for a note played now. With a tempo-synced rate it comes from the song position, so step 1
    // is on bar 1 and the same place in the song always gets the same step. There is no song position while the host
    // is stopped: there, and with Per Note, each note takes the next step, from step 1 after every start or stop.
    int seqStepForNote()
    {
        if (params[pSeqOn] < 0.5f) { fSeqNote = 0; return 0; }
        const int steps = seqSteps();
        const double q = kSeqRateQuarters[std::clamp(int(params[pSeqRate] + 0.5f), 0, kSeqRateCount - 1)];
        if (q > 0.0 && fTransport)
        {
            // a note up to 10 ms early (at most a quarter of a step) already belongs to the step it was meant for
            const double lead = std::min(0.010 * fBpm / 60.0, 0.25 * q);
            const double k = mm::floor((fPpqBlock + fSampInBlock / fSr * fBpm / 60.0 + lead) / q);
            const double m = k - steps * mm::floor(k / steps);      // the count-in before bar 1 is negative
            return std::clamp(int(m + 0.5), 0, steps - 1);
        }
        const int s = fSeqNote % steps;
        fSeqNote = (s + 1) % steps;
        return s;
    }

    // how long all its steps take, in quarter notes. Per Note has no length of its own: counted as 1/16 for each step
    int seqSteps() const { return std::clamp(int(params[pSeqSteps] + 0.5f), 1, kSeqMaxSteps); }
    double seqQuarters() const
    {
        const double q = kSeqRateQuarters[std::clamp(int(params[pSeqRate] + 0.5f), 0, kSeqRateCount - 1)];
        return (q > 0.0 ? q : 0.25) * seqSteps();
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
        fFreeHz = baseHz(note);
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
    double baseHz(int note) const
    {
        return noteHz(note + double(params[pTune]));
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
        if (params[pAmpRelease] <= Envelope::kMinRelease && v.mod[kDstAmpRelease] == 0.0f) v.choking = true;
        else { v.amp.release(); v.fenv.release(); v.penv.release(); v.menv.release(); }
    }

    // host transport, once per audio block, before render(): playing + song position in quarter notes
    void setTransport(bool playing, double ppq, double bpm)
    {
        fBpm = (bpm > 1.0 && bpm < 1000.0) ? bpm : 120.0;
        if (playing != fTransport) fSeqNote = 0;     // the pattern starts again from step 1
        fTransport = playing;
        fPpqBlock = ppq;
        fSampInBlock = 0;
        if (!playing) return;
        const double target = beatPhaseAtNow();
        double err = target - fBeatPhase;
        err -= mm::floor(err + 0.5);
        // keep the beat phase on the grid: the rates match, so the error is tiny unless the song position
        // jumped (loop, locate). A jump is applied now only when no note sounds; otherwise at the next note.
        bool sounding = false;
        for (auto& v : fVoices) if (v.active) sounding = true;
        if (std::fabs(err) < 0.01 || !sounding) fBeatPhase = target;
        const double uniTarget = uniBeatAtNow();          // the same for the unison's Beat Sync
        err = uniTarget - fUniBeat;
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

    double detuneQuarters() const { return kDetuneQuarters[std::clamp(int(params[pOsc2Detune] + 0.5f), 0, kDetuneCount - 1)]; }
    double beatHz() const { const double q = detuneQuarters(); return q > 0.0 ? fBpm / 60.0 / q : 0.0; }
    double beatPhaseAtNow() const
    {
        const double q = detuneQuarters();
        if (q <= 0.0) return 0.0;
        return wrap1((fPpqBlock + fSampInBlock / fSr * fBpm / 60.0) / q);
    }

    // ---- mod matrix sources
    static double randomBipolar(uint32_t n)          // the same n always gives the same value, -1..1
    {
        n = (n ^ 61u) ^ (n >> 16); n *= 9u; n ^= n >> 4; n *= 0x27d4eb2du; n ^= n >> 15;
        return double(n) * (2.0 / 4294967295.0) - 1.0;
    }

    static double lfoShape(int shape, double pos, uint32_t seed)
    {
        const double p = wrap1(pos);
        switch (shape)
        {
        default:
        case kLfoSine:     return mm::sin(2.0 * kPi * p);
        case kLfoTriangle: return p < 0.25 ? 4.0 * p : p < 0.75 ? 2.0 - 4.0 * p : 4.0 * p - 4.0;
        case kLfoSawUp:    return 2.0 * p - 1.0;
        case kLfoSawDown:  return 1.0 - 2.0 * p;
        case kLfoSquare:   return p < 0.5 ? 1.0 : -1.0;
        case kLfoRandom:   return randomBipolar(uint32_t(int64_t(mm::floor(pos))) + seed * 7919u + 1u);   // a step per cycle
        }
    }

    struct Lane { double pos = 0; float out = 0; LaneShape shape; };       // as LaneNow, with the points
    int laneMode(int l) const { return std::clamp(int(params[laneParam(l, 3)] + 0.5f), 0, kLaneModeCount - 1); }

    // a controller for the note on this channel: its own channel's value or the MPE master channel's, whichever is higher
    static float perNote(const float* values, int channel) { return std::max(values[channel & 15], values[0]); }

    // Poly: the mod sources that each note has for itself, one sample further
    void moveOwnSources(Voice& v, const double* lfoInc, const int* lfoSh, const double* laneInc, const bool* ownLfo, const bool* ownLane,
                        const bool* laneUsed, float lfoA, float a)
    {
        const float edge = v.fresh ? 1.0f : lfoA, ease = v.fresh ? 1.0f : a;      // a note starts with the values as they are
        for (int l = 0; l < 2; ++l)
        {
            if (!ownLfo[l]) continue;
            v.lfo[l].pos += lfoInc[l];
            v.lfo[l].out += (float(lfoShape(lfoSh[l], v.lfo[l].pos, v.lfo[l].seed)) - v.lfo[l].out) * edge;
        }
        for (int l = 0; l < kLanes; ++l)
        {
            if (!ownLane[l] || !laneUsed[l]) continue;
            const double t = laneMode(l) == kLaneOnce ? std::min(v.lane[l].pos, 1.0) : wrap1(v.lane[l].pos);
            v.lane[l].out += (float(fLane[l].shape.at(t)) - v.lane[l].out) * edge;
            v.lane[l].pos += laneInc[l];
        }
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

    struct ModKnobs { float osc, osc2, sub, res, filterDrive, filterEnv, filterDecay, drive, ampDecay, volume;
                      float ampAttack, filterAttack, pitchAttack, pitchDecay, pitchDepth, key, vel, glide, curve[6], sustain[3], release[3]; };
    ModKnobs modulated(const float* m) const
    {
        const float fEnv = std::max(0.0f, params[pFilterEnvAmt]);
        ModKnobs k = { sOsc, sOsc2, sSub, sRes, sFDrive, fEnv, params[pFDecay], sDrive, params[pAmpDecay], 1.0f,
                       params[pAmpAttack], params[pFAttack], params[pPAttack], params[pPDecay], params[pPitchDepth],
                       params[pFilterKeyTrack], params[pFilterVel], params[pGlide],
                       { params[pAmpAttackCurve] * 0.01f, params[pAmpDecayCurve] * 0.01f, params[pFAttackCurve] * 0.01f,
                         params[pFDecayCurve] * 0.01f, params[pPAttackCurve] * 0.01f, params[pPDecayCurve] * 0.01f },
                       { sSustain[0], sSustain[1], sSustain[2] }, { params[pAmpRelease], params[pFRelease], params[pPRelease] } };
        if (!fModActive) return k;
        k.osc = std::clamp(sOsc + m[kDstOscLevel], 0.0f, 2.0f);
        k.osc2 = std::clamp(sOsc2 + m[kDstOsc2Level], 0.0f, 2.0f);
        k.sub = std::clamp(sSub + m[kDstSubLevel], 0.0f, 2.0f);
        k.res = std::clamp(sRes + m[kDstResonance], 0.0f, 1.0f);
        k.filterDrive = std::clamp(sFDrive + m[kDstFilterDrive], 0.0f, 24.0f);
        k.filterEnv = std::clamp(fEnv + m[kDstFilterEnv], 0.0f, 96.0f);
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
        k.key = std::clamp(k.key + m[kDstFilterKey], 0.0f, 100.0f);
        k.vel = std::clamp(k.vel + m[kDstFilterVel], 0.0f, 100.0f);
        for (int i = 0; i < 6; ++i) k.curve[i] = std::clamp(k.curve[i] + m[kDstAmpACurve + i], -1.0f, 1.0f);
        for (int i = 0; i < 3; ++i)
        {
            k.sustain[i] = std::clamp(k.sustain[i] + m[kDstAmpSustain + 2 * i], 0.0f, 1.0f);
            k.release[i] = turned(pAmpRelease + 2 * i, m[kDstAmpRelease + 2 * i]);
        }
        return k;
    }

    // overwrites out with the left side and outR with the right one. Without outR it renders mono, with Spread off.
    void render(float* out, uint32_t frames, float* outR = nullptr)
    {
        const float tSpread = outR ? params[pSpread] * 0.01f : 0.0f;
        const float panA = float(1.0 - mm::exp(-1.0 / (0.010 * fSr)));
        // smoothed targets
        const float tOsc = dbToGain(params[pOscLevel]);
        const float tSub = dbToGain(params[pSubLevel]);
        const float tOsc2 = dbToGain(params[pOsc2Level]);
        const double osc2Tune = double(params[pOsc2Tune]) + params[pOsc2Semi] + params[pOsc2Cents] * 0.01;
        const double osc2Cents = (osc2Tune - double(std::lround(osc2Tune))) * 100.0;
        const int osc2Semi = int(std::lround(osc2Tune)) + (params[pOsc2Octave] > 0.5f ? 12 : 0);
        const bool osc2Octaves = osc2Semi % 12 == 0 && std::fabs(osc2Cents) < 0.05;   // whole octaves keep an exact ratio to osc 1
        const double osc2Ratio = osc2Octaves ? std::ldexp(1.0, osc2Semi / 12) : mm::exp2((osc2Semi + osc2Cents * 0.01) / 12.0);
        // sync: osc 2's pitch glides over 5 ms. Turning sync on or off during a note fades osc 2 out and in again.
        const double tOsc2St = osc2Semi + osc2Cents * 0.01;
        const bool wantSync = params[pOsc2Sync] > 0.5f;
        if (fSyncSnap || !fSmoothInit) { fSyncSnap = false; fSync = wantSync; sSyncOn = 1.0f; sOsc2St = tOsc2St; }
        bool osc2Moves = false;                                  // the mod matrix moves osc 2's pitch
        for (int i = 0; i < kModSlots; ++i)
            osc2Moves = osc2Moves || (params[pMod1Src + 3 * i] > 0.5f && int(params[pMod1Dst + 3 * i] + 0.5f) == kDstOsc2Pitch);
        osc2Moves = osc2Moves || int(params[pMDst] + 0.5f) == kDstOsc2Pitch;
        for (int l = 0; l < kLanes; ++l) osc2Moves = osc2Moves || int(params[laneParam(l, 0)] + 0.5f) == kDstOsc2Pitch;
        const double osc2Ease = 1.0 - mm::exp(-1.0 / (0.030 * fSr * kOversample));
        const double beatInc = beatHz() / (fSr * kOversample);   // beat phase per oversampled sample
        if (beatInc == 0.0) fBeatPhase = 0.0;                    // Off: osc 2 doubles osc 1 exactly
        // Beat: the beating's loudest point (both oscillators in phase) moves this far into each division
        const float tBeat = beatInc == 0.0 ? 0.0f : params[pOsc2Beat] * 0.01f;
        const float tOut = dbToGain(params[pOutput]);
        const int filterMode = std::clamp(int(params[pFilterMode] + 0.5f), 0, int(kFiltBypass));
        const int mode = filterMode == kFiltBypass ? int(kFiltBypass) : filterMode % kFiltModeCount;
        const int filterType = filterMode == kFiltBypass ? int(kFiltLP) : filterMode / kFiltModeCount;
        const float tCut = float(mm::log2(params[pCutoffHz] > kCutoffHzOff + 0.5f ? double(params[pCutoffHz]) : cutoffKnobHz(mode, params[pCutoff] * 0.01)));
        const float tRes = params[pResonance] * 0.01f;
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
        const float tFDrive = params[pFilterDrive];
        const float tTone = params[pDriveTone];   // -100 darker .. 0 flat .. +100 brighter
        if (!fSmoothInit)
        {
            sOsc = tOsc; sSub = tSub; sOsc2 = tOsc2; sBeat = tBeat; sOut = tOut; sCut = tCut; sRes = tRes; sDrive = tDrive; sFDrive = tFDrive; sTone = tTone;
            sUniPhase = tUniPhase; sUniDetune = tUniDetune; sUniBlend = tUniBlend;
            for (int o = 0; o < 2; ++o)
                for (int k = 0; k < 4; ++k) sPlaits[o][k] = params[pO1Harm + 4 * o + k] * 0.01f;
            sModSustain = params[pMSustain] * 0.01f;
            for (int i = 0; i < 3; ++i) sSustain[i] = params[pAmpSustain + 2 * i] * 0.01f;
            fSmoothInit = true;
        }
        const float a = 1.0f - mm::exp(-1.0f / float(0.005 * fSr));   // 5 ms smoothing

        const int driveRoute = int(params[pDriveRoute] + 0.5f);
        const int wave = std::clamp(int(params[pWave] + 0.5f), 0, kWaveTotal - 1);
        const int wave2 = params[pOsc2Wave] > 0.5f ? std::clamp(int(params[pOsc2Wave] + 0.5f), 1, kWaveTotal) - 1 : wave;
        const int model1 = plaitsModel(0), model2 = plaitsModel(1);   // Plaits model, below 0 = none
        const int row2 = params[pOsc2Wave] > 0.5f ? 1 : 0;       // a copy of osc 1's wave follows osc 1's Plaits controls
        const double plaitsStep = PlaitsOsc::rate() / (fSr * kOversample);
        for (int q = 0; q < kMaxPoly; ++q)
        {
            if (model1 < 0) fPlaitsOwner[0][q] = nullptr;
            if (model2 < 0) fPlaitsOwner[1][q] = nullptr;
        }
        // a saw's even harmonics are inverted against its fundamental: octaves up, osc 2 starts half a cycle later
        // (an octave down, a quarter) so the loudest point of the beating stays where Beat puts it
        const auto isSaw = [](int w) { return w == kWaveFatSaw || w == kWaveAcidSaw || w == kWavePolySaw || w == kWaveSHSaw || w == kWaveMSSaw; };
        const double octFlip = !osc2Octaves ? 0.0 : osc2Semi >= 12 && isSaw(wave) ? 0.5 : osc2Semi == -12 && isSaw(wave2) ? 0.25 : 0.0;
        const int subWave = std::clamp(int(params[pSubWave] + 0.5f), 0, kSubWaveCount - 1);
        const float outSign = params[pOutPhase] > 0.5f ? -1.0f : 1.0f;
        const double osSr = fSr * kOversample;
        const double chokeStep = 1.0 / (0.003 * osSr);
        const bool oneShot = params[pIgnoreNoteOff] > 0.5f;
        const double msPerOs = 1000.0 / osSr;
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
                for (int l = 0; l < 2; ++l) v.lfo[l] = fLfo[l];
                for (int l = 0; l < kLanes; ++l) { v.lane[l].pos = fLane[l].pos; v.lane[l].out = fLane[l].out; }
            }
            if (!isPoly && cur) fBendS = cur->bendS;
        }
        Voice* bendVoice = currentVoice();
        const double bendTarget = bendFor(bendVoice ? bendVoice->channel : fLastChannel());
        const double bendA = 1.0 - mm::exp(-1.0 / (0.002 * fSr));   // 2 ms: smooths stepped bend messages

        // mod matrix: the slots in use. Nothing routed = no extra work, and the sound is exactly the one without it.
        struct { int src, dst; float target; float* amt; bool gate; } slots[kModRoutes];
        int slotCount = 0;
        bool laneUsed[kLanes] = {};
        for (int i = 0; i < kModRoutes; ++i)
        {
            const bool menv = i == kModRoutes - 1;        // the mod envelope's own destination
            const int lane = menv ? -1 : i - kModSlots;   // 0 or more: a lane's own destination
            const int src = menv ? int(kSrcModEnv) : lane >= 0 ? kSrcLane1 + lane : std::clamp(int(params[pMod1Src + 3 * i] + 0.5f), 0, kModSrcCount - 1);
            const int dst = std::clamp(int(params[menv ? int(pMDst) : lane >= 0 ? laneParam(lane, 0) : pMod1Dst + 3 * i] + 0.5f), 0, kModDstCount - 1);
            const float amount = params[menv ? int(pMAmt) : lane >= 0 ? laneParam(lane, 1) : pMod1Amt + 3 * i];
            const float target = (src == kSrcOff || dst == kDstOff) ? 0.0f : amount * 0.01f * kModScale[dst];
            // the amount glides like a knob, but not when the slot is switched to something else
            if (src != fModSrc[i] || dst != fModDst[i]) { fModSrc[i] = src; fModDst[i] = dst; fModAmt[i] = target; }
            if (target == 0.0f && std::fabs(fModAmt[i]) < 1e-4f) { fModAmt[i] = 0.0f; continue; }
            // a lane on Volume works as a gate: at +100 % the note is as loud as the lane is high, at -100 % the lane ducks it
            const bool fromLane = src >= kSrcLane1 && src <= kSrcLane3;
            slots[slotCount++] = { src, dst, target, &fModAmt[i], fromLane && dst == kDstVolume };
            if (fromLane) laneUsed[src - kSrcLane1] = true;
        }
        if (slotCount == 0 && fModActive)
            for (auto& v : fVoices) for (float& m : v.mod) m = 0.0f;
        fModActive = slotCount > 0;
        double lfoInc[2]; int lfoSh[2];
        for (int l = 0; l < 2; ++l)
        {
            const int first = l ? pLfo2Shape : pLfo1Shape;
            lfoSh[l] = int(params[first] + 0.5f);
            const int rate = std::clamp(int(params[first + 1] + 0.5f), 0, kLfoRateCount - 1);
            const bool sync = rate < kLfoSyncCount;
            const double q = kLfoRateValues[rate];
            lfoInc[l] = (sync ? fBpm / 60.0 / q : q) / fSr;
            if (sync && fTransport && params[first + 2] < 0.5f)      // locked to the song position
            {
                fLfo[l].pos = (fPpqBlock + fSampInBlock / fSr * fBpm / 60.0) / q;
                fLfo[l].seed = 0;
            }
        }
        double laneInc[kLanes];
        for (int l = 0; l < kLanes; ++l)
        {
            const int rate = std::clamp(int(params[laneParam(l, 2)] + 0.5f), 0, kLaneRateCount - 1);
            const bool sync = rate < kLfoSyncCount || rate == kLaneRateSeq;
            const double q = rate == kLaneRateSeq ? seqQuarters() : kLfoRateValues[rate];
            laneInc[l] = (sync ? fBpm / 60.0 / q : q) / fSr;
            if (sync && fTransport && laneMode(l) == kLaneLoop) fLane[l].pos = (fPpqBlock + fSampInBlock / fSr * fBpm / 60.0) / q;
            if (laneUsed[l]) fLane[l].shape.set(params, l, seqSteps());
        }
        const float lfoA = float(1.0 - mm::exp(-1.0 / (0.001 * fSr)));
        const int modCh = bendVoice ? bendVoice->channel : fLastChannel();
        bool ownLfo[2], ownLane[kLanes];                  // Poly: every note has its own
        for (int l = 0; l < 2; ++l) ownLfo[l] = isPoly && params[l ? pLfo2Retrig : pLfo1Retrig] > 0.5f;
        for (int l = 0; l < kLanes; ++l) ownLane[l] = isPoly && laneMode(l) != kLaneLoop;
        const float tWheel = perNote(fWheel, modCh), tPressure = perNote(fPressure, modCh), tSlide = perNote(fSlide, modCh);

        for (uint32_t n = 0; n < frames; ++n)
        {
            float toneNow = 0.0f, mudNow = 0.0f;     // Drive Tone and Mud modulation, from the newest voice
            for (int l = 0; l < kLanes; ++l)
            {
                Lane& lane = fLane[l];
                if (laneUsed[l])
                {
                    const double t = laneMode(l) == kLaneOnce ? std::min(lane.pos, 1.0) : wrap1(lane.pos);
                    lane.out += (float(lane.shape.at(t)) - lane.out) * lfoA;
                }
                lane.pos += laneInc[l];
            }
            for (int l = 0; l < 2; ++l) fLfo[l].pos += lfoInc[l];
            for (auto& v : fVoices)
                if (v.active) v.menv.process(fSr, params[pMAttack], params[pMDecay], sModSustain, params[pMRelease], params[pMAttackCurve] * 0.01f, params[pMDecayCurve] * 0.01f, oneShot);
            if (fModActive)
            {
                for (int l = 0; l < 2; ++l)
                    fLfo[l].out += (float(lfoShape(lfoSh[l], fLfo[l].pos, fLfo[l].seed)) - fLfo[l].out) * lfoA;
                sWheel += (tWheel - sWheel) * a; sPressure += (tPressure - sPressure) * a; sSlide += (tSlide - sSlide) * a;
                for (int i = 0; i < slotCount; ++i) *slots[i].amt += (slots[i].target - *slots[i].amt) * a;
                uint64_t newest = 0;
                for (auto& v : fVoices)
                {
                    if (!v.active) continue;
                    for (float& m : v.mod) m = 0.0f;
                    if (isPoly) moveOwnSources(v, lfoInc, lfoSh, laneInc, ownLfo, ownLane, laneUsed, lfoA, a);
                    for (int i = 0; i < slotCount; ++i)
                    {
                        float x = 0.0f;
                        switch (slots[i].src)
                        {
                        case kSrcLfo1:      x = ownLfo[0] ? v.lfo[0].out : fLfo[0].out; break;
                        case kSrcLfo2:      x = ownLfo[1] ? v.lfo[1].out : fLfo[1].out; break;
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
                        case kSrcLane1: case kSrcLane2: case kSrcLane3:
                        {
                            const int l = slots[i].src - kSrcLane1;
                            x = ownLane[l] ? v.lane[l].out : fLane[l].out;
                            break;
                        }
                        default: break;
                        }
                        if (slots[i].gate && *slots[i].amt > 0.0f) x -= 1.0f;
                        v.mod[slots[i].dst] += x * *slots[i].amt;
                    }
                    if (v.age >= newest) { newest = v.age; if (!isPoly) toneNow = v.mod[kDstDriveTone]; mudNow = v.mod[kDstMud]; }
                }
            }
            sOsc += (tOsc - sOsc) * a; sSub += (tSub - sSub) * a; sOsc2 += (tOsc2 - sOsc2) * a; sBeat += (tBeat - sBeat) * a; sOut += (tOut - sOut) * a;
            sCut += (tCut - sCut) * a; sRes += (tRes - sRes) * a; sDrive += (tDrive - sDrive) * a; sFDrive += (tFDrive - sFDrive) * a; sTone += (tTone - sTone) * a;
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
                    for (auto& v : fVoices) for (double& lead : v.uniLead) lead = 0.0;
            }
            for (int o = 0; o < 2; ++o)
                for (int k = 0; k < 4; ++k) sPlaits[o][k] += (params[pO1Harm + 4 * o + k] * 0.01f - sPlaits[o][k]) * a;
            sModSustain += (params[pMSustain] * 0.01f - sModSustain) * a;
            for (int i = 0; i < 3; ++i) sSustain[i] += (params[pAmpSustain + 2 * i] * 0.01f - sSustain[i]) * a;
            fUniTime += 1.0 / fSr;
            sOsc2St += (tOsc2St - sOsc2St) * a;
            if (fSync == wantSync && sSyncOn > 0.999f) sSyncOn = 1.0f;
            else
            {
                sSyncOn += ((fSync == wantSync ? 1.0f : 0.0f) - sSyncOn) * a;
                if (fSync != wantSync && sSyncOn < 2e-3f) { fSync = wantSync; for (auto& v : fVoices) v.osc2Snap = true; }
            }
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
                    knobs[vi].osc2 *= sSyncOn;
                    const float toneMod = isPoly ? fVoices[vi].mod[kDstDriveTone] : 0.0f;
                    tones[vi] = toneMod == 0.0f ? sharedTone : toneAt(std::clamp(sTone + toneMod, -100.0f, 100.0f));
                    Voice& pv = fVoices[vi];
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
                    if (!fVoices[vi].choking)     // a Plaits wave was chosen during the note
                        for (int o = 0; o < 2; ++o)
                            if ((o ? model2 : model1) >= 0 && fPlaitsOwner[o][fVoices[vi].player] != &fVoices[vi]) takePlaits(o, fVoices[vi], -1.0);
                    const double move = fVoices[vi].mod[kDstOsc2Pitch];
                    fVoices[vi].osc2Ratio = fSync ? mm::exp2((sOsc2St + move) / 12.0) : move != 0.0 ? osc2Ratio * mm::exp2(move / 12.0) : osc2Ratio;
                }

            // the right side has its own Mud and decimator only while it differs from the left
            if (panned && !fWide) { fWide = true; fDecR = fDec; fBellR = fBell; }
            if (fWide && bellOn) { fBellR.b0 = fBell.b0; fBellR.b1 = fBell.b1; fBellR.b2 = fBell.b2; fBellR.a1 = fBell.a1; fBellR.a2 = fBell.a2; }
            for (int os = 0; os < kOversample; ++os)
            {
            // the free-running oscillator keeps turning between notes, at the last note's pitch
            Oscillator::advance(fFree, std::min(fFreeHz / osSr, 0.5));
            fBeatPhase += beatInc; if (fBeatPhase >= 1.0) fBeatPhase -= 1.0;
            fUniBeat += uniBeatInc; if (fUniBeat >= 1.0) fUniBeat -= 1.0;
            float mix = 0.0f, mixR = 0.0f;
            for (int vi = 0; vi < kMaxVoices; ++vi)
            {
                Voice& v = fVoices[vi];
                if (!v.active) continue;
                const ModKnobs& k = knobs[vi];
                const ToneNow& tn = tones[vi];

                const float ampE = v.amp.process(osSr, k.ampAttack, k.ampDecay, k.sustain[0], k.release[0], k.curve[0], k.curve[1], oneShot, true);
                const float filE = v.fenv.process(osSr, k.filterAttack, k.filterDecay, k.sustain[1], k.release[1], k.curve[2], k.curve[3], oneShot);
                const float pitE = v.penv.process(osSr, k.pitchAttack, k.pitchDecay, k.sustain[2], k.release[2], k.curve[4], k.curve[5], oneShot);

                float osc = 0.0f;
                {
                    if (v.glidePos < 1.0)
                        v.glidePos = std::min(1.0, v.glidePos + (k.glide > 0.05f ? 1.0 / (0.001 * k.glide * fSr * kOversample) : 1.0));
                    // pitch bend follows the sounding note; a voice fading out after a retrigger keeps its pitch
                    const double bend = v.choking ? v.lastBend : isPoly ? v.bendS : fBendS;
                    v.lastBend = bend;
                    double note = gliding(v) + bend
                                + params[pTune] + double(pitE) * k.pitchDepth + double(v.mod[kDstPitch]);
                    if (wave == kWave808Sine) { note += drop808(v.t808Ms); v.t808Ms += msPerOs; }
                    const double hz = noteHz(note);
                    const double dt = std::min(hz / osSr, 0.5);
                    double o = 0.0;
                    if (model1 < 0) o = fOsc.main(v.osc, wave, dt, hz, osSr) * k.osc;
                    else if (k.osc > 0.00001f) o = plaitsSample(0, v, model1, hz, 0, plaitsStep) * k.osc;
                    if (uniOn && model1 < 0)      // the Plaits models have no unison copies
                    {
                        double sum = 0.0;
                        for (int c = 0; c < kUniMax - 1; ++c)
                        {
                            if (v.uniGain[c] <= 0.0f) continue;
                            const double r = uniRatio(fUniMode, c), rate = r + v.uniInc[c];
                            // whole ratios follow osc 1's cycle, the halves its double cycle (the sub's phase)
                            const double base = r == mm::floor(r) ? r * v.osc.phase : 2.0 * r * v.osc.subPhase;
                            v.uniLead[c] += dt * v.uniInc[c];
                            v.uni[c].phase = wrap1(base + v.uniLead[c] + v.uniOff[c]);
                            sum += fOsc.main(v.uni[c], wave, std::min(rate * dt, 0.5), rate * hz, osSr) * v.uniGain[c];
                        }
                        o = (o + sum * k.osc) * v.uniNorm;
                    }
                    // osc 2: the same wave, beatHz above osc 1's pitch + Osc 2 Tune (follows glide, pitch envelope and
                    // the 808 drop). One octave up it runs at 2 x hz + beatHz and beats against osc 1's 2nd harmonic at
                    // the same rate. In unison and at -12, +12, +24 and +36 its cycle is locked to osc 1's; at the other
                    // intervals there is no common cycle, so it starts with osc 1 and runs on at its own pitch.
                    // Hard sync: its cycle starts again with osc 1's. The beating then moves the point it starts from, so the
                    // sound changes once per division.
                    if (model2 >= 0)
                    {
                        if (k.osc2 > 0.00001f)    // no sync either: they can't be started again in the middle of a cycle
                            o += plaitsSample(1, v, model2, v.osc2Ratio * hz + beatInc * osSr, row2, plaitsStep) * k.osc2;
                        v.osc2Snap = true;
                    }
                    else if (k.osc2 > 0.00001f && fSync)
                    {
                        const double r = v.osc2Ratio, start = fBeatPhase - double(sBeat) + double(v.mod[kDstOsc2Phase]), t = v.osc.phase;
                        const double hz2 = r * hz + beatInc * osSr, dt2 = std::min(hz2 / osSr, 0.5);
                        const SyncEdge edge = { r * t, r * (1.0 - t), t, dt, wrap1(r + start), wrap1(start) };
                        v.osc2.phase = wrap1(r * t + start);
                        o += fOsc.main(v.osc2, wave2, dt2, hz2, osSr, 0.5, &edge) * k.osc2;
                    }
                    else if (k.osc2 > 0.00001f)
                    {
                        const bool locked = osc2Octaves && osc2Semi >= -12 && !osc2Moves;
                        if (locked || v.osc2Snap)
                        {
                            const double at = (osc2Semi == -12 ? v.osc.subPhase : osc2Ratio * v.osc.phase) + octFlip;
                            double off = at - v.osc2Pos; off -= mm::floor(off + 0.5);
                            // the interval was changed during the note: slide into lock in about 0.1 s, without a click
                            if (v.osc2Snap || std::fabs(off) < 1e-6) v.osc2Pos = at;
                            else v.osc2Pos += off * osc2Ease;
                            v.osc2Snap = false;
                        }
                        v.osc2.phase = wrap1(v.osc2Pos + fBeatPhase - double(sBeat) + double(v.mod[kDstOsc2Phase]));
                        const double hz2 = v.osc2Ratio * hz + beatInc * osSr;
                        o += fOsc.main(v.osc2, wave2, std::min(hz2 / osSr, 0.5), hz2, osSr) * k.osc2;
                        v.osc2Pos = wrap1(v.osc2Pos + v.osc2Ratio * dt);
                    }
                    else v.osc2Snap = true;
                    if (k.sub > 0.0f) o += Oscillator::sub(v.osc, subWave, 0.5 * dt) * k.sub;
                    osc = float(o);
                    Oscillator::advance(v.osc, dt);
                }

                float s = osc;
                s *= ampE;

                if (driveRoute == kRoutePreFilter) s = float(v.tone.process(v.sat.process(s, k.drive, driveType, osSr), toneG, tn.boost, tn.lpG, tn.dark));

                const double keyOct = k.key * 0.01
                                    * (gliding(v) + v.lastBend - kRootNote) / 12.0;
                const double envOct = double(filE) * k.filterEnv / 12.0;
                // velocity: full velocity = cutoff as set; softer notes close the filter (up to 4 octaves at 100 %)
                const double velOct = (double(v.velNorm) - 1.0) * k.vel * 0.01 * 4.0;
                const double cutoff = mm::exp2(double(sCut) + keyOct + envOct + velOct + double(v.mod[kDstCutoff]));
                s = float(v.filter.process(s, mode, cutoff, k.res, osSr, k.filterDrive, filterType));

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
                fUniLead[c] = bendVoice->uniLead[c] = bendVoice->uniLead[c] - mm::floor(bendVoice->uniLead[c]);
        fSampInBlock += frames;
    }

private:
    double fSr = 48000.0;
    Voice fVoices[kMaxVoices];
    Oscillator fOsc;
    OscState fFree;                 // free-running oscillator phase (used when Phase Reset is off)
    double fFreeHz = noteHz(kRootNote);
    int fHeld[128];                 // keys held down, oldest first (for legato)
    int fHeldCh[128];               // their MIDI channels (MPE: each note has its own)
    double fBend[16] = {};          // pitch bend per MIDI channel, semitones
    int fBendRaw[16] = {8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192, 8192};
    float fWheel[16] = {}, fPressure[16] = {}, fSlide[16] = {};   // mod sources per MIDI channel, 0..1
    float sWheel = 0, sPressure = 0, sSlide = 0;                    // smoothed, for the sounding note
    Lfo fLfo[2];
    Lane fLane[kLanes];
    uint32_t fRandomCount = 0;
    int fModSrc[kModRoutes] = {}, fModDst[kModRoutes] = {};
    float fModAmt[kModRoutes] = {};  // smoothed amounts, in the destination's unit
    double fUniLead[kUniMax - 1] = {};                    // unison: the last note's leads
    double fUniBeat = 0, fUniTime = 0;                      // Beat Sync's phase in cycles, Drift's clock in seconds
    PlaitsOsc fPlaits[2][kMaxPoly];                         // osc 1 and osc 2; the mono modes use the first
    Voice* fPlaitsOwner[2][kMaxPoly] = {};                  // the voice each one plays for
    int fPlaitsModel[2][kMaxPoly] = {};
    PlaitsParams fPlaitsLast[2][kMaxPoly];
    float sPlaits[2][4] = {};                               // harmonics, timbre, morph and aux, smoothed
    bool fSyncSnap = true, fSync = false;                   // a note has just started; sync as it sounds now
    float sSyncOn = 1.0f;                                   // osc 2's fade while sync changes
    double sOsc2St = 0;                                     // osc 2's pitch in semitones, smoothed (for sync)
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
    double fBeatPhase = 0;          // osc 2's phase lead over osc 1, in cycles (the beating)
    double fBpm = 120.0, fPpqBlock = 0;
    bool fTransport = false;
    int fSeqNote = 0;               // phase sequencer: the next note's step when it counts notes
    uint64_t fSampInBlock = 0;
    float sOsc2 = 0, sBeat = 0;
    float sOsc = 1, sSub = 0, sOut = 1, sCut = 14, sRes = 0, sDrive = 0, sFDrive = 0, sTone = 0;
};

} // namespace mono
