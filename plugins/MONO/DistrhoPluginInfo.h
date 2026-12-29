#ifndef DISTRHO_PLUGIN_INFO_H_INCLUDED
#define DISTRHO_PLUGIN_INFO_H_INCLUDED

#define DISTRHO_PLUGIN_BRAND   "MONO"
#define DISTRHO_PLUGIN_NAME    "MONO"
// permanent IDs: never change them once released
#define DISTRHO_PLUGIN_URI     "urn:mono:synth"
#define DISTRHO_PLUGIN_CLAP_ID "mono.synth"

// permanent plugin IDs (VST3/VST2): never change them, or hosts treat it as a different plugin
#define DISTRHO_PLUGIN_BRAND_ID  MnSy
#define DISTRHO_PLUGIN_UNIQUE_ID Mno1

#define DISTRHO_PLUGIN_HAS_UI          0
#define DISTRHO_PLUGIN_IS_RT_SAFE      1
#define DISTRHO_PLUGIN_IS_SYNTH        1
#define DISTRHO_PLUGIN_NUM_INPUTS      0
#define DISTRHO_PLUGIN_NUM_OUTPUTS     2
#define DISTRHO_PLUGIN_WANT_MIDI_INPUT 1
#define DISTRHO_PLUGIN_WANT_PROGRAMS   1   // 32 preset slots, recalled by MIDI program change 0..31
#define DISTRHO_PLUGIN_WANT_STATE      1   // the saved slots, kept in the plugin state
#define DISTRHO_PLUGIN_WANT_FULL_STATE 1
#define DISTRHO_PLUGIN_WANT_TIMEPOS    1   // host tempo + song position for the Osc 2 Detune beat sync

// VST3: how many of the last parameters come first in the list the host sees (Preset Write, Preset Load), see tools/patch_dpf.py
#define MONO_LISTED_FIRST              2

#define DISTRHO_PLUGIN_VST3_CATEGORIES "Instrument|Drum"
#define DISTRHO_PLUGIN_CLAP_FEATURES   "instrument", "drum-machine", "synthesizer", "mono"
#define DISTRHO_PLUGIN_LV2_CATEGORY    "lv2:InstrumentPlugin"

#endif
