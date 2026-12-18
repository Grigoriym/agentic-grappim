#!/usr/bin/env python3
"""Checks the parts about to be printed, the way they'll sit on the bed.

Catches the obvious mistakes that already cost a print:
- a part exported in its assembly position: floating above z = 0, or upside
  down so only a thin strip touches the bed (a cap printed as spaghetti);
- a lot of downward-facing surface printed in the air (overhangs).

Usage: check_print.py FOLDER_OR_STL... [--ok NAME]...
  --ok NAME  a part (file name contains NAME) meant to stand on little contact
             (feet, a ring): its low bed contact is reported, not failed.
Exit status 1 when a part fails. Binary and ASCII STL; other files skipped.
Stdlib only, so every project can call it from its export step.
"""
import os
import re
import struct
import sys

MIN_CONTACT = 0.15    # bed contact / outline (x-y bounding box) area
FLOAT_EPS = 0.05      # mm above z = 0 still counted as on the bed
OVERHANG_COS = 0.71   # facing down steeper than ~45 deg from vertical
MAX_OVERHANG = 0.15   # overhang area in the air / outline area: warn above


def triangles(path):
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else -1
    if len(data) == 84 + 50 * n:
        for i in range(n):
            f = struct.unpack("<12f", data[84 + 50 * i:84 + 50 * i + 48])
            yield f[3:6], f[6:9], f[9:12]
        return
    num = rb"([-+0-9.eE]+)"
    v = re.findall(rb"vertex\s+" + num + rb"\s+" + num + rb"\s+" + num, data)
    v = [tuple(map(float, p)) for p in v]
    for i in range(0, len(v) - 2, 3):
        yield v[i], v[i + 1], v[i + 2]


def check(path, ok):
    tris = list(triangles(path))
    if not tris:
        return "skip", "no triangles"
    xs = [p[0] for t in tris for p in t]
    ys = [p[1] for t in tris for p in t]
    zs = [p[2] for t in tris for p in t]
    z0 = min(zs)
    outline = (max(xs) - min(xs)) * (max(ys) - min(ys))
    contact = overhang = 0.0
    for a, b, c in tris:
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        area2 = (nx * nx + ny * ny + nz * nz) ** 0.5
        if area2 == 0 or nz / area2 > -OVERHANG_COS:
            continue
        if max(a[2], b[2], c[2]) - z0 < FLOAT_EPS:
            contact += -nz / 2        # projected area on the bed
        else:
            overhang += -nz / 2
    size = "%.0f x %.0f x %.0f" % (max(xs) - min(xs), max(ys) - min(ys),
                                   max(zs) - z0)
    ratio = contact / outline if outline else 0
    notes, status = [], "ok"
    if abs(z0) > FLOAT_EPS:
        notes.append("floats at z = %.1f (assembly position?)" % z0)
        status = "warn"
    if ratio < MIN_CONTACT:
        notes.append("only %.0f%% of its outline on the bed: upside down?"
                     % (100 * ratio))
        status = "warn" if ok else "FAIL"
    if outline and overhang / outline > MAX_OVERHANG:
        notes.append("%.0f mm2 facing down in the air: support, or turn it"
                     % overhang)
        if status == "ok":
            status = "warn"
    head = "%s, %.0f%% on the bed" % (size, 100 * ratio)
    return status, "; ".join([head] + notes)


def main(argv):
    ok, paths, i = [], [], 0
    while i < len(argv):
        if argv[i] == "--ok":
            ok.append(argv[i + 1])
            i += 2
            continue
        p = argv[i]
        paths += sorted(os.path.join(p, f) for f in os.listdir(p)) \
            if os.path.isdir(p) else [p]
        i += 1
    failed = False
    for p in paths:
        if not p.lower().endswith(".stl"):
            continue
        name = os.path.basename(p)
        status, text = check(p, any(o in name for o in ok))
        print("%-4s %s: %s" % (status, name, text))
        failed |= status == "FAIL"
    if failed:
        print("A part would print badly as exported: fix its orientation "
              "(or --ok it if it really stands on little contact).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
