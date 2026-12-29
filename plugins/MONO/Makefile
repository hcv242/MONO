#!/usr/bin/make -f
NAME = MONO
FILES_DSP = MonoPlugin.cpp MonoPlaits.cpp MonoSfz.cpp jc303/dfl_DiodeLadderFilter.cpp
DPF_PATH ?= ../../dpf
DPF_TARGET_DIR = ../../bin
DPF_BUILD_DIR = ../../build/MONO
include $(DPF_PATH)/Makefile.plugins.mk
BUILD_CXX_FLAGS += -std=gnu++17 -Ieurorack
TARGETS += vst3   # VST3 only: Max could pick the VST2, whose parameter names are cut to 8 characters
all: $(TARGETS)
