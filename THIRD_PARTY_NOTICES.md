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
Changes: the rosic and chowdsp math_approx includes are replaced by `plugins/MONO/jc303/dfl_shim.h` (INLINE, PI, dB2amp, and std::tanh in place of math_approx::tanh<7>). The cutoff floor in `setCutoff` is lowered from 200 Hz to 120 Hz.
MONO's wrapper (`SpicyFilter` in `MonoDSP.hpp`) adds the VCF input coupling and a +8 dB level match.

## Juno-106 filter: Ultramaster KR-106
From https://github.com/kayrockscreenprinting/ultramaster_kr106, `Source/DSP/KR106VCF.h` (`VCF`), used in
`plugins/MONO/MonoDSP.hpp` (`Juno106Filter`). GPL-3.0 (the full text is MONO's `LICENSE-GPL-3.0`).
KR-106 is a JUCE port of Ultramaster Group's 2001 KR-106 software synth; its VCF is calibrated against
Juno-6 / Juno-106 hardware measurements.

## POLY filter: Korg35 topology (Will Pirkle)
The LP / BP / HP filter in `m4l/poly_voice.genexpr` is a new implementation of the published Korg35 low pass and high pass
structures (Will Pirkle, application notes AN-5 and AN-6). Its response is matched to the multi filter of Para, a Max for Live device by Fors.
No file or code of Para is included.

## POLY analog filters: Pulp (Daniel Raffel)
The Juno, Jupiter-8, Prophet-5 and Minimoog filters in `m4l/poly_voice.genexpr` (`cascade` and where its settings are worked out) and their tables in
`m4l/poly_spec.py` (`filter_tables`) are adapted from `core/signal/include/pulp/signal/ota_cascade_filter.hpp` and `analog_vcf.hpp` of
https://github.com/Generous-Corp/pulp. Changes: rewritten in GenExpr, the cutoff in Hz, no oversampler of its own, levels matched, another random source for the drift.

MIT License

Copyright (c) 2026 Daniel Raffel

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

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

## Moog filter (was "Fat"): zero-delay non-linear transistor ladder
`FatFilter` in `plugins/MONO/MonoDSP.hpp` follows the "cheap non-linear zero-delay filter" ladder that
Teemu Voipio ("mystran") posted as example code on the KVR Audio DSP forum in 2012 ("Cheap non-linear
zero-delay filters"). It replaced the D'Angelo & Välimäki "Improved" model (ddiakopoulos/MoogLadders,
ISC) used in earlier versions; no code from that model remains.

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

## Audio file decoders of the SFZ wave: miniaudio 0.11.26 and stb_vorbis
`plugins/MONO/miniaudio/miniaudio.h` (https://miniaud.io, David Reid; it includes dr_wav, dr_flac and dr_mp3) and
`plugins/MONO/miniaudio/stb_vorbis.c` (https://github.com/nothings/stb, Sean Barrett), both unchanged.

miniaudio:
```
This software is available as a choice of the following licenses. Choose
whichever you prefer.

===============================================================================
ALTERNATIVE 1 - Public Domain (www.unlicense.org)
===============================================================================
This is free and unencumbered software released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or distribute this
software, either in source code form or as a compiled binary, for any purpose,
commercial or non-commercial, and by any means.

In jurisdictions that recognize copyright laws, the author or authors of this
software dedicate any and all copyright interest in the software to the public
domain. We make this dedication for the benefit of the public at large and to
the detriment of our heirs and successors. We intend this dedication to be an
overt act of relinquishment in perpetuity of all present and future rights to
this software under copyright law.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

For more information, please refer to <http://unlicense.org/>

===============================================================================
ALTERNATIVE 2 - MIT No Attribution
===============================================================================
Copyright 2026 David Reid

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

stb_vorbis:
```
This software is available under 2 licenses -- choose whichever you prefer.
------------------------------------------------------------------------------
ALTERNATIVE A - MIT License
Copyright (c) 2017 Sean Barrett
Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
------------------------------------------------------------------------------
ALTERNATIVE B - Public Domain (www.unlicense.org)
This is free and unencumbered software released into the public domain.
Anyone is free to copy, modify, publish, use, compile, sell, or distribute this
software, either in source code form or as a compiled binary, for any purpose,
commercial or non-commercial, and by any means.
In jurisdictions that recognize copyright laws, the author or authors of this
software dedicate any and all copyright interest in the software to the public
domain. We make this dedication for the benefit of the public at large and to
the detriment of our heirs and successors. We intend this dedication to be an
overt act of relinquishment in perpetuity of all present and future rights to
this software under copyright law.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```
