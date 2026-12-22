---
name: enclosure-preprint-review
description: Review a 3D-printed enclosure model (OpenSCAD) before it's sent to print,
  item by item, for the small fit problems a clash check can't see — screws measured
  not labelled, pilot size and depth against the screw's reach, plastic between holes
  and edges, gaps between mating parts (with screw-hole play), anything that has to
  flex or hook, guessed dimensions doing real work, openings against the part's real
  functional area, tool access, supports. Use before ordering a print, when the user
  asks "are we ready to print", or after a print came back with fit problems.
disable-model-invocation: true
metadata:
  author: grappim
  keywords:
    - 3d printing
    - enclosure
    - openscad
    - fit
---

# Enclosure pre-print review

**Why this exists.** A clash check only finds overlaps. The first printed case
(esp32-mukklet v1, 2026-10-07) passed it and still came back with: screw holes 0.2 mm
from the plate's edge, self-tappers that snapped in too-tight pilots, a pilot shallower
than the screw's reach, a front plate sitting on the strip below it, a snap hook that
didn't catch a board whose thickness was guessed, and a screen window showing the
glass's black border. Each was findable from the model. This list is how to find them
before paying for a print.

Run it **every time** before a print is ordered, not only the first: every model change
can bring one of these back.

## Step 0. Read the project first

- The project's `enclosure/README.md` (layout, parts, its printed-part checklists) and
  `MEASUREMENTS.md` if it has one. Part facts may live elsewhere (on this machine: the
  Homebox inventory, `parts.py show <part>`).
- The shared lessons: `~/proj/grappim/grappim-watcher/docs/esp32/ENCLOSURE_PLAYBOOK.md`.
- Run the project's export/clash check first. Everything below assumes it passes.

## Step 1. Every fastener, one row each

Make a table: screw (as **measured**: thread diameter and length, not the kit's label),
which parts it joins, clearance hole, pilot diameter, pilot depth, how far the screw
reaches into the pilot, plastic between the hole and the nearest edge.

Check each row:
- **Measured, not labelled.** A kit's "M3" self-tapper measured 3.64.
- **Clearance hole ≥ thread + 0.3–0.4.** FDM holes print 0.2–0.4 undersize.
- **Self-tapping pilot ≈ 0.7–0.8 × thread.** 2.3 into 1.9 (0.83) was too tight and two
  hardened screws snapped at the neck; 2.0 into 1.6 (0.8) worked. Hardened small screws
  break rather than strip: keep them on the loose side.
- **Engagement ~2 × thread is plenty** (4 mm for a 2 mm screw). Longer only adds torque.
- **Pilot depth ≥ reach + 1–2 mm.** A tip that bottoms out in solid plastic spikes the
  torque. Compute the reach: screw length − (head seat to the joint).
- **Plastic from the hole to the part's outline ≥ max(2 mm, 0.6 × the hole's
  diameter)**, measured from the hole as it will be drilled if it may be; **≥ 1.2 mm
  round a counterbore**. In **every** part the screw passes: a plate fitted inside walls
  loses the wall thickness here (v1: a 4 mm hole 0.2 mm from the edge). Where a part is
  too narrow for that, `assert` the plastic left (≥ 0.8, two lines): 0.3 beside a hole in
  a narrow arm was dropped by the slicer and the hole printed open (usage meter, 2026-12-19).
- **What stops the screw?** Follow the clamp from head to thread: every gap on the way
  needs a collar or post. A 1 mm lid screwed over empty space just bent inwards.

## Step 2. Every guessed value

List every dimension that wasn't measured (`grep -n ASSUMED` if the model marks them —
it should). For each, either:
- get it measured (one direct measurement, edge to edge), or
- show the design tolerates it being off by the likely error (say ±1 mm), or
- name it as a risk the print will check, with the fallback.

A "same as the one we measured" about another part is a guess too, even from the user:
compare it with that part's own measured entry before the model relies on it (2026-12-13,
usage meter: "the screens are the same" had the same outline, but glass, holes and header
differed, so the frame no longer fit).

A guess that **positions** something (where a board sits, its thickness under a hook)
is the dangerous kind. A guess that only needs clearance is usually fine.

## Step 3. Every pair of faces that meet or nearly meet

Go through each pair of parts that touch or come within ~1 mm (plate on rails, plate
above a strip, lid on walls, board on rests). For each:
- Is the contact **meant** (it locates the part) or incidental?
- Incidental gap ≥ 0.5–1.0 mm, not 0.2: print tolerance plus **screw-hole play**
  (hole − screw diameter) lets a part shift that much when tightened. A 0.2 gap closed
  and the base wouldn't go in.
- Faces that touch in the model on purpose: say so in a comment, and keep the clash
  check from flagging them with a deliberate 0.01 offset.

