#!/usr/bin/env python3
"""Approximate PNG preview of the device's presentation view (for checking layout without Max). The device runs in tools/maxsim.py first,
so everything stands where the patch puts it.
Usage: preview.py MONO.amxd out.png [all] ["Control=value" ...]   (all = with the ENV / MOD / LFO panels open;
"Osc Tab=1" = the second tab, "Wave=20" = a Plaits wave, "Shape=12" = the 12th shape in the LFO editor)"""
import os, sys, math
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from maxsim import Device, LIVE, load
src, out = sys.argv[1], sys.argv[2]
P = load(src); D = Device(P).start()
METER_AT = {}; HUES = [D.box[D.W[(D.find("sel 0 1 2 3 4 5 6 7 8 9 10 11 12")[0], k)][0][0]]["text"] for k in range(13)]
for a in sys.argv[3:]:
    if a == "all":
        for n in list(D.name):
            if n.endswith(" Open"): D.set(n, 1)
    elif a.startswith("Meter "): n, v = a.split("="); v, h = (v + ":0").split(":")[:2]; METER_AT[n] = float(v), tuple(int(float(q) * 255) for q in HUES[int(h)].split()[:3])
    elif a.startswith("Shape="): D.out([i for i, b in D.box.items() if (b.get("items") or [""])[0] == "SHAPES"][0], 0, [int(a[6:])])
    else: n, v = a.split("="); D.set(n, float(v) if "." in v else int(v))
    D.flush()
for n, r in D.at.items(): D.box[D.name[n]]["presentation_rect"] = r
for i, b in D.box.items():
    if b["maxclass"] in LIVE and "v" in D.S.get(i, {}): b["saved_attribute_attributes"]["valueof"]["parameter_initial"] = [D.S[i]["v"]]
bx = [b["box"] for b in reversed(P["boxes"])]  # first listed = drawn on top
W, H, S = int(D.width), 169, 2
im = Image.new('RGB', (W * S, H * S), 'white'); dr = ImageDraw.Draw(im)
col = lambda c: tuple(int(v * 255) for v in c[:3])
F = lambda sz: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', int(sz * S))
def ptext(t, x, y, w, size, color, just=1):
    f = F(size); tw = dr.textlength(t, font=f)
    dr.text((x + (w - tw) / 2 if just == 1 else x, y), t, fill=color, font=f)
