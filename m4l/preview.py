#!/usr/bin/env python3
"""Approximate PNG preview of the device's presentation view (for checking layout without Max).
Usage: preview.py MONO.amxd out.png [all] [shapes] [plaits] [tab2|tab3|tab4] [steps32]   (all = with the ENV / MOD / SEQ panels open;
shapes = example shapes in the lanes; plaits = the OSC module with a Plaits wave)"""
import json, struct, sys, math, re
from PIL import Image, ImageDraw, ImageFont
src, out = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read(); n = struct.unpack('<I', d[28:32])[0]
P = json.loads(d[32:32 + n].rstrip(b'\x00'))['patcher']
bx = [b['box'] for b in reversed(P['boxes'])]  # first listed = drawn on top
W, H, S = int(P['devicewidth']), 169, 2
if 'all' in sys.argv[3:]: W = int(max(sum(b['presentation_rect'][::2]) for b in bx if b.get('presentation') and b['presentation_rect'][0] < 5000))
for k in (2, 3, 4):                             # tab2 .. tab4: another tab of ENVELOPES
    if 'tab%d' % k in sys.argv[3:]:
        name = {b['varname']: b for b in bx if b.get('varname')}
        for q in [b['text'] for b in bx if b.get('text', '').startswith('script sendbox') and re.search(r'"%s Attack" presentation_rect \d{3} ' % ('Filter', 'Pitch', 'Mod')[k - 2], b['text'])]:
            for n_, r4 in re.findall(r'sendbox "([^"]+)" presentation_rect ([^,]+)', q): name[n_]['presentation_rect'] = [float(v) for v in r4.split()]
        name['Envelope Tab']['saved_attribute_attributes']['valueof']['parameter_initial'] = [k - 1]
if 'plaits' in sys.argv[3:]:                   # what the device does when a Plaits wave is chosen
    name = {b['varname']: b for b in bx if b.get('varname')}
    name['Wave']['saved_attribute_attributes']['valueof']['parameter_initial'] = [22]
    name['Osc 2 Wave']['saved_attribute_attributes']['valueof']['parameter_initial'] = [26]
    for q in [b['text'] for b in bx if b.get('text', '').startswith('script sendbox "swap_') or re.search(r'sendbox "O[12] Harmonics"', b.get('text', ''))]:
        if re.search(r'"O[12] Harmonics" presentation_rect 1\d{4}', q): continue
        for n, r4 in re.findall(r'sendbox "([^"]+)" presentation_rect ([^,]+)', q): name[n]['presentation_rect'] = [float(v) for v in r4.split()]
im = Image.new('RGB', (W * S, H * S), 'white'); dr = ImageDraw.Draw(im)
col = lambda c: tuple(int(v * 255) for v in c[:3])
F = lambda sz: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', int(sz * S))
def ptext(t, x, y, w, size, color, just=1):
    f = F(size); tw = dr.textlength(t, font=f)
    dr.text((x + (w - tw) / 2 if just == 1 else x, y), t, fill=color, font=f)
SHAPES = []
if 'shapes' in sys.argv[3:]:                   # example shapes in the lanes: hits, a pump, a gate
    hit = lambda ts: [max([0] + [math.exp(-1.6 * (i * .08 - t)) for t in [max([q for q in ts if q <= i * .08] or [-99])]]) for i in range(201)]
    SHAPES = [[((i * .08) % 4 / 4) ** .6 for i in range(201)], hit([0, 3, 6, 10, 12]), [float((i * .08) % 4 < 2) for i in range(201)]][::-1]
    SHAPES = SHAPES[::-1]
STEPS = 16
if 'steps32' in sys.argv[3:]:                  # as with STEPS at 32: twice the example shapes
    STEPS = 32; SHAPES = [[s_[min(2 * i, 2 * i % 201 if i < 101 else (2 * i - 200))] for i in range(201)] for s_ in SHAPES]
    for b in bx:
        if b.get('varname') == 'Seq Steps': b['saved_attribute_attributes']['valueof']['parameter_initial'] = [32]
        if b['maxclass'] == 'multislider': b['size'] = 32
