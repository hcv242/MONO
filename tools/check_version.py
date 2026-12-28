#!/usr/bin/env python3
"""Checks the version number: MONO.amxd shows the one in plugins/MONO/MonoVersion.hpp, the plugin parameter that
carries it fits vst~'s 12 characters, and it went up if the device or the plugin changed since an earlier commit.
Usage: python3 tools/check_version.py [earlier commit, default origin/main]   (from the repository root)"""
import json, re, subprocess, sys

HEADER = "plugins/MONO/MonoVersion.hpp"
def parse(text):
    return tuple(int(re.search(r"#define MONO_VERSION_%s (\d+)" % p, text).group(1)) for p in ("MAJOR", "MINOR", "MICRO"))
def git(*args):
    return subprocess.run(("git",) + args, capture_output=True, text=True)

now = parse(open(HEADER).read())
text = ".".join(map(str, now))
bad = []
if len("MONO " + text) > 12: bad.append("'MONO %s' is longer than 12 characters" % text)
raw = open("m4l/MONO.amxd", "rb").read()
boxes = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])["patcher"]["boxes"]
if not any(b["box"].get("text") == "DEVICE " + text for b in boxes):
    bad.append("m4l/MONO.amxd does not show %s: run python3 m4l/make_amxd.py m4l/MONO.amxd" % text)

base = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else "origin/main"
if git("cat-file", "-e", base + "^{commit}").returncode:
    print("no commit %s to compare with" % base)       # e.g. the first push of a branch
else:
    old = git("show", "%s:%s" % (base, HEADER))
    changed = git("diff", "--name-only", base, "--", "plugins", "m4l/MONO.amxd", "tools/patch_dpf.py").stdout.split()
    if changed and old.returncode == 0 and now <= parse(old.stdout):
        bad.append("%s changed, but the version is still %s: raise it in %s" % (", ".join(changed), text, HEADER))

print("version", text)
for b in bad: print("FAIL:", b)
sys.exit(1 if bad else 0)
