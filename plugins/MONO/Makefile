#!/usr/bin/make -f
NAME = MONO
FILES_DSP = MonoPlugin.cpp jc303/dfl_DiodeLadderFilter.cpp
DPF_PATH ?= ../../dpf
DPF_TARGET_DIR = ../../bin
DPF_BUILD_DIR = ../../build/MONO
include $(DPF_PATH)/Makefile.plugins.mk
BUILD_CXX_FLAGS += -std=gnu++17
TARGETS += vst3 vst2 clap lv2_dsp
all: $(TARGETS)