nums = {b['varname']: b for b in bx if b.get('maxclass') == 'live.numbox' and b.get('presentation')}
for b in bx:
    if not b.get('presentation') or b.get('hidden'): continue
    x, y, w, h = [v * S for v in b['presentation_rect']]; mc = b['maxclass']
    v = b.get('saved_attribute_attributes', {}).get('valueof', {})
    if mc == 'panel':
        dr.rounded_rectangle([x, y, x + w, y + h], radius=b.get('rounded', 0) * S, fill=col(b['bgcolor']),
                             outline=col(b['bordercolor']) if b.get('border') else None, width=b.get('border', 0) * S)
    elif mc == 'live.comment':
        j = b.get('textjustification', 1)
        tw = dr.textlength(b['text'], font=F(b['fontsize'] * 0.92))
        ptext(b['text'], x + (w - tw if j == 2 else 0), y + 2 * S, w, b['fontsize'] * 0.92, col(b['textcolor']), min(j, 1) if j != 2 else 0)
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
        ptext(txt, x - 12 * S, cy + r + S, w + 24 * S, 7, (30, 30, 30))
    elif mc == 'live.numbox':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']), outline=(30, 30, 30), width=S)
        ptext((v['parameter_units'] % v['parameter_initial'][0]) if v.get('parameter_unitstyle') == 9 else ('%g' if v.get('parameter_unitstyle') == 0 else '%g %%') % v['parameter_initial'][0], x, y + S, w, 8, col(b['textcolor']))
    elif mc in ('umenu', 'textedit'):
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']), outline=(30, 30, 30), width=S)
        t = b.get('text', '') if mc == 'textedit' else (' '.join(b['items'][:(b['items'] + [',']).index(',')]) if b.get('items') else '01 Init')
        ptext(t, x + 3 * S, y + 2 * S, w, 8.5, col(b['textcolor']), 0)
        if mc == 'umenu': dr.polygon([x + w - 9 * S, y + 6 * S, x + w - 3 * S, y + 6 * S, x + w - 6 * S, y + 10 * S], fill=(30, 30, 30))
    elif mc == 'multislider':
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']))
        bw = w / b['size']
        for i in range(b['size']):            # every value is at its default (0): mark the slots
            dr.rectangle([x + i * bw, y + h - 2 * S, x + (i + 1) * bw - S, y + h], fill=col(b['candicane2'] if i % b.get('candycane', 1) else b['slidercolor']))
    elif mc == 'function':                     # empty in the file: the device draws the points on load. Here: the default shape
        dr.rectangle([x, y, x + w, y + h], fill=col(b['bgcolor']))
        for i in range(1, STEPS): dr.line([x + w * i / STEPS, y, x + w * i / STEPS, y + h], fill=col(b['gridcolor']), width=S if i % 4 == 0 else 1)
        shape = SHAPES.pop(0) if SHAPES else [1 - i / 200 for i in range(201)]
        dr.line([(x + w * i / 200, y + (3 + (1 - v_) * (h / S - 6)) * S) for i, v_ in enumerate(shape)], fill=col(b['linecolor']), width=3)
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
    nb = [m for m in nums.values() if abs(m['presentation_rect'][0] - (x - 3)) < 1 and abs(m['presentation_rect'][1] - (y + h + 3)) < 1][0]
    c = nb['saved_attribute_attributes']['valueof']['parameter_initial'][0]
    decay = 'Decay' in nb['varname']
    k = c * 0.09 + 0.002 * ((c >= 0) * 2 - 1)
    pts = []
    for i in range(0, 25):
        g = (1 - math.exp(-k * i / 24)) / (1 - math.exp(-k)); yv = 1 - g if decay else g
        pts.append(((x + 3 + i * (w - 6) / 24) * S, (y + 3 + (1 - yv) * (h - 6)) * S))
    dr.line(pts, fill=(22, 22, 22), width=2 * S)
im.save(out)
