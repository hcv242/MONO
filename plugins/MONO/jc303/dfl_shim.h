// SPDX-License-Identifier: AGPL-3.0-or-later
// MONO shim: the few rosic / chowdsp math_approx helpers the JC303 diode ladder uses.
#pragma once
#include "../MonoMath.hpp"
#include <cmath>
#ifndef INLINE
#define INLINE inline
#endif
#ifndef PI
#define PI 3.1415926535897932384626433832795
#endif
inline double dB2amp(double dB) { return mm::exp(dB * 0.11512925464970228420089957273422); }
namespace math_approx {
  // the original is chowdsp's 7th-order tanh approximation; std::tanh is the exact curve it approximates
  template <int Order> inline double tanh(double x) { return mm::tanh(x); }
}
