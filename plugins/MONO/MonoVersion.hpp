// SPDX-License-Identifier: GPL-3.0-only
// MONO - the version number, the only place it is written. Raise it for every build that is handed out, device or
// plugin (then run m4l/make_amxd.py, which reads it from here). tools/check_version.py checks that this was done.
#pragma once

#define MONO_VERSION_MAJOR 1
#define MONO_VERSION_MINOR 11
#define MONO_VERSION_MICRO 0

#define MONO_VERSION_STR_(x) #x
#define MONO_VERSION_STR(x) MONO_VERSION_STR_(x)
#define MONO_VERSION MONO_VERSION_STR(MONO_VERSION_MAJOR) "." MONO_VERSION_STR(MONO_VERSION_MINOR) "." MONO_VERSION_STR(MONO_VERSION_MICRO)