**Parts packed into an opening: use each part's whole outline.** A pot is its round can
**plus** the board and pins sticking out of it; counting the cans alone said 10 fit where 8
did (boom box knob plate, 2026-12-04). Measure the full footprint, and its depth: what lies
in front of a floor or wall doesn't need the hole in it.

**What holds each part, in every direction?** For each printed part, name what stops it
moving along x, y and z, both ways, with the wires pushing. "The wall" and "the lid" only
count if the lid is itself fixed to the **outer** part: the usage meter's lid was screwed to
the inside block, nothing to the case, and both slid out together (2026-12-19). Thin lids:
screws near every side, not one diagonal.
A board stopped by slots or rails stops on its **corners**: check its outline there
(chamfers let it slide on) and every part near its edges along the whole slide (LEDs,
a reset button). Its Homebox entry may already say (usage meter, 2026-12-22).

## Step 4. Anything that flexes, snaps or hooks

Hooks, clips, latches, press fits. Prefer the part's own fastening when it has one (an
encoder's threaded collar and nut, a module's mounting holes). If a hook stays:
- the thickness it catches is **measured**, and the barb reaches ≥ 1–1.5 mm under it;
- it can't let the part sit off-centre (the shaft through a hole, a connector to a cutout);
- it survives being opened again.
- it isn't a thin part standing on its own: printed upright, it snaps at the first
  handling. Join it to a neighbouring wall (usage meter: a 1.1 x 4.3 x 11.5 tab, 2026-12-18).

## Step 5. Openings against the real functional area

Screen windows, connector holes, button and knob holes. Size them from the **working**
area, not the module's outline:
- A display's lit area isn't centred under its glass, and its corners may be rounded on
  one side only. Measure it on the real panel with test patterns (frames of colours 2 px
  wide from each edge; quarter circles of known radius in the corners) and set the
  window's edge ~0.2 mm outside the pixels.
- Connector holes: the plug's overmold, not the socket.
- Threaded collars: the hole about the thread + 0.5, and the thread left above the
  nut ≥ 1.5 mm (wall + washer + nut subtracted).

## Step 6. Assembly, replayed

Walk the assembly order step by step against the model:
- Each part can reach its place (tilt-in moves, nothing to pass through).
- **Tool access**: a screwdriver (or wrench) along every screw's axis clears every
  printed part, **the part the hole is in too**: a boss, knuckle or rib built over a
  through-hole closes it from the head's side (a frame's M2 holes under its own pivot
  knuckles, found after printing). The clash check can't see this; draw the tool as a
  cylinder from the head side and intersect it.
- Cables: header + plug length behind each module, with room to route.
- The case can be opened again without breaking anything.

- **Which side goes where**, for a part that isn't symmetric: a one-picture view with its
  marks (holes, tabs) and the matching features of where it goes, and a mark on the part
  itself (an engraved "TOP"). A first "it doesn't fit at all" was the part held turned.

## Step 7. The print itself

- Print orientation of each part; where the slicer **will add support** (overhangs,
  lips), and whether it can be cut out. Tell the user beforehand.
- Run `check_print.py` (next to this file) on the exact files going to the printer.
  It fails a part with little of its outline on the bed (a cap exported in its
  assembly position, face up, printed as spaghetti) and warns about floating parts
  and large overhangs. A part meant to stand on feet: `--ok NAME`.
- No knife edges (a chamfer needs ~1.2 mm straight edge before it), no posts thinner
  than ~5 mm, no eps-thin slabs in cuts.
- No skin under ~0.8 mm (4 layers) where a pocket or relief comes near a face. Cut a
  section there and look (a relief 1.8 deep in a 2.0 flange left 0.2 mm).

- Judge holes and posts from the exported file drawn with `--render`: OpenSCAD's quick
  preview of cuts in an imported mesh showed holes that weren't there.

## Step 8. Make what you can automatic

What can be computed shouldn't depend on a reviewer remembering it. In the model:
- `assert`s for edge distance, pilot depth against reach, minimum gaps, thread above
  the nut, window outside the lit area;
- the export step prints every `ASSUMED` value, so guesses are visible on every run;
- the export step ends with `check_print.py` on the print folder, so an upside-down
  or floating part fails the export instead of the print.
- a clash check fails on any OpenSCAD `ERROR:` before it reads "empty" as a pass: a
  failed `assert` also renders empty. Prove it once by forcing a clash.

## Step 9. Report

One table: item, status (ok / risk / fix), and for each risk what the user checks on
the printed part and the fallback (drill to X, file Y mm off Z). Fixes go into the
model before ordering; risks go into the project's printed-part checklist.

A feature that came out off on the print (a pocket the tab sits at the edge of): **move it**
by the offset seen, don't only enlarge it.

When the user reports a broken or wrong part, say back which part (or ask for a photo)
before touching the model: "the leg on which we insert the esp32" was read as a frame post,
and the wrong part was redesigned and declared to reprint.

After the print comes back, add what it taught to `ENCLOSURE_PLAYBOOK.md`, and to this
skill when it's a check every case needs.
