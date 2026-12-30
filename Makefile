#!/usr/bin/make -f
# MONO top-level Makefile
all: dpf/Makefile.plugins.mk
	python3 tools/patch_dpf.py dpf   # idempotent: also patches a DPF checkout from an older build
	$(MAKE) -C plugins/MONO

dpf/Makefile.plugins.mk:
	git clone --depth 1 --recursive https://github.com/DISTRHO/DPF.git dpf
	python3 tools/patch_dpf.py dpf

PLAITS = -Iplugins/MONO/eurorack plugins/MONO/MonoPlaits.cpp
test:
	mkdir -p build/renders
	$(CXX) -O2 -std=c++17 tools/render_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/render_test
	./build/render_test build/renders
	$(CXX) -O3 -std=c++17 tools/mod_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/mod_test
	./build/mod_test
	$(CXX) -O3 -std=c++17 tools/unison_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/unison_test
	./build/unison_test
	$(CXX) -O3 -std=c++17 tools/osc2_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/osc2_test
	./build/osc2_test
	$(CXX) -O3 -std=c++17 tools/meter_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/meter_test
	./build/meter_test
	$(CXX) -O3 -std=c++17 tools/lfo_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/lfo_test
	./build/lfo_test
	$(CXX) -O3 -std=c++17 tools/filter_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/filter_test
	./build/filter_test
	$(CXX) -O3 -std=c++17 tools/scale_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/scale_test
	./build/scale_test
	$(CXX) -O3 -std=c++17 tools/plaits_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/plaits_test
	./build/plaits_test
	$(CXX) -O3 -std=c++17 tools/voice_test.cpp $(PLAITS) plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/voice_test
	./build/voice_test
	$(CXX) -O3 -std=c++17 tools/sfz_test.cpp $(PLAITS) plugins/MONO/MonoSfz.cpp plugins/MONO/jc303/dfl_DiodeLadderFilter.cpp -o build/sfz_test -lpthread
	./build/sfz_test
	$(CXX) -O3 -ffast-math -std=c++17 tools/math_test.cpp -o build/math_test
	./build/math_test

clean:
	$(MAKE) -C plugins/MONO clean
	rm -rf bin build

.PHONY: all test clean
