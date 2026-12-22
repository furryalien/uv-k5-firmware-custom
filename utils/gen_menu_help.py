#!/usr/bin/env python3
"""Generate ui/menu_help_data.c from ui/menu_help.txt.

    python3 utils/gen_menu_help.py

- wraps each help text to the screen (18 characters by 6 lines) and fails if
  one does not fit, so the firmware only has to print the lines;
- packs the texts with a small dictionary of frequent substrings: a byte
  0x80 + n stands for dictionary entry n, which can itself hold such bytes;
- copies the #if structure of MenuList in ui/menu.c, so that an entry is
  compiled only when its menu item is;
- encodes the manual URL as a QR code (version 3, 29x29, error correction L)
  and, if OpenCV is installed, checks that it decodes back to the URL.

No third-party module is needed to generate; OpenCV is only used to check.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELP_TXT = os.path.join(ROOT, 'ui', 'menu_help.txt')
MENU_C = os.path.join(ROOT, 'ui', 'menu.c')
OUT_C = os.path.join(ROOT, 'ui', 'menu_help_data.c')

MANUAL_URL = 'https://github.com/armel/uv-k5-firmware-custom/wiki'

LINE_CHARS = 18     # 128 px / 7 px per small font character
MAX_LINES = 6       # frame lines 1..6, line 0 holds the menu name
DICT_MAX = 127


def die(msg):
    sys.exit('gen_menu_help: ' + msg)


# --------------------------------------------------------------- help text

def read_help():
    texts = {}
    with open(HELP_TXT, encoding='ascii') as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            m = re.match(r'(MENU_\w+)\s*:\s*(.+)$', line)
            if not m:
                die(f'{HELP_TXT}:{n}: expected "MENU_ID: text"')
            if m.group(1) in texts:
                die(f'{HELP_TXT}:{n}: {m.group(1)} given twice')
            texts[m.group(1)] = m.group(2)
    return texts


def wrap(menu_id, text):
    lines, cur = [], ''
    for word in text.split():
        if len(word) > LINE_CHARS:
            die(f'{menu_id}: "{word}" is longer than a line')
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= LINE_CHARS:
            cur += ' ' + word
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if len(lines) > MAX_LINES:
        die(f'{menu_id}: needs {len(lines)} lines, the screen has {MAX_LINES}:\n  '
            + '\n  '.join(lines))
    return '\n'.join(lines)


def menu_list():
    """MenuList lines: ('#', directive) or ('id', MENU_ID), in order."""
    src = open(MENU_C, encoding='utf-8').read()
    m = re.search(r'const t_menu_item MenuList\[\]\s*=\s*\{(.*?)\n\};', src, re.S)
    if not m:
        die('MenuList not found in ui/menu.c')
    out = []
    for line in m.group(1).splitlines():
        s = line.strip()
        if s.startswith('#'):
            out.append(('#', s))
            continue
        item = re.match(r'\{\s*"[^"]*"\s*,\s*(MENU_\w+)', s)
        if item:
            out.append(('id', item.group(1)))
    return out


# --------------------------------------------------------------- packing

def build_dict(strings):
    """Greedy dictionary of substrings, replaced by private use characters.
    An entry can contain earlier entries' characters (nested)."""
    work = list(strings)
    entries = []
    while len(entries) < DICT_MAX:
        best, best_gain = None, 0
        counts = {}
        for s in work:
            for i in range(len(s)):
                for length in range(2, 25):
                    sub = s[i:i + length]
                    if len(sub) < length:
                        break
                    counts[sub] = counts.get(sub, 0) + 1
        for sub, count in counts.items():
            if count < 2:
                continue
            n = sum(s.count(sub) for s in work)   # non-overlapping occurrences
            gain = n * (len(sub) - 1) - (len(sub) + 1)
            if gain > best_gain:
                best, best_gain = sub, gain
        if best is None:
            break
        token = chr(0xE000 + len(entries))
        entries.append(best)
        work = [s.replace(best, token) for s in work]
    return entries, work


def pack(menu_texts):
    ids = list(menu_texts)
    entries, packed = build_dict([menu_texts[i] for i in ids])
    blob = bytearray([0])               # offset 0 = no help
    offsets = {}
    for menu_id, s in zip(ids, packed):
        offsets[menu_id] = len(blob)
        blob += to_bytes(s) + b'\0'
    return [to_bytes(e) for e in entries], blob, offsets


def to_bytes(s):
    out = bytearray()
    for c in s:
        o = ord(c)
        if 0x80 <= o < 0xE000:
            die('non-ASCII text')
        out.append(0x80 + (o - 0xE000) if o >= 0xE000 else o)
    return bytes(out)