P0 = [b for b in bx if b.get('presentation')]; KN = next(b['bgcolor'] for b in bx if b.get('shape') == 1)
nums = {b['varname']: b for b in bx if b.get('maxclass') == 'live.numbox' and b.get('presentation')}
for b in bx:
    if not b.get('presentation') or b.get('hidden'): continue
    x, y, w, h = [v * S for v in b['presentation_rect']]; mc = b['maxclass']
    v = b.get('saved_attribute_attributes', {}).get('valueof', {})
    if mc == 'panel' and b.get('shape') == 1:                                   # a knob's disc, in the colour of what moves the knob
        hue = next((METER_AT["Meter " + n][1] for n in [q["varname"][4:] for q in P0 if q.get("varname", "").startswith("Pie ") and abs(q["presentation_rect"][0] + q["presentation_rect"][2] / 2 - (x + w / 2) / S) < .2 and abs(q["presentation_rect"][1] + q["presentation_rect"][3] / 2 - (y + h / 2) / S) < .2] if "Meter " + n in METER_AT), None)
        f = col(b['bgcolor']); f = f if hue is None else tuple(int(.3 * p + .7 * q) for p, q in zip(hue, f))
        dr.ellipse([x, y, x + w, y + h], fill=f, outline=col(b['bordercolor']), width=b.get('border', 0) * S)
    elif mc == 'dial':
        if "Meter " + b["varname"][4:] in METER_AT:
            at, hue = METER_AT["Meter " + b["varname"][4:]]; f = tuple(int(.3 * p + .7 * q) for p, q in zip(hue, col(KN))); dr.pieslice([x, y, x + w, y + h], 135, 135 + 270 * at, fill=tuple(int(.7 * p + .3 * q) for p, q in zip(hue, f)))
    elif mc == 'panel':
        dr.rounded_rectangle([x, y, x + w, y + h], radius=b.get('rounded', 0) * S, fill=col(b['bgcolor']),
                             outline=col(b['bordercolor']) if b.get('border') else None, width=b.get('border', 0) * S)
    elif mc == 'live.comment':
        j = b.get('textjustification', 1)
        tw = dr.textlength(b['text'], font=F(b['fontsize'] * 0.92))
        ptext(b['text'], x + (w - tw if j == 2 else 0), y + 2 * S, w, b['fontsize'] * 0.92, col(b['textcolor']), min(j, 1) if j != 2 else 0)
    elif mc == 'live.dial' and b.get('varname', '').startswith('Meter '):      # a needle: "Meter Cutoff Hz=0.7:6" shows it there, in the colour of LFO 6
        at = METER_AT.get(b['varname'])
        if at is not None:
            at, hue = at
            ang = math.radians(-135 + 270 * at); cx = x + w / 2; cy = y + 12.5 * w / 39.0; r = 11.5 * w / 39.0
            dr.line([cx, cy, cx + math.sin(ang) * r * 0.85, cy - math.cos(ang) * r * 0.85], fill=hue, width=2 * S)
    elif mc == 'live.dial':
        r = min(w, h - 10 * S) / 2 * 0.86; cx = x + w / 2; cy = y + r + S
        if b['activedialcolor'][3] > 0:
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col(b['activedialcolor']), outline=col(b['dialcolor']), width=2 * S)
        else:   # Live draws only the needle: arc centre ~12.7 px below the top, needle ~11.5 px long
            cy = y + 12.5 * w / 39.0; r = 11.5 * w / 39.0
        e = v.get('parameter_exponent', 1.0)
        nrm = max(0.0, min(1.0, (v['parameter_initial'][0] - v['parameter_mmin']) / (v['parameter_mmax'] - v['parameter_mmin']))) ** (1.0 / e)
        ang = math.radians(-135 + 270 * nrm)
        dr.line([cx, cy, cx + math.sin(ang) * r * 0.85, cy - math.cos(ang) * r * 0.85], fill=col(b['needlecolor']), width=2 * S)
        cy = y + 25.5 * w / 39.0 - r - S if b['activedialcolor'][3] == 0 else cy
        val = v['parameter_initial'][0]; us = v.get('parameter_unitstyle', 1)
        txt = (v['parameter_units'] % val) if us == 9 else {3: ('%.1f kHz' % (val / 1000) if val >= 1000 else '%.0f Hz' % val), 4: ('-inf dB' if val <= -60 else '%.1f dB' % val), 7: '%+d st' % val}.get(us, '%g' % val)
        if b['varname'] == 'Osc Phase': txt = '%d deg' % (val - 0.5) if val >= 0.5 else 'FREE'
        ptext(txt, x - 12 * S, cy + r + S, w + 24 * S, 7, (30, 30, 30))
    elif mc == 'live.numbox':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']), outline=(30, 30, 30), width=S)
        ptext((v['parameter_units'] % v['parameter_initial'][0]) if v.get('parameter_unitstyle') == 9 else ('%g' if v.get('parameter_unitstyle') == 0 else '%g %%') % v['parameter_initial'][0], x, y + S, w, 8, col(b['textcolor']))
    elif mc in ('umenu', 'textedit'):
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']), outline=(30, 30, 30), width=S)
        t = b.get('text', '') if mc == 'textedit' else (' '.join(b['items'][:(b['items'] + [',']).index(',')]) if b.get('items') else '01 Init')
        ptext(t, x + 3 * S, y + 2 * S, w, 8.5, col(b['textcolor']), 0)
        if mc == 'umenu': dr.polygon([x + w - 9 * S, y + 6 * S, x + w - 3 * S, y + 6 * S, x + w - 6 * S, y + 10 * S], fill=(30, 30, 30))
    elif mc == 'function':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']))
        for i in range(1, 16): dr.line([x + w * i / 16, y, x + w * i / 16, y + h], fill=col(b['gridcolor']), width=S if i % 4 == 0 else 1)
        at = lambda p, v_: (x + w * p / 16, y + (3 + (1 - v_) * (h / S - 6)) * S); p = D.S[D.name[b['varname']]]['p']
        for a_, z in zip(p, p[1:]):
            c = z[2]; e = 1 / max(1e-3, 1 - abs(c)) ** 2 if c else 1      # roughly
            f = lambda t: t if not c else t ** e if c > 0 else 1 - (1 - t) ** e
            dr.line([at(a_[0] + (z[0] - a_[0]) * t / 20, a_[1] + (z[1] - a_[1]) * f(t / 20)) for t in range(21)], fill=col(b['linecolor']), width=3)
        for a_ in p: q = at(a_[0], a_[1]); dr.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], fill=col(b['linecolor']))
    elif mc == 'lcd':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']))
    elif mc == 'live.menu':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']), outline=(30, 30, 30), width=S)
        ptext(v['parameter_enum'][int(v['parameter_initial'][0])], x, y + 2 * S, w, 9, (20, 20, 20))
    elif mc == 'live.tab':
        items = v['parameter_enum']; vert = b.get('num_lines_presentation', 1) > 1
        iw = w if vert else w / len(items); ih = h / len(items) if vert else h
        for i, t in enumerate(items):
            on = i == v['parameter_initial'][0]
            bx0, by0 = (x, y + i * ih) if vert else (x + i * iw, y)
            dr.rectangle([bx0, by0, bx0 + iw - (0 if vert else 2 * S), by0 + ih - (2 * S if vert else 0)], fill=col(b['bgoncolor'] if on else b['bgcolor']), outline=(30, 30, 30), width=S)
            ptext(t, bx0, by0 + 2 * S, iw, 8.5, (20, 20, 20) if on else (240, 235, 220))
    elif mc == 'live.text':
        on = b.get('mode') == 1 and v.get('parameter_initial', [0])[0]
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgoncolor'] if on else b['bgcolor']), outline=(30, 30, 30), width=S)
        ptext(b['text'].replace('▶', '>'), x, y + 2 * S, w, 9, col(b['textcolor']) if on else ((20, 20, 20) if b.get('mode') == 0 else col(b.get('textoffcolor', [0.94, 0.92, 0.86]))))
# draw the curves in the lcd boxes by evaluating the same formula the patch uses
lcds = [b for b in bx if b.get('maxclass') == 'lcd']
for b in lcds:
    x, y, w, h = b['presentation_rect']
    # matching numbox sits right under the lcd
    nb = [m for m in nums.values() if abs(m['presentation_rect'][0] - (x - 3)) < 1 and abs(m['presentation_rect'][1] - (y + h + 3)) < 1]
    if not nb: continue
    nb = nb[0]
    c = nb['saved_attribute_attributes']['valueof']['parameter_initial'][0]
    decay = 'Decay' in nb['varname']
    k = c * 0.09 + 0.002 * ((c >= 0) * 2 - 1)
    pts = []
    for i in range(0, 25):
        g = (1 - math.exp(-k * i / 24)) / (1 - math.exp(-k)); yv = 1 - g if decay else g
        pts.append(((x + 3 + i * (w - 6) / 24) * S, (y + 3 + (1 - yv) * (h - 6)) * S))
    dr.line(pts, fill=(22, 22, 22), width=2 * S)
im.save(out)
