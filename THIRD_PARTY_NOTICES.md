# Third-party notices

MONO as a whole is distributed under AGPL-3.0 (see `LICENSE`), because it includes AGPL-3.0 code (the TB-303 JC filter). The files that hold GPL-3.0 code (`plugins/MONO/MonoDSP.hpp`, `plugins/MONO/MonoPlugin.cpp`) stay GPL-3.0-only (full text in `LICENSE-GPL-3.0`) and are combined with the AGPL code under section 13 of the GPL-3.0. It includes code adapted from the following projects.

## SH-101 oscillator: at101v Vco101 (palmereta/audio_tools)

The SH-101 Saw / Square waves in `plugins/MONO/MonoDSP.hpp` (`Oscillator`) follow the structure of
`plugins/at101v/Source/dsp/Vco101.h` from https://github.com/palmereta/audio_tools, AGPL-3.0
(the full text is MONO's `LICENSE`): one rising ramp core, the pulse from a comparator on that ramp, AC coupled.

## TB-303 JC filter (was "Spicy 303"): JC303 diode ladder (David Lowenfels)

`plugins/MONO/jc303/dfl_DiodeLadderFilter.h`, `dfl_DiodeLadderFilter.cpp` and `dfl_TB303OutputNetwork.h`, from
https://github.com/midilab/jc303 (`src/dsp/open303/`), Copyright (C) 2026 David Lowenfels, AGPL-3.0-or-later
(the full text is MONO's `LICENSE`). Its public interface is modeled on rosic::TeeBeeFilter (Open303, MIT, Copyright (c) 2009 Robin Schmidt).
Changes: the rosic and chowdsp math_approx includes are replaced by `plugins/MONO/jc303/dfl_shim.h` (INLINE, PI, dB2amp, and std::tanh in place of math_approx::tanh<7>).
MONO's wrapper (`SpicyFilter` in `MonoDSP.hpp`) adds the VCF input coupling and a +8 dB level match.

## Juno-106 filter: Ultramaster KR-106
From https://github.com/kayrockscreenprinting/ultramaster_kr106, `Source/DSP/KR106VCF.h` (`VCF`), used in
`plugins/MONO/MonoDSP.hpp` (`Juno106Filter`). GPL-3.0 (the full text is MONO's `LICENSE-GPL-3.0`).
KR-106 is a JUCE port of Ultramaster Group's 2001 KR-106 software synth; its VCF is calibrated against
Juno-6 / Juno-106 hardware measurements.

## SH-101 filter: sh101-vcf
From https://github.com/bk40-home/sh101-vcf, `sh101_vcf.h`, used in `plugins/MONO/MonoDSP.hpp` (`SH101Filter`).
Copyright (C) 2026 Kris Bishop (bk40-home). GPL-3.0-only (the full text is MONO's `LICENSE-GPL-3.0`).
Its structure follows fm-106's `fm106_vcf.h` (https://github.com/PatttF/fm-106, GPL-3.0).

## Juno-60 filter: Hera Juno-60 VCF
From https://github.com/jpcima/Hera, `Source/VCF/JpcVCF.dsp` (Faust), used in `plugins/MONO/MonoDSP.hpp` (`JunoFilter`).
That file is ISC licensed (`SPDX-License-Identifier: ISC`, `declare license "ISC"`); the rest of Hera is GPL-3.0 and none of it is used here.

```
Copyright (c) Jean Pierre Cimalando

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

## Moog filter (was "Fat"): Moog ladder "Improved" model
From https://github.com/ddiakopoulos/MoogLadders, `src/ImprovedModel.h`, used in `plugins/MONO/MonoDSP.hpp` (`FatFilter`).

```
Copyright 2012 Stefano D'Angelo <zanga.mail@gmail.com>

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THIS SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

## TB-303 filter (was "Acid"): Open303 TeeBeeFilter (TB_303 mode)
From https://github.com/RobinSchmidt/Open303, `Source/DSPCode/rosic_TeeBeeFilter.h/.cpp`, used in `plugins/MONO/MonoDSP.hpp` (`AcidFilter`).

```
The Open303 source code is released under the terms of the MIT license:

The MIT License

Copyright (c) 2009 Robin Schmidt (www.rs-met.com)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```