def unpack(entries, data):
    out = ''
    for b in data:
        if b == 0:
            break
        out += unpack(entries, entries[b - 0x80]) if b & 0x80 else chr(b)
    return out


# --------------------------------------------------------------- QR code

GF_EXP = [0] * 512
GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    GF_EXP[_i] = _x
    GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    GF_EXP[_i] = GF_EXP[_i - 255]


def gf_mul(a, b):
    return 0 if a == 0 or b == 0 else GF_EXP[GF_LOG[a] + GF_LOG[b]]


def rs_ecc(data, n):
    gen = [1]
    for i in range(n):
        nxt = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= gf_mul(g, GF_EXP[i])
        gen = nxt
    rem = list(data) + [0] * n
    for i in range(len(data)):
        coef = rem[i]
        if coef:
            for j in range(1, len(gen)):
                rem[i + j] ^= gf_mul(gen[j], coef)
    return rem[len(data):]


def qr_v3_l(text):
    """QR code version 3, error correction L, byte mode: list of rows of 0/1."""
    VERSION, SIZE, DATA_CW, ECC_CW = 3, 29, 55, 15
    data = text.encode('ascii')
    if len(data) > 53:
        die('manual URL too long for a version 3 QR code')

    bits = '0100' + format(len(data), '08b') + ''.join(format(b, '08b') for b in data)
    bits += '0' * min(4, DATA_CW * 8 - len(bits))
    bits += '0' * (-len(bits) % 8)
    cw = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    while len(cw) < DATA_CW:
        cw.append(pad[(len(cw) - len(bits) // 8) % 2])
    cw += rs_ecc(cw, ECC_CW)
    stream = ''.join(format(b, '08b') for b in cw)

    grid = [[None] * SIZE for _ in range(SIZE)]

    def put(r, c, v):
        if 0 <= r < SIZE and 0 <= c < SIZE:
            grid[r][c] = v

    for r0, c0 in ((0, 0), (0, SIZE - 7), (SIZE - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                inside = 0 <= r < 7 and 0 <= c < 7
                dark = inside and (r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4))
                put(r0 + r, c0 + c, 1 if dark else 0)
    for i in range(8, SIZE - 8):
        grid[6][i] = grid[i][6] = 1 if i % 2 == 0 else 0
    for r in range(-2, 3):                       # alignment pattern at (22, 22)
        for c in range(-2, 3):
            grid[22 + r][22 + c] = 1 if max(abs(r), abs(c)) != 1 else 0
    grid[4 * VERSION + 9][8] = 1                 # dark module
    reserved = [(8, i) for i in range(9)] + [(i, 8) for i in range(9)] + \
               [(8, SIZE - 1 - i) for i in range(8)] + [(SIZE - 1 - i, 8) for i in range(7)]
    for r, c in reserved:
        if grid[r][c] is None:
            grid[r][c] = 0
    function = [[v is not None for v in row] for row in grid]

    i = 0
    c = SIZE - 1
    upward = True
    while c > 0:
        if c == 6:
            c -= 1
        rows = range(SIZE - 1, -1, -1) if upward else range(SIZE)
        for r in rows:
            for cc in (c, c - 1):
                if not function[r][cc]:
                    grid[r][cc] = int(stream[i]) if i < len(stream) else 0
                    i += 1
        upward = not upward
        c -= 2

    masks = [
        lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0,
        lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
        lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
        lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
        lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
    ]

    def format_bits(mask):
        v = (0b01 << 3) | mask                   # EC level L = 01
        rem = v << 10
        for b in range(14, 9, -1):
            if rem & (1 << b):
                rem ^= 0x537 << (b - 10)
        return ((v << 10) | rem) ^ 0x5412

    def with_mask(mask):
        g = [row[:] for row in grid]
        for r in range(SIZE):
            for cc in range(SIZE):
                if not function[r][cc] and masks[mask](r, cc):
                    g[r][cc] ^= 1
        f = format_bits(mask)
        fb = [(f >> (14 - k)) & 1 for k in range(15)]
        pos1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
                (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
        pos2 = [(SIZE - 1 - k, 8) for k in range(7)] + [(8, SIZE - 8 + k) for k in range(8)]
        for k in range(15):
            g[pos1[k][0]][pos1[k][1]] = fb[k]
            g[pos2[k][0]][pos2[k][1]] = fb[k]
        return g

    def penalty(g):
        p = 0
        for lines in (g, [list(col) for col in zip(*g)]):
            for row in lines:
                run = 1
                for k in range(1, SIZE + 1):
                    if k < SIZE and row[k] == row[k - 1]:
                        run += 1
                    else:
                        if run >= 5:
                            p += run - 2
                        run = 1
                s = ''.join(map(str, row))
                p += 40 * (s.count('10111010000') + s.count('00001011101'))
        for r in range(SIZE - 1):
            for cc in range(SIZE - 1):
                if g[r][cc] == g[r][cc + 1] == g[r + 1][cc] == g[r + 1][cc + 1]:
                    p += 3
        dark = sum(map(sum, g)) * 100 // (SIZE * SIZE)
        p += abs(dark - 50) // 5 * 10
        return p

    return min((with_mask(m) for m in range(8)), key=penalty)


def check_qr(qr, quiet):
    """Decode with OpenCV, if installed. Returns the text, or None if no OpenCV."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    n = len(qr) + 2 * quiet
    img = np.full((n, n), 255, np.uint8)
    for r, row in enumerate(qr):
        for c, v in enumerate(row):
            if v:
                img[quiet + r, quiet + c] = 0
    img = cv2.resize(img, (n * 10, n * 10), interpolation=cv2.INTER_NEAREST)
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    return text


# --------------------------------------------------------------- output

def c_bytes(data, indent='    ', per_line=16):
    return '\n'.join(indent + ', '.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ','
                     for i in range(0, len(data), per_line))


def main():
    help_texts = read_help()
    items = menu_list()
    menu_ids = [v for k, v in items if k == 'id']
    for menu_id in help_texts:
        if menu_id not in menu_ids:
            die(f'{menu_id} is not in MenuList')

    wrapped = {k: wrap(k, v) for k, v in help_texts.items()}
    entries, blob, offsets = pack(wrapped)
    for k, v in wrapped.items():
        assert unpack(entries, blob[offsets[k]:]) == v, k
    dict_blob = b''.join(e + b'\0' for e in entries)

    qr = qr_v3_l(MANUAL_URL)
    for quiet in (4, 1):
        text = check_qr(qr, quiet)
        if text is not None and text != MANUAL_URL:
            die(f'the QR code does not decode (quiet zone {quiet}): {text!r}')
    checked = check_qr(qr, 4) is not None
    qr_rows = []
    for row in qr:
        v = 0
        for c, bit in enumerate(row):
            v |= bit << c
        qr_rows += [(v >> (8 * k)) & 0xFF for k in range(4)]

    out = []
    out.append('// Generated by utils/gen_menu_help.py from ui/menu_help.txt: do not edit.\n')
    out.append('#include "ui/menu.h"\n#include "ui/menu_help.h"\n')
    out.append('#ifdef ENABLE_MENU_HELP\n')
    out.append(f'// {sum(len(v) for v in wrapped.values())} characters of help packed into '
               f'{len(blob)} + {len(dict_blob)} bytes (texts + dictionary)')
    out.append('const uint8_t gMenuHelpText[] = {\n' + c_bytes(blob) + '\n};\n')
    out.append('const uint8_t gMenuHelpDict[] = {\n' + c_bytes(dict_blob) + '\n};\n')
    out.append('// offset of each menu item\'s text in gMenuHelpText, 0 = no help')
    out.append('const uint16_t gMenuHelpOffset[] = {')
    for kind, v in items:
        if kind == '#':
            out.append(v)
        elif v in offsets:
            out.append(f'    [{v}] = {offsets[v]},')
    out.append('};')
    out.append('const uint8_t gMenuHelpOffsetCount = sizeof(gMenuHelpOffset) / sizeof(gMenuHelpOffset[0]);')
    out.append('#endif\n')
    out.append('#ifdef ENABLE_MANUAL_QR')
    out.append(f'// {MANUAL_URL}')
    out.append(f'// QR code version 3-L, 29 rows of 29 modules, bit c of row r = module (r, c)'
               + ('' if checked else ' (not checked: OpenCV missing)'))
    out.append('const uint8_t gManualQr[29 * 4] = {\n' + c_bytes(qr_rows, per_line=4) + '\n};')
    out.append('#endif')
    with open(OUT_C, 'w', encoding='ascii') as f:
        f.write('\n'.join(out) + '\n')

    missing = [i for i in menu_ids if i not in help_texts]
    print(f'{len(wrapped)} help texts, {len(blob)} + {len(dict_blob)} bytes, '
          f'{len(entries)} dictionary entries')
    print('QR code ' + ('decodes to the URL' if checked else 'NOT checked (no OpenCV)'))
    if missing:
        print('menu items without help: ' + ', '.join(missing))


if __name__ == '__main__':
    main()
