#!/usr/bin/env python3
"""Write ONE image to /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png).

The penguin on the night shift at the tiny lighthouse: the keeper is
nearly as tall as his lighthouse. In a droopy nightcap and scarf, heavy
eyelids sinking, he turns the lamp crank with one flipper and nurses a
mug of cocoa with the other, so the warm beam stays lit over two small
boats asleep on the night sea. Pure standard library, deterministic,
1024x1024 PNG, drawn supersampled x2 for clean storybook edges.
"""
import math
import os
import struct
import sys
import zlib

SS = 2
W = H = 1024
SW, SH = W * SS, H * SS
px = bytearray(SW * SH * 3)


def _set(x, y, c):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        px[i:i + 3] = bytes(c)


def _blend(x, y, c, a):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        px[i] = px[i] + (c[0] - px[i]) * a // 255
        px[i + 1] = px[i + 1] + (c[1] - px[i + 1]) * a // 255
        px[i + 2] = px[i + 2] + (c[2] - px[i + 2]) * a // 255


def rect(x0, y0, x1, y1, c):
    x0, y0, x1, y1 = x0 * SS, y0 * SS, x1 * SS, y1 * SS
    row = bytes(c) * max(0, x1 - x0)
    for y in range(max(0, y0), min(SH, y1)):
        i = (y * SW + max(0, x0)) * 3
        px[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, c, a=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for y in range(cy - ry, cy + ry + 1):
        if not 0 <= y < SH:
            continue
        t = (y - cy) / ry
        dx = int(rx * math.sqrt(max(0.0, 1 - t * t)))
        if a == 255:
            row = bytes(c) * (2 * dx + 1)
            i = (y * SW + cx - dx) * 3
            px[i:i + len(row)] = row
        else:
            for x in range(cx - dx, cx + dx + 1):
                _blend(x, y, c, a)


def circle(cx, cy, r, c, a=255):
    ellipse(cx, cy, r, r, c, a)


def poly(points, c, a=255):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(max(0, min(ys)), min(SH, max(ys) + 1)):
        xs = []
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            xa, xb = int(xs[i]), int(xs[i + 1])
            if a == 255:
                row = bytes(c) * max(0, xb - xa + 1)
                j = (y * SW + xa) * 3
                px[j:j + len(row)] = row
            else:
                for x in range(xa, xb + 1):
                    _blend(x, y, c, a)


def line(x0, y0, x1, y1, c, w=6, a=255):
    steps = max(abs(x1 - x0), abs(y1 - y0), 1) * SS
    r = max(1, w * SS // 2)
    for s in range(steps + 1):
        cx = (x0 * SS) + (x1 - x0) * SS * s // steps
        cy = (y0 * SS) + (y1 - y0) * SS * s // steps
        for y in range(cy - r, cy + r + 1):
            dx = int(math.sqrt(max(0, r * r - (y - cy) ** 2)))
            for x in range(cx - dx, cx + dx + 1):
                if a == 255:
                    _set(x, y, c)
                else:
                    _blend(x, y, c, a)


def arc(cx, cy, rx, ry, a0, a1, c, w=6, a=255):
    steps = max(16, int(abs(a1 - a0) * 1.5))
    prev = None
    for s in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * s / steps)
        p = (int(cx + rx * math.cos(t)), int(cy + ry * math.sin(t)))
        if prev:
            line(prev[0], prev[1], p[0], p[1], c, w, a)
        prev = p


def rrect(x0, y0, x1, y1, r, c):
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    for cx, cy in [(x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)]:
        circle(cx, cy, r, c)


def outline_rrect(x0, y0, x1, y1, r, c, w=5):
    line(x0 + r, y0, x1 - r, y0, c, w)
    line(x0 + r, y1, x1 - r, y1, c, w)
    line(x0, y0 + r, x0, y1 - r, c, w)
    line(x1, y0 + r, x1, y1 - r, c, w)
    arc(x0 + r, y0 + r, r, r, 180, 270, c, w)
    arc(x1 - r, y0 + r, r, r, 270, 360, c, w)
    arc(x1 - r, y1 - r, r, r, 0, 90, c, w)
    arc(x0 + r, y1 - r, r, r, 90, 180, c, w)


FONT = {
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    " ": ["00000"] * 7,
}


def text(x, y, s, c, scale=3):
    for ch in s:
        glyph = FONT[ch]
        for gy, rowbits in enumerate(glyph):
            for gx, bit in enumerate(rowbits):
                if bit == "1":
                    rect(x + gx * scale, y + gy * scale,
                         x + (gx + 1) * scale, y + (gy + 1) * scale, c)
        x += 6 * scale


# palette
INK = (18, 28, 48)
NAVY = (31, 47, 76)
CREAM = (252, 244, 222)
RED = (208, 64, 58)
DARKRED = (158, 42, 42)
ORANGE = (244, 145, 44)
WARM = (255, 205, 92)
PALE = (255, 238, 178)


def sky_color(y):
    t = y / 700.0
    return (int(9 + 30 * t), int(22 + 52 * t), int(52 + 62 * t))


def draw():
    # night sky gradient
    for y in range(0, 700):
        rect(0, y, W, y + 1, sky_color(y))
    # stars, deterministic scatter
    seed = 1234567
    for _ in range(190):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 620
        r = 2 if seed % 5 else 3
        circle(x, y, r, (255, 246, 205), a=200)
    # crescent moon, top right
    circle(888, 128, 54, PALE)
    circle(916, 112, 48, sky_color(112))
    circle(862, 102, 5, (238, 220, 160))
    # distant headland
    poly([(0, 700), (0, 648), (150, 622), (330, 652), (470, 700)], (22, 44, 72))
    # sea
    for y in range(690, H):
        t = (y - 690) / 334.0
        rect(0, y, W, y + 1,
             (int(18 + 8 * t), int(62 + 20 * t), int(92 + 18 * t)))
    # lamp beam over the water, toward the boats
    poly([(612, 262), (1024, 400), (1024, 800), (612, 292)], WARM, a=58)
    poly([(612, 268), (1024, 500), (1024, 730), (612, 288)], WARM, a=52)
    ellipse(830, 800, 210, 34, WARM, a=42)
    # wave arcs
    for (x, y, r) in [(90, 760, 34), (700, 900, 44), (880, 950, 52),
                      (640, 790, 30), (960, 850, 36), (120, 950, 48),
                      (760, 720, 26), (420, 960, 40)]:
        arc(x, y, r, r // 3, 15, 165, (120, 190, 205), w=5, a=170)

    # rocky island
    poly([(52, 940), (110, 838), (250, 800), (470, 792), (640, 824),
          (700, 900), (660, 958), (120, 962)], (74, 88, 108))
    poly([(110, 838), (250, 800), (470, 792), (560, 806), (430, 838),
          (220, 844), (140, 872)], (104, 122, 142))
    ellipse(228, 852, 92, 17, (238, 244, 248))           # snow patches
    ellipse(372, 852, 92, 17, (238, 244, 248))
    ellipse(572, 812, 72, 14, (238, 244, 248))
    for (x, y) in [(150, 910), (620, 905), (430, 925)]:
        ellipse(x, y, 42, 14, (58, 72, 92))

    # ---- tiny lighthouse (only a little taller than its keeper) ----
    # tower, tapered, red and white bands
    def tower_x(y):
        t = (y - 330) / 460.0
        return 532 - 22 * t, 608 + 22 * t
    poly([(532, 330), (608, 330), (630, 790), (510, 790)], CREAM)
    for y0, y1 in [(392, 452), (512, 574), (636, 700)]:
        xa, xb = tower_x(y0)
        xc, xd = tower_x(y1)
        poly([(xa, y0), (xb, y0), (xd, y1), (xc, y1)], RED)
    line(532, 330, 510, 790, INK, w=7)
    line(608, 330, 630, 790, INK, w=7)
    line(510, 790, 630, 790, INK, w=7)
    # round warm window and arched door
    circle(570, 610, 21, INK)
    circle(570, 610, 15, WARM)
    line(570, 595, 570, 625, INK, w=4)
    rrect(540, 700, 600, 790, 26, (96, 58, 40))
    outline_rrect(540, 700, 600, 790, 26, INK, w=5)
    circle(588, 748, 5, WARM)
    # NIGHT SHIFT sign
    rrect(508, 452, 632, 512, 8, CREAM)
    outline_rrect(508, 452, 632, 512, 8, INK, w=5)
    text(537, 459, "NIGHT", INK, scale=3)
    text(537, 484, "SHIFT", INK, scale=3)
    # gallery, lamp room, roof
    rect(502, 316, 638, 338, INK)
    for x in range(510, 634, 18):
        line(x, 316, x, 292, INK, w=4)
    line(504, 292, 636, 292, INK, w=5)
    for r, a in [(104, 26), (78, 40), (56, 64)]:
        circle(570, 262, r, WARM, a=a)
    rect(528, 226, 612, 316, WARM)
    rect(540, 238, 600, 304, PALE)
    circle(570, 271, 24, (255, 252, 230))
    for x in (528, 556, 584, 612):
        line(x, 226, x, 316, INK, w=6)
    line(528, 226, 612, 226, INK, w=6)
    poly([(512, 228), (628, 228), (570, 158)], DARKRED)
    line(512, 228, 570, 158, INK, w=6)
    line(628, 228, 570, 158, INK, w=6)
    circle(570, 152, 11, ORANGE)
    # crank wheel on the tower's left side, keeper's job
    circle(508, 612, 42, INK)
    circle(508, 612, 33, (96, 116, 140))
    for ang in (20, 110, 200, 290):
        t = math.radians(ang)
        line(508, 612, int(508 + 33 * math.cos(t)),
             int(612 + 33 * math.sin(t)), INK, w=7)
    circle(508, 612, 9, ORANGE)
    circle(478, 584, 12, RED)                            # crank knob

    # ---- the penguin keeper ----
    # feet
    ellipse(228, 852, 52, 18, ORANGE)
    ellipse(368, 852, 52, 18, ORANGE)
    # right flipper reaching to the crank (behind body edge)
    line(400, 648, 480, 590, INK, w=60)
    line(400, 648, 480, 590, NAVY, w=46)
    ellipse(480, 588, 28, 19, NAVY)
    # body
    ellipse(298, 632, 156, 222, INK)
    ellipse(298, 632, 146, 212, NAVY)
    ellipse(298, 676, 104, 164, CREAM)                   # belly
    ellipse(298, 486, 96, 86, CREAM)                     # face
    ellipse(298, 428, 104, 52, NAVY)                     # cap of feathers
    # left flipper down, holding the cocoa mug
    line(176, 620, 138, 716, NAVY, w=46)
    ellipse(140, 722, 25, 34, NAVY)
    # scarf, low enough to leave the beak clear
    ellipse(298, 594, 102, 24, RED)
    ellipse(298, 588, 102, 20, (224, 84, 72))
    arc(298, 592, 96, 20, 20, 160, DARKRED, w=6)
    poly([(348, 600), (398, 600), (390, 706), (344, 698)], RED)
    for y in (632, 658, 682):
        line(348, y, 394, y - 4, CREAM, w=7)
    for x in range(350, 392, 11):
        line(x, 702, x, 722, RED, w=5)
    # sleepy eyes: heavy lids half down, tiny shine
    for cx in (258, 338):
        ellipse(cx, 492, 17, 20, INK)
        circle(cx + 5, 496, 5, (255, 255, 255))
        ellipse(cx, 474, 21, 14, CREAM)                  # lid coming down
        arc(cx, 484, 20, 10, 15, 165, INK, w=7)          # lid edge
        arc(cx, 460, 26, 14, 200, 330, INK, w=6)         # tired brow
    # beak, slightly open yawn
    poly([(264, 518), (332, 518), (298, 554)], ORANGE)
    poly([(282, 536), (314, 536), (298, 558)], (196, 96, 34))
    ellipse(298, 545, 10, 7, (120, 52, 44))
    # blush
    ellipse(222, 528, 22, 12, (246, 160, 150), a=150)
    ellipse(374, 528, 22, 12, (246, 160, 150), a=150)
    # droopy nightcap with pom-pom
    poly([(214, 430), (250, 348), (340, 322), (392, 386), (382, 438),
          (300, 412), (226, 446)], (58, 96, 160))
    poly([(250, 348), (196, 386), (168, 452), (214, 470), (238, 410)],
         (58, 96, 160))
    for (x0, y0, x1, y1) in [(262, 356, 240, 424), (312, 336, 300, 414),
                              (356, 356, 352, 424)]:
        line(x0, y0, x1, y1, (140, 180, 226), w=10)
    rrect(206, 420, 392, 456, 17, CREAM)
    outline_rrect(206, 420, 392, 456, 17, INK, w=5)
    circle(176, 466, 27, CREAM)
    circle(176, 466, 27, INK, a=0)
    arc(176, 466, 27, 27, 0, 360, INK, w=5)
    # mug of cocoa with steam, flipper curled over its far edge
    rrect(104, 700, 188, 776, 12, RED)
    outline_rrect(104, 700, 188, 776, 12, INK, w=5)
    ellipse(146, 706, 40, 11, (110, 66, 38))
    ellipse(136, 703, 13, 5, CREAM)
    arc(190, 738, 24, 26, -80, 80, INK, w=8)
    circle(146, 742, 15, CREAM)
    text(139, 731, "Z", RED, scale=3)
    ellipse(186, 724, 17, 30, NAVY)
    for x in (124, 148, 168):
        arc(x, 664, 10, 22, 90, 270, (235, 242, 248), w=6, a=190)
    # alarm clock at his feet: 3 a.m. and counting
    line(452, 872, 440, 896, INK, w=7)
    line(492, 872, 504, 896, INK, w=7)
    circle(438, 812, 15, ORANGE)
    circle(506, 812, 15, ORANGE)
    circle(472, 846, 42, INK)
    circle(472, 846, 35, CREAM)
    line(472, 846, 472, 822, INK, w=6)
    line(472, 846, 492, 846, INK, w=6)
    circle(472, 846, 5, RED)
    circle(478, 584, 11, RED)                            # knob in flipper
    arc(478, 584, 11, 11, 0, 360, INK, w=4)

    # ---- sleepy boats in the beam ----
    def boat(cx, cy, s, hull, sail):
        line(cx, cy - int(118 * s), cx, cy + int(6 * s), (96, 64, 42),
             w=max(4, int(8 * s)))
        poly([(cx + 6, cy - int(112 * s)), (cx + int(74 * s), cy - int(8 * s)),
              (cx + 6, cy - int(8 * s))], sail)
        poly([(cx - 6, cy - int(96 * s)), (cx - int(56 * s), cy - int(8 * s)),
              (cx - 6, cy - int(8 * s))], (240, 226, 196))
        # closed sleepy eye on the sail
        arc(cx + int(34 * s), cy - int(52 * s), int(15 * s), int(9 * s),
            15, 165, INK, w=max(3, int(5 * s)))
        poly([(cx - int(84 * s), cy), (cx + int(88 * s), cy),
              (cx + int(58 * s), cy + int(40 * s)),
              (cx - int(54 * s), cy + int(40 * s))], hull)
        line(cx - int(84 * s), cy, cx + int(88 * s), cy, INK, w=5)
        circle(cx + int(38 * s), cy + int(20 * s), max(4, int(9 * s)), WARM)
        arc(cx, cy + int(52 * s), int(86 * s), int(16 * s), 10, 170,
            (150, 210, 220), w=5, a=180)
        text(cx - int(118 * s), cy - int(138 * s), "Z", PALE,
             scale=max(2, int(4 * s)))
        text(cx - int(88 * s), cy - int(172 * s), "Z", PALE,
             scale=max(2, int(3 * s)))

    boat(812, 806, 1.0, (150, 74, 52), CREAM)
    boat(944, 684, 0.62, (64, 110, 140), (250, 238, 210))
    # foreground sparkle on the water under the lamp
    for (x, y, wdt) in [(700, 880, 60), (800, 920, 84), (920, 890, 56),
                        (640, 940, 70), (860, 968, 90)]:
        line(x - wdt // 2, y, x + wdt // 2, y, WARM, w=5, a=120)


def png_bytes():
    # box-downsample SSxSS to 1024x1024
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            j = (y * W + x) * 3
            n = SS * SS
            out[j], out[j + 1], out[j + 2] = r // n, g // n, b // n
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += out[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw()
    if len(sys.argv) > 1:
        path = sys.argv[1]
    elif os.environ.get("MAKEFUN_OUTPUT_DIR"):
        path = os.path.join(os.environ["MAKEFUN_OUTPUT_DIR"], "entry.png")
    else:
        path = "/output/entry.png"
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png_bytes())


if __name__ == "__main__":
    main()
