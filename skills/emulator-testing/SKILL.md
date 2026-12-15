---
name: emulator-testing
description: Drive a real Android emulator via adb to verify that a change actually
  works on device — headless boot, screenshots with correct coordinate scaling,
  `uiautomator dump` for reliable taps, form filling, process-death vs config-change
  testing, and reading a Ktor/network debug log. Reads and maintains a project-local
  `docs/EMULATOR_TESTING.md` holding that project's own package id, AVD name, activity
  name and app-specific gotchas. Use when asked to verify something on the
  emulator/device, when a checklist or PR's Verify step needs a running app, before
  running a Gradle instrumented/e2e suite (`connectedAndroidTest` and friends), or when
  the user says "check this on the emulator", "screenshot the app", "test this on
  device".
metadata:
  author: grappim
  keywords:
  - emulator
  - adb
  - uiautomator
  - screenshot
  - device testing
  - on-device verify
  - process death
  - am kill
  - force-stop
  - frame timing
  - perfetto
  - gfxinfo
---

Generic Android/adb technique for verifying a change on a real emulator, written
package-name-agnostic so it applies to any KMP/Android project. It does **not** know
this project's package id, AVD name, screens or app-specific quirks — that lives in
`docs/EMULATOR_TESTING.md` in the current repo, which this skill reads first and keeps
up to date.

**Hard rule, before the first tap of any session: never compute a tap coordinate by
eyeballing a screenshot's pixel position.** Get real bounds from `uiautomator dump`
(Step 2) first, every time, including what looks like an obvious single target on an
uncluttered screen. This has been the single most repeated mistake this skill exists to
prevent — three separate confirmed occurrences (missed taps, wasted round-trips) came
from skipping straight to a screenshot-estimated coordinate instead of dumping first,
despite Step 2 below already spelling out why. Read that as evidence the warning needs
to be obeyed at the top, not just documented further down.

**Scale the check to the step.** For a scaffolding-sized change (a placeholder screen,
module skeletons, DI wiring a test already proves) the host gates — build, lint, tests —
are enough; the user called an emulator run there "overkill". Even if a checklist
Verify line asks for one, suggest skipping it with a `Note:` and save the emulator for
real screens and flows.

## Step 0. Read the project doc

Look for `docs/EMULATOR_TESTING.md` (check the project's `CLAUDE.md` for a different
path first — some projects point elsewhere). If it exists, read it before doing
anything: it has the concrete package id(s), activity name, AVD name and the app's own
previously-discovered gotchas, which turn every recipe below from a template into a
runnable command.

The AVD name, SDK path and similar facts differ per machine. They go in the project's
gitignored `docs/machine.local.md` (see the agentic-grappim README, "Machine-local facts").
The project doc says only what kind of device the app needs.

If it does not exist, create it from the template in Step 5 the first time this skill
verifies something in this project — fill in the package id, activity name and AVD name
by reading the app's `build.gradle.kts`/manifest and `~/Android/Sdk` (`emulator
-list-avds` for the AVD name if it isn't already recorded anywhere).

The doc's AVD name can come from another machine. If `emulator -list-avds` is empty and
`~/Android/Sdk` has no `system-images/` or `cmdline-tools/`, install cmdline-tools from
`dl.google.com/android/repository/commandlinetools-linux-<build>_latest.zip` into
`cmdline-tools/latest`, then `sdkmanager "system-images;android-<api>;google_apis;x86_64"`
and `avdmanager create avd`. Record the new name in `docs/machine.local.md`, not the project doc.

## Step 1. Boot and screenshot

**Check `adb devices -l` before assuming a bare `adb`/`./gradlew installXxx` call reaches
the AVD.** A real phone connected over USB is a device too, and if it's the only one
attached, an install task and every unqualified `adb` command silently go to *it* instead
of the emulator — with no error to flag the mix-up. Worse, it may be screen-locked with a
PIN nobody here has: a screenshot of a PIN pad is not the AVD failing to boot, it's the
wrong device answering. Don't try to unlock or guess a PIN on hardware that isn't this
setup's own test device. Boot the AVD explicitly and pass every subsequent command
`-s <avd-serial>` (`emulator-5554` by default), or `export ANDROID_SERIAL`, from the first
command, rather than relying on adb's single-device default: another session can boot its own
emulator halfway through your check.

**An emulator can be shared with another agent session.** One already running that you
didn't start this session may be in use. Ask before you install to it, clear data on it,
or run a suite on it, since the suite's orchestrator wipes app data. It works the other
way too: another session can pick up an emulator you booted. Check what's in the
foreground before each step, and don't `emu kill` it while it's still in use.

**Shut down an emulator you booted once the testing is done.** Before you report back,
run `adb emu kill` (with `-s <serial>` when several are attached) and confirm `adb devices`
no longer lists it. A headless emulator has no window, so nobody notices it running for
hours and holding RAM and CPU. Leave it up only when the user says they'll keep testing, or
another session is using it, and say in your report that it's still running.

**On a device the user is also driving, read which app they're in before any `pm clear`/`pm revoke`:**
`dumpsys activity activities | grep topResumedActivity`. With several flavors installed, a command
aimed at the wrong package succeeds silently and you report a reset that never happened.

Headless, no snapshot, no interaction needed beyond `input tap`:

```bash
~/Android/Sdk/emulator/emulator -avd <avd-name> -no-snapshot-save -no-boot-anim \
  -gpu swiftshader_indirect &
adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done'
adb shell am start -n <package-id>/<fully-qualified-activity-name>
adb exec-out screencap -p > shot.png   # then read shot.png; tap with `adb shell input tap X Y`
adb emu kill                           # don't leave it running
```

**Reading a raw screenshot with the Read tool used to be able to fail with "over the
N-line ollama-relay threshold"** — a local-plugin `PreToolUse` hook (the `ollama-relay`
plugin) ran `wc -l` on every file including binaries, and a `screencap` PNG's raw byte
noise routinely exceeded the text-oriented line threshold by chance. Fixed at the hook
level 2026-09-11 (`plugins/ollama-relay/bin/_common.sh`'s `_orelay_is_binary`, which now
short-circuits any binary file past the line-count check before it can misfire) — a raw
screenshot Read is no longer denied for this reason. If this error reappears, the fix
didn't reach the environment in play; re-encoding the image at a lower quality/cropping
it (as before) still works as a last-resort bypass, but shouldn't be needed routinely
anymore. Downsizing before reading can still be worth doing purely to cut image-token
cost, independent of the (now-fixed) gate — **if you do resize, any tap coordinate read
off the resized image must be scaled back up by that same factor** before `adb shell
input tap`, easy to forget once a few taps in a row used real, unscaled `uiautomator
dump` bounds, exactly the mixed-coordinate-space trap Step 2 below already warns about,
just with a new source for the wrong-scale number.

`am start -n` needs the **fully-qualified** activity name (no leading dot) the moment
the package id carries a build-flavor suffix — the class itself isn't renamed, only the
package. If the app ships multiple flavors/variants with different application ids,
pick one for day-to-day verification (they're usually identical besides the id) and
record which in the project doc rather than re-deriving it every session.

**A Gradle-run instrumented suite (`connectedAndroidDeviceTest`/`connectedAndroidTest`) against
this same emulator can fail with `NoSuchMethodException:
android.hardware.input.InputManager.getInstance` even though the code under test is fine.** An
old `androidx.test.espresso:espresso-core` (transitively pulled in below ~3.6, commonly by
`androidx.compose.ui:ui-test-junit4`) reflects for a method removed on API 34+; a modern AVD
(API 34+) hits this on the first run. Force a newer `espresso-core` (3.6.1+) as a direct
dependency of the test source set rather than debugging the test itself.

**Under AndroidX Test Orchestrator, a `connected*AndroidTest` run that dies part-way can still
end `BUILD SUCCESSFUL`.** Read the counts in `build/outputs/androidTest-results/connected/.../*.xml`
before reporting a pass (the file name holds spaces and parens, `TEST-<AVD>(AVD) - <api>.xml`, so
iterate with `find -print0`, not `$(find …)`). Seen: started about 40 s after a cold boot, the run stopped after 1 test.
The XML held a `testRunFailed` "Process crashed" entry, and logcat showed the orchestrator's
`ClientNotConnected: Couldn't find a binder published by androidx.test.services`. A rerun on the
settled device passed every test. Wait a minute after `sys.boot_completed` before starting a suite.
The same applies to a manual check: on a cold-booted API 37 16k-page AVD, the low-memory killer
took the app seconds after launch (`lowmemorykiller: Kill '<pkg>' … min watermark`, no
`AndroidRuntime` FATAL), which looks like a crash. Grep logcat for `lowmemorykiller` before
blaming the build.

**A Compose e2e test that sets text through semantics (`performTextReplacement`) while a real
keyboard is attached can lose the edit.** Gboard holds its own copy of the field and sends it back
through the input connection, overwriting the test's value. It also opens even with
`show_ime_with_hard_keyboard=0`, and under `imePadding()` it moves buttons while a tap is being
computed. Run text-entry tests inside `InterceptPlatformTextInput(interceptor = { _, _ ->
awaitCancellation() })` so no keyboard session starts. Don't use `FLAG_ALT_FOCUSABLE_IM`: tried,
the keyboard stayed up and lost taps got worse. Cover inset behaviour in a separate test that waits
for the keyboard height to settle, then only asserts.

**Trust a newly created AVD only after `adb logcat -d -b crash` is quiet for a minute.** A
graphics mismatch between a new system image and the emulator can abort `surfaceflinger` every few
seconds while `sys.boot_completed` is 1. Then `screencap` writes the abort text into the `.png`
with exit 0 (check with `file`), shell `nc`/`ping` report "Network is unreachable", and an install
can vanish at the next restart. None of that is the app. **Read which process is crashing**
(`grep ">>> "` in the crash buffer) before waiting it out: an API 37 image's
`android.hardware.uwb-service` HAL crash-loops every 5 s from boot forever and is harmless, while
`surfaceflinger` is the one that matters.

## Step 2. Tap accurately

**`screencap`'s image is scaled relative to the device's real pixel grid.** Coordinates
read off a screenshot need multiplying by the device's scale factor before they're fed
to `input tap` — get that factor once (compare a screenshot's dimensions to `adb shell
wm size`) and record it in the project doc. This is easy to forget mid-session once a
few taps in a row used *already-scaled* coordinates pulled from a `uiautomator dump` —
the two coordinate spaces look identical in a tool call and nothing errors when they're
mixed, a tap just lands on whatever was underneath.

**"Lands on whatever was underneath" is not a hypothetical when the tap is a delete
confirmation.** A scaling slip that mis-taps a normal button just needs a retry; the same
slip on a `Delete`/`Yes` dialog silently confirms deletion of whatever row the mis-scaled
coordinate actually landed on, with no error to catch it — the dialog's own screenshot
looks identical either way. Confirmed: a `Delete page` confirm tap computed from a stale,
unscaled coordinate deleted an unrelated row instead of the intended one. Before
confirming any destructive dialog, re-derive the tap coordinate fresh (re-screenshot or
re-dump right before it, don't reuse one from earlier in the sequence) and read the
dialog/toast that names *which* item, not just that a confirm dialog is showing.
While a Compose `AlertDialog` is open, the dump holds only the dialog's window: count a `ui.py`
index among the dialog's own nodes (its "Delete" is index 0 even when the screen behind has more).

`adb shell uiautomator dump /sdcard/window_dump.xml && adb pull /sdcard/window_dump.xml`
sidesteps the arithmetic entirely: its `bounds="[x1,y1][x2,y2]"` values are already in
real device pixels, so a center computed from them needs no scaling. Reach for the dump
over eyeballing the screenshot whenever a tap is going into a dialog, a dropdown menu, or
any screen where several fields sit close together — the cost of one dump is lower than
the cost of a mis-tap that fails silently.

**Use the bundled `ui.py` rather than parsing a dump by hand**: `python3 -I
~/.claude/skills/emulator-testing/ui.py tap "<text or content-desc>" [n]` dumps, finds the
node and taps its centre; `ui.py list` prints every labelled node with its bounds. It dumps
fresh on each call, so a layout that moved (an inline error, an open keyboard) can't leave it
with a stale coordinate.
**`ui.py` ignores your `adb -s`**: with two devices attached it fails "more than one device".
`export ANDROID_SERIAL=<serial>` in the same call.
**Chain `ui.py` calls with `&&`, never `;`**: a missed label exits non-zero, and with `;` the
raw `input tap`/`input text` calls after it still run on whatever screen is actually showing
(an app that reopened a section's sub-stack typed into the wrong dialog this way).
**`ui.py` matches the dump's raw, XML-escaped text**: a label with `&` needs `tap "Backup &amp; Export"`,
and `tap "Backup & Export"` reports 0 found.
**Its `[n]` index counts a filled Compose `OutlinedTextField`'s label node too**: the label
stays in the dump as its own node once the field has text. `tap "Label" 0` then hits the
filled row, not the next empty one, and the typed text lands in the wrong field. Tap an empty
field by its bounds from a fresh `list` instead.

**`adb shell input swipe x1 y1 x2 y2 duration` does not land a Compose
`detectDragGestures`-based drag's `onDragStart` at `(x1,y1)` — touch-slop consumption
shifts it, and the shift is neither the raw down point nor a fixed offset.** Compose's
drag detector only fires `onDragStart` once the pointer has moved past
`viewConfiguration.touchSlop` from the down point, so the position it reports is
`(x1,y1)` plus however far along the swipe path slop consumed — and with `input swipe`'s
coarse, fixed-step interpolation (not a real finger's continuous motion), that "how far"
varies with the swipe's direction and total distance, not just a constant like touch
slop's dp value would suggest. Confirmed: two swipes of the same duration from
different-but-nearby down points, using the same direction/magnitude, produced
`onDragStart` positions offset from the down point by inconsistent amounts (translating
the whole swipe by a fixed vector did *not* translate the landing point by the same
vector); switching the swipe to a different direction from a similarly-corrected down
point produced an even larger, differently-signed offset. When the drag target is small
(e.g. a label's placement-estimate bounding box, a handle), don't try to compute the
correct down point analytically from one prior sample — add a temporary log of the
`onDragStart` position (or whatever coordinate the gesture handler receives) at the
call site, rebuild, and iterate empirically: adjust the down point by the observed miss
distance, re-swipe, re-read the log, repeat. A miss costs nothing (state doesn't change),
so a few log-guided iterations is cheaper than deriving the transform in advance.

**This isn't only a dense-screen problem — a lone, obvious-looking target gets mis-tapped
just as often.** One project missed the same way three separate times in one session: an
action-bar overflow icon (landed on "Delete" instead), a single bottom-overlay button
(missed by ~500px scaling a displayed-image position instead of using real pixels), and
one row in an otherwise sparse file list (picked the wrong file, mixing screenshot-display
and device-pixel coordinate spaces). None of these were dialogs or crowded layouts — the
target just looked unambiguous enough in the screenshot to seem safe to eyeball. Treat
"there's only one plausible thing to tap here" as no safer than a dense screen: dump first,
tap from the dump's bounds, every time a tap needs to land on a specific element rather
than just closing/dismissing something. Reserve eyeballing a screenshot for confirming what
rendered, never for computing where to tap next.

Three dump-specific gotchas worth knowing before trusting a grep against it:

- **A day in a `DatePickerDialog` calendar grid is addressed by `content-desc`**
  (e.g. "Friday, August 14, 2026"), not by the visible digit's `text` — grepping for the
  digit finds the wrong node and a mistap lands on a different day with no visible error
  until the field is checked afterward. A Compose Material 3 `DatePicker` puts the same full
  date in the day's `text` instead ("Tuesday, November 10, 2026"); `ui.py tap` with the full
  date finds either form.
- **A custom field built from a `readOnly` `OutlinedTextField` plus a transparent
  click-overlay `Box`** — the usual Compose shape for a field that opens something other
  than the keyboard (a menu, a date picker) — can make its own placeholder text
  invisible to the dump's text search while the field is empty, unlike a plain text
  field's placeholder. The field is still there and still tappable; compute its centre
  from the screenshot or from surrounding fields' known spacing rather than trusting an
  empty grep to mean "not rendered yet".
- **A dump holds only what is on screen.** Rows of a scrolled `Column` or a lazy list below the
  fold are not in it, so an empty grep for `checked="true"` or a label can mean "not scrolled to",
  not "not set". Scroll, dump again, and only then call it missing.
  To walk a long list dump by dump, swipe slowly (about 800 px over 1500 ms): a 400 ms
  `input swipe` flings, a row passes between two dumps, and the walk reports a gap the app
  does not have.
- **A Compose `FilterChip`'s `checked="true"` is on the chip node, not on its text node.**
  Grepping the label's own node always reads `checked="false"`; match the `checkable` parent
  that contains the label.
  Same shape for an `IconButton`'s `enabled`: the `content-desc` is on the `Icon` child, which
  always reads `enabled="true"`; the disabled state is on its `clickable` parent.
- **An `ExposedDropdownMenuBox` anchor's clickable region is the entire field box**,
  label to bottom border, not a narrow strip around the value text — its
  `clickable="true"` bounds in the dump are usually noticeably taller than they look in
  a screenshot.

## Step 3. Fill a form

**Tap the first field once, then `input keyevent KEYCODE_TAB` between fields** if the
framework honors TAB for focus (Compose does, for single-line fields only: a multi-line
`TextField` takes the TAB as a tab character and keeps focus). Re-tapping by coordinate goes wrong the
moment the keyboard opens and shifts the layout, or the moment validation adds/removes
content between fields — a mis-tap lands on whatever moved into that spot. Re-screenshot
before trusting stale coordinates on any screen where content can grow (an inline
warning, a notice banner) between one field and the next.

**`input text` needs a `sleep 1` after each field**, or a long value arrives
**truncated** — which then fails validation in a way that reads exactly like a wrong
value and sends debugging in the wrong direction. Compare the field's visible content
(dot count for a password, character count for text) against a screenshot of a
known-good attempt before believing a validation error is about the *value* rather than
the *input method*. The same pause is needed after a `KEYCODE_TAB` and before the next
`input text`: without it the value lost its first character. Don't fix that by retyping into
the field — the keyboard's autocorrect then swapped the retyped word for a different one.
Clear the app's data and fill the form again, with the pauses.

**`input text` can silently drop everything from a space onward when the very next
character is `@`.** `adb shell input text "Hey @admin"` landed only `"Hey"` in the
field — not a timing truncation (the sleep-1 issue above), a specific space-then-`@`
sequence the `input` tool's own text-to-keyevent translation seems to choke on.
Substituting `%s` for that one space (`input text` already treats `%s` as a literal
space) — `adb shell input text "Hey%s@admin"` — landed the full string correctly.
Compare the field's actual content against what was sent before assuming a short
result means the app itself rejected part of the input; try the `%s` substitution
first for any string containing `<space>@`.
**`input text` with `(`, `)`, `;`, `&` or quotes fails in the device shell** ("syntax error:
unexpected '('"): `adb` hands the string to the device's `sh`, which parses it. Single-quote the
text inside a double-quoted adb argument: `adb shell "input text '%s(ed.)'"`.

**Clearing a field to retry: `input keycombination 113 29` (Ctrl+A) does not reliably
select-all in a Compose `OutlinedTextField`/`BasicTextField`** — confirmed on a
Compose Multiplatform app, where it deleted only a few trailing characters instead of
selecting everything, leaving the field a corrupted mix of old and new text once new
text was typed over the partial selection. Use `input keyevent KEYCODE_MOVE_END`
followed by a run of ~40 individual `input keyevent KEYCODE_DEL` calls instead — slower
but actually clears the field regardless of what framework renders it. On the last
field, `input keyevent KEYCODE_ENTER` often submits the form if it wires
`ImeAction.Done` to the submit action — cheaper than hunting for a submit button's
coordinates under an open keyboard, worth trying before assuming it doesn't apply.

**On a multi-line wrapped field, `KEYCODE_MOVE_END` moves to the end of the current
*visual* line, not the end of the whole field.** A tap that lands mid-paragraph (easy
to do without re-measuring after the text reflows) plus `MOVE_END` then types/deletes
at that line's end, not the field's true end — text typed there lands spliced into the
middle of the content instead of appended, and a delete run clears the wrong span. This
is a different mechanism from the space-then-`@` drop above (both can make typed text
land somewhere unexpected, but this one is a cursor-position bug, not a dropped
character). Tap as close as possible to the actual last visible character of the field
before trusting `MOVE_END` to reach the true end, or verify the cursor landed where
expected via a screenshot before typing/deleting. **Ctrl+End (`input keycombination 113
123`) doesn't reach the field's end in a Compose `BasicTextField` either** — confirmed
it left the cursor where the tap had put it. When the exact starting content doesn't
matter, the reliable route is clearing the field outright (a run of `KEYCODE_DEL` plus
a run of `KEYCODE_FORWARD_DEL`, which together clear it from any cursor position) and
typing the whole intended text from scratch.
**Right after `input text`, cursor keys may not move at all**: Gboard still holds the
last word as a composition, so `MOVE_END`/`DPAD_RIGHT` to step past text the app
inserted after the cursor (e.g. a closing `**` from a formatting button) silently no-op
and the next keystroke lands inside it. Order the input so nothing has to be stepped
over, or verify the field's text in a dump before typing on.

**`input text`/`input keyevent` with no field focused takes the window out of touch
mode**, and after a rotation Compose then focuses the first focusable field by itself
(keyboard up, `mInputShown=true`). It looks exactly like a focus-restore bug. Tap the
field before typing; to read the keyboard's state, `dumpsys input_method | grep -o
'mInputShown=[a-z]*'`.

**A fresh emulator boot can pop a first-run tutorial** (a stylus tutorial on some Pixel
AVDs, a setup wizard screen) **over the first field tapped**, and it eats every tap
after with no error — it has its own dismiss control, not a system back gesture.
Screenshot before trusting that a field actually received what was typed right after a
cold boot.

## Step 4. Prove behavior, not just appearance

A handful of methodological points that keep a screenshot from proving something it
doesn't:

- **To find out which of two overlapping causes produced an effect, diverge them.** If a
  UI value could come from either a stored preference or the system/window default, a
  screenshot where both happen to agree proves nothing about which one the app actually
  reads — set them to disagree first, then a single screenshot has one explanation.
- **A blank screen behind a splash screen's `keepOnScreenCondition` is not proof the
  content underneath failed to render** — the splash overlay and the composed content
  are independent; a screenshot only shows whichever is on top. Confirmed: a screen
  that looked permanently stuck on splash after a nav-restoration fix was actually
  rendering the correct restored screen the entire time — `uiautomator dump` found the
  expected field text in the view tree even though the screenshot showed nothing but
  the splash. When a screenshot after a change looks blank/stuck, dump the view
  hierarchy before concluding the change broke rendering; it may only have broken
  whatever signal was supposed to dismiss the splash.
- **A list backed by a local cache renders identically whether the last network refresh
  succeeded, failed, or never ran.** A screenshot of populated rows is not evidence a
  request happened; read the network debug log for that (below), or force a state where
  cache and server are known to disagree (clear local storage/log back in against a
  different backend) before trusting what's on screen.
- **Trigger a repeatable effect (a refresh on return, a reload) twice in a row, not once.** A
  trigger latched in state (a `Boolean` set to `true` and never reset) passes the first check and
  silently ignores the second. Single-pane hides it because the screen leaves composition and its
  state starts over; in a two-pane layout the list stays composed and only the second check shows it.
- **In a two-pane list-detail layout, close the detail with system back too, not only the in-app
  arrow, and check the detail is gone, not just that the app stayed open.** Material's
  `ListDetailSceneStrategy` (default `PopUntilScaffoldValueChange`) won't pop `[list, detail]` to
  `[list]` when a lone list still lays out an empty detail pane, so a screen without its own back
  handler exits the app on system back while its arrow works. Another screen's handler can also
  swallow the back without closing anything.
- **A state that only exists while a network call is in flight** is caught by
  backgrounding the tap that triggers it, not by sleeping first:
  `adb shell input tap X Y &` then immediately `adb exec-out screencap -p > shot.png`.
  Pick the widest window available (the attempt with the longest visible delay/backoff)
  for the most reliable capture.
- **Grep the request/response log *lines*, never the whole log tag.** A verbose HTTP
  logger interleaves full response bodies with everything else, burying the one line
  that matters. Narrow the grep to the literal markers the logger uses (e.g.
  `REQUEST:|RESPONSE: |failed with exception`), and `adb logcat -c` (`-b events -c` for the
  `wm_relaunch`/`wm_on_create_called` lines, which plain `-c` keeps) immediately before
  the action under test so old lines don't get credited to it.
- **"Don't keep activities" is not a process-death test.** It recreates the activity
  inside the same still-running process, so anything that only breaks when the process
  itself is rebuilt passes it anyway. The real check backgrounds the app and kills the
  process:

  ```bash
  adb shell input keyevent KEYCODE_HOME && adb shell am kill <package-id>
  adb shell am start -n <package-id>/<fully-qualified-activity-name>
  ```

  `am kill` only kills a background process: one second after `KEYCODE_HOME` it can still be
  foreground and nothing happens. Wait a few seconds and check `adb shell pidof <package-id>`
  is empty before the relaunch, or the "restore" never ran.

  `am kill` keeps the task and any saved-instance-state; `force-stop` discards both. Pick
  the one that matches what's under test — `am kill` for in-memory back stack / UI
  `rememberSaveable` state, `force-stop` for anything that has to survive a full cold
  start from disk (a local database, a persisted preference).
  A Recents swipe with the process alive finishes the activity, so `ViewModel.onCleared` runs.
  To test what a swipe leaves behind without that cleanup, `am kill` first, then swipe.

  **Relaunch with `am start -n`, not `monkey … LAUNCHER`.** For a `standard`-launch-mode
  root activity (no `launchMode` in the manifest — the common case), `am start -n` after
  an `am kill` prints `Warning: Activity not started, its current task has been brought
  to the front` and correctly resumes the killed activity's own record (`sz=` stays at
  1), which is what actually exercises `onSaveInstanceState`/process-death restore.
  `monkey -c android.intent.category.LAUNCHER` does **not** get this task-reuse
  treatment and instead **starts a brand-new activity instance on top on every call, including
  the first one after a kill** — confirmed by checking `pidof` was genuinely empty before
  the relaunch and `dumpsys activity activities`'s `sz=` count going 1→2 on a single
  monkey call, immediately after a clean single-instance task. A screen that renders as
  the app's start destination after this looks exactly like a back-stack-restore bug but
  is actually the relaunch technique creating a fresh activity instead of restoring the
  killed one — re-run with `am start -n` before concluding restore is broken.
  The reverse holds too: a task first started with a bare `am start -n` gets a second instance
  stacked on it when the launcher or taskbar reopens the app (a desktop-window minimize test).
  When a test reopens from the launcher, start the task with `am start -a
  android.intent.action.MAIN -c android.intent.category.LAUNCHER -n <activity>`.

  **Run the kill cycle once, from a clean task**, regardless of which relaunch command is
  used: repeatedly killing and relaunching without resetting first can still leave stale
  task state behind on some OS/AVD combinations. `adb shell am force-stop <package-id>`
  first to reset the task, relaunch, navigate back to the screen under test, and only
  then background + `am kill`. `dumpsys activity activities | grep <package-id>` (the
  `sz=`/`numActivities` count) tells you which situation you're in. An outbound link (a
  browser opened from inside the app) leaves the same kind of dirty multi-activity task
  behind — `force-stop` both apps before starting a cycle that follows one.
- **Confirming *which* URL an outbound link opened is a logcat check** (`adb logcat -c`,
  tap, then `grep "ActivityTaskManager.*START"` for the line's `dat=`/`capturedLink=`
  field) rather than a screenshot — a browser's own first-run page looks the same
  regardless of destination. **But `ActivityTaskManager` elides a long `dat=` value**
  (e.g. `dat=https://github.com/...`, confirmed truncated rather than the real value) —
  this only reliably confirms a short URL. Past a short path, screenshot the browser's
  address bar instead (tap it to expand the display) and read the real value from there.
- **An upgrade test installs the new build over the old one in place**: check both APKs'
  `apksigner verify --print-certs` digest and `aapt2 dump badging` versionCode first (a
  different cert fails `install -r`; a lower code refuses it), and `dumpsys package <pkg>` keeping
  `firstInstallTime` while `lastUpdateTime` moves proves it really was an upgrade. Change a setting
  on the old build beforehand, so "it survived" has something to check. After `install -r`,
  `am start` can report "delivered to currently running top-most instance": force-stop and start
  again before calling it a cold start.
- **Coordinates and in-memory state don't survive a process boundary either.** If
  filters, sort order, or list position live in memory, a `force-stop` + relaunch can
  bring the same screen back in a *different* arrangement — re-screenshot after every
  relaunch rather than reusing a pre-kill coordinate.
- **A modern, high-API AVD can silently mask an IME-insets/`windowSoftInputMode` bug
  that a real device on an older API hits.** A missing `android:windowSoftInputMode`
  on the activity broke `imePadding()`-based layouts (content rendered blank behind
  the keyboard) on a real Android 10/API 29 device, while a same-app, same-screen test
  on a current-API AVD never reproduced it at all — that AVD's own edge-to-edge insets
  dispatch delivered usable IME insets even without the manifest flag. A fix or a "no
  repro" verdict for anything keyboard/insets-shaped (`imePadding`, `navigationBars`,
  `WindowInsets.ime`) that was only checked against one modern-API AVD is not yet
  verified for a real user on an older OS — say so rather than calling it confirmed,
  and prefer a real device or a lower-API AVD when one is available.

- **To tell a per-app network block from a network problem, compare UIDs with a control.** Run
  `adb shell "run-as <pkg> sh -c 'nc -z -w 3 <host> <port>; echo rc=\$?'"` against the same target
  from plain `adb shell`, plus a public control such as `1.1.1.1 443` under both. App UID timing out
  where the shell connects, with the public control fine, is a per-app block. Needs a debuggable
  build and the screen on: if the public control fails too (a dozing phone), the run means nothing.
  An AVD below the newest API can't reproduce a restriction that OS version introduced.
  **Android 17 local network (`ACCESS_LOCAL_NETWORK`) on an AVD:** the API 37.2 image ships
  `RESTRICT_LOCAL_NETWORK` disabled (`dumpsys platform_compat`), so a denied app connects anyway.
  Turn it on with `am compat enable RESTRICT_LOCAL_NETWORK <pkg>` (`am compat reset` after). It
  then blocks only the guest's connected subnet, `10.0.2.0/24`: aim at `10.0.2.2`, not a forwarded
  private address (`192.168.122.1` stayed reachable). Under the override the `run-as nc` probe
  above timed out to every host, granted or not: judge by the app's own requests.

## Step 4b. Frame-level timing — when a screenshot can't tell you *how long*

A screenshot (or even a "screenshot right after backgrounding the tap") answers "does it
render." It cannot answer "does it render *fast*," and eyeballing "screen A feels slower
than screen B" is unreliable enough to get corrected by real data — reach for one of
these instead of trusting the impression.

**Quick look — `dumpsys gfxinfo`'s raw per-frame timestamps, zero setup:**

```bash
adb shell dumpsys gfxinfo <package-id> reset
adb shell input tap X Y
adb shell dumpsys gfxinfo <package-id> framestats > out.txt
```

Despite the `framestats` argument, the interesting part is a `---PROFILEDATA---` block
containing a CSV header and one row per frame with real nanosecond timestamps
(`HandleInputStart`, `AnimationStart`, `PerformTraversalsStart`, `DrawStart`,
`FrameCompleted`, …). `FrameCompleted − HandleInputStart` of the last row is a screen's
real tap-to-settled time — cheap enough to run for both sides of an "A feels slower than
B" question before touching any code. **The last row in a short capture can carry stale
values from the ring buffer** (a `FrameCompleted`/`GpuCompleted` timestamp far smaller
than the row's own `SwapBuffers` — a dead giveaway) for a frame whose GPU-side fields
were never populated; use `SwapBuffersCompleted` instead when that happens.
**A `9Xth gpu percentile` that lands suspiciously round and huge (e.g. exactly `4950ms`,
the histogram's own top bucket boundary) on an AVD running `-gpu swiftshader_indirect`
is the histogram's overflow bucket catching frames whose GPU-completion timestamp was
never populated by the software renderer — not a real multi-second GPU frame.**

**Deeper look — Perfetto, when you need to know *why*, not just *how long*:**

```bash
adb shell perfetto -o /data/misc/perfetto-traces/t.perfetto-trace -t 8s \
  sched freq idle am wm gfx view input dalvik hal res memory binder_driver &
sleep 1.5   # let tracing actually start before the action under test
adb shell input tap X Y
sleep 5     # >= the -t duration minus the head start, or the pull races the writer
adb pull /data/misc/perfetto-traces/t.perfetto-trace
```

**Don't pull immediately after your own sleeps add up to `-t`'s duration** — the on-device
process needs a moment past that to flush and close the file; a pull that races it
silently grabs a 0-byte file with no error. Check the file size (or just `ls` it on
device) before trusting a pull, and re-pull once it's stopped growing.

Analyze with the `perfetto` Python package's `TraceProcessor` (`pip install perfetto` —
use a venv, `pip` refuses a bare install as "externally managed" on most distros; the
first `TraceProcessor(...)` call downloads a `trace_processor_shell` binary from Google
over the network):

```python
from perfetto.trace_processor import TraceProcessor
tp = TraceProcessor(trace='t.perfetto-trace')
```

**`QueryResultIterator.as_pandas_dataframe()` fails with "pandas/numpy dependency missing"**
even in a fresh venv with only `perfetto` installed — that package doesn't pull them in. Iterate
the query result directly instead (`for row in tp.query("select ..."): row.some_column`), which
needs neither and is enough for count/sum/max-style aggregate queries.

Three things that aren't obvious from the schema:

- **`actual_frame_timeline_slice` is system-wide, not scoped to the app under test** —
  an unfiltered query mixes in SurfaceFlinger, systemui, the launcher, and
  `system_server`'s own frames alongside the app's. A jank percentage computed without
  filtering overstates or understates the app's real number. Join through `process`
  first: `select afts.* from actual_frame_timeline_slice afts join process p on
  afts.upid = p.upid where p.name = '<package-id>'`.
- **The main thread's name is truncated to 15 chars by the Linux `comm` field and is
  usually *not* `"main"`** — it's the tail end of the package name instead (e.g.
  `losmobile.debug` for `com.grappim.wallosmobile.debug`). Filter `thread` by
  `tid = <pid>` (the main thread's tid always equals the process pid), not by name.
- **`thread_state.state = 'S'` (sleeping) and `'Running'` mean opposite things for a
  "why is this slow" question, and only one of them is a code bug.** A long `Running`
  span is the thread genuinely busy computing something — that's a real stall, and the
  overlapping `slice` rows (join on `thread_track.utid`) name what it was doing. A long
  `S` span is the thread idle, blocked on I/O or simply out of work — completely normal
  while waiting on a network response, and *not* evidence of a blocking bug no matter how
  long it lasts. Check `state` before concluding a gap in rendered frames means the main
  thread is stuck; it usually means the opposite.

**What changes on a real device vs. the AVD.** `dumpsys gfxinfo` works identically and its
numbers are clean — no histogram-overflow or ring-buffer artifacts (those are
software-renderer-specific, see above). Perfetto is where real devices diverge:

- **Whether the deep Perfetto capture works at all is a per-device OEM SELinux/ftrace
  policy question, not something `ro.build.type`/`ro.debuggable` predicts.** Two `user`
  (non-rooted) devices can differ completely: one denies tracing outright
  (`adb shell ls /sys/kernel/debug/tracing/` → `Permission denied` on nearly every entry,
  app-level slices like `Choreographer#doFrame` totally absent even though the capture
  "succeeds" with no error), the other works fully. Check
  `adb shell id | grep readtracefs` before trusting — or debugging the absence of —
  app-level slices on a new device; its presence/absence is the actual predictor.
- **`actual_frame_timeline_slice` additionally needs API 31+** (the SurfaceFlinger
  frame-timeline API added in Android 12), independent of the ftrace-permission question
  above. Run `select count(*) from actual_frame_timeline_slice` before treating an empty
  result as "no jank found" rather than "wrong API level for this table."
- **`dumpsys gfxinfo`'s `Number High input latency` counter is unreliable when the tap/swipe
  was synthetic (`adb shell input tap`/`swipe`).** It fired on the large majority of frames
  even during a capture whose real frame-duration percentiles were excellent (90th
  percentile 8-10ms) and a Perfetto capture of the same run confirmed the actual worst
  frame was ~10ms — synthetic touch injection doesn't match the timestamp cadence this
  counter expects from a real finger. Don't use it as a jank signal from this harness; the
  percentile/histogram frame-duration numbers are the trustworthy part of a `gfxinfo`
  capture regardless of input source.
- **A finding on one real device doesn't transfer to another without checking** — device
  age/GPU can be the dominant factor. Severe jank reproduced reliably on an older,
  weaker-GPU device and did not reproduce at all on a newer flagship running the identical
  APK and journey. Treat a single real device's result as that device's result, not as
  "real hardware" in general, until a second device agrees.

**Forcing a state that depends on real, variable timing — don't race it, force it.**
Trying to screenshot an in-flight/loading state by timing `sleep` against a real
network's actual latency wastes attempts the moment that latency isn't constant (a local
dev server's response time can vary 10ms to 700ms+ run to run, and adb's own
shell-dispatch overhead adds more jitter neither side accounts for). Cut connectivity
*before* the action instead, so the in-flight state is guaranteed to hold open long
enough to screenshot at leisure:

```bash
adb shell cmd connectivity airplane-mode enable
adb shell svc wifi disable
# ... trigger the action, screenshot whenever ...
adb shell cmd connectivity airplane-mode disable
adb shell svc wifi enable
```

This exercises the failure path rather than a slow success, but visually the loading
state looks identical either way and this is the only version of the screenshot you can
actually land on the first try. (`adb root` does not work on standard AVD system images
— "cannot run as root in production builds" — so an iptables-based packet-drop, which
would preserve the success path by hanging instead of failing, isn't available; network
toggling is the practical option.)

## Step 5. Networking, storage, and other device mechanics

- **A default AVD's data partition (often 6G) can fill up fast once several build
  variants coexist on it** — a debug build, a release build, a `nonMinifiedRelease`
  benchmark variant, and a `connectedAndroidTest` target APK together hit 93% full on
  one AVD and made a Gradle-driven `connectedAndroidTest`/macrobenchmark run fail with
  `IOException: Requested internal only, but not enough space` (`adb shell df /data`
  confirms before assuming the test itself is broken). **Editing `disk.dataPartition.size`
  in the AVD's `config.ini` does not resize an already-created `userdata-qemu.img`** —
  kill the emulator and relaunch with both `-wipe-data` and `-partition-size <MB>`
  together (e.g. `-wipe-data -partition-size 12288` for 12G) to actually recreate the
  partition at the new size. This wipes the AVD, so anything seeded on it (a login
  session, planted storage state) needs redoing after.
- **`localhost` from the emulator is the emulator itself** — reach the host machine at
  `10.0.2.2` (e.g. a local dev server on `:8080` is `http://10.0.2.2:8080` from the
  app). If commands run through a sandboxed Bash tool that blocks loopback, `curl` to
  `127.0.0.1`, `adb`, and the emulator process itself typically all need the sandbox
  disabled for this project's local backend — reflect that in the project doc rather
  than rediscovering it.
- **Toggling network reachability**: `adb shell cmd connectivity airplane-mode enable` /
  `disable`, give it a few seconds either way. An emulator can carry two networks that
  both report internet capability, so a connectivity-change callback can fire twice —
  the *second* firing is the real state; a listener that reads only the first callback
  and stops can misreport connectivity as broken when it isn't.
- **Rotation**:
  ```bash
  adb shell settings put system accelerometer_rotation 0   # or the AVD ignores the next line
  adb shell settings put system user_rotation 1            # 1 = landscape, 0 = portrait
  adb shell settings put system accelerometer_rotation 1   # put it back when done
  ```
  On an API 36 foldable AVD (Pixel 9 Pro Fold profile) which one works varies: once only
  `adb emu rotate` rotated it, another time (folded) only the settings above did. Try both and check
  `dumpsys window displays | grep mCurrentRotation`.
- **Foldable AVD**: `adb emu fold` / `adb emu unfold`. A fold locks the screen: send
  `KEYCODE_WAKEUP`, then key `82`. It has two displays, so `screencap` needs
  `-d <id from dumpsys SurfaceFlinger --display-id>`; without it the `.png` holds a warning text.
  For a resize test: `settings put global enable_freeform_support 1`,
  `am start --windowingMode 5 -n <activity>`, then `am task resize <taskId> l t r b`.
- **Split-screen on a tablet AVD**: Meta+Ctrl+Left (`input keycombination 117 113 21`), then tap
  the partner app. Move the divider with `input draganddrop <divider> <target> 2000`; `input
  swipe` left it where it was. While split, `uiautomator dump` holds only the focused window
  (often the partner app): judge the app's side from a screenshot.
- **A 4:3-class foldable**: there's no exact 4:3 profile; the closest is `avdmanager create avd
  -d "7.6in Foldable"` (7.6" fold-in, 1768×2208). Started with `-no-window`, its `adb emu fold`
  sets the device state to `CLOSED`, but the display stays full size. Fold it with
  `wm size 884x2208` (the folded half) and unfold with `wm size reset`, which gives the app the same
  size-changing recreation. Rotate it with `settings put system user_rotation`; `adb emu rotate` there
  left the display at an unexpected rotation after four calls.
- **Play listing screenshots at an exact aspect ratio** (Play's foldable set needs 1:1 unfolded,
  4:3 landscape unfolded and 10:16 portrait folded, each side 960–3840 px): no AVD display is
  exact, so set the size with `wm size WxH` (e.g. `2208x2208`, `2360x1770`, `1105x1768`) on the
  foldable AVD and screenshot; the app relayouts as on a resize. Keep the real device's height for
  4:3: a shorter crop can push the last rail item off screen. Clean the status bar with SystemUI
  demo mode (`settings put global sysui_demo_allowed 1`, then `am broadcast -a
  com.android.systemui.demo -e command enter`, `clock -e hhmm 1200`, `network -e wifi show -e
  level 4 -e fully true`, `notifications -e visible false`; `-e command exit` after). `screencap`
  writes RGBA; Play asks for 24-bit PNG, so `ffmpeg -i in.png -pix_fmt rgb24 out.png`.
  Phone screenshots hit the same limit: Play allows at most 2:1, and a 1080x2400 AVD gives 2.22:1.
  Crop off the status and gesture bars (`y 128..2288` → 1080x2160).
- **Desktop windowing (minimize/maximize/restore) on an API 36 tablet AVD**:
  `adb shell dumpsys activity service SystemUIService WMShell desktopmode moveTaskToDesk <taskId>`
  (task id from `dumpsys activity activities`) puts the app in a captioned desktop window. The
  caption is a SystemUI window, so it isn't in `uiautomator dump`: take the minimize, maximize and
  close positions from a screenshot, and remember they move once the window is maximized. Minimize
  ends the desktop session, and reopening the app from the launcher brings it back fullscreen.
  `am task resize` works on the desktop window too. Maximizing a window tall enough to fit a
  whole `verticalScroll` screen clamps its offset to 0, and restore doesn't bring it back: that's
  not drift.
- **Check every screen in a short window, not only its state**: folded landscape on a foldable
  (884 px tall on a "7.6in Foldable" via `wm size 884x2208`) or a phone in landscape. A plain
  `Column` with no `verticalScroll` passes every scroll and text check and still cuts its last
  items off, unreachable.
- **A real external keyboard** (for "switch physical/virtual keyboard without relaunch"): the
  device's `uinput` shell command registers a USB keyboard that Android treats as
  `KEYBOARD_QWERTY`, which hides the soft keyboard and changes the keyboard config, unlike
  `input keyboard text`. **But an AVD already reports `keyboard=qwerty`** (even with
  `hw.keyboard=no`), so attaching changes no configuration and recreates nothing; a real phone
  goes `nokeys` → `qwerty` and does recreate. Test the recreation through a rotation instead.
  Keep its stdin open through a fifo, or the device goes away:
  `mkfifo k; (adb shell uinput - < k &); exec 7>k`. Then write
  `{"id":1,"command":"register","name":"Ext Keyboard","vid":6353,"pid":20035,"bus":"usb","configuration":[{"type":"UI_SET_EVBIT","data":["EV_KEY","EV_SYN"]},{"type":"UI_SET_KEYBIT","data":[1,2,…,119]}]}`
  to fd 7. Type with `{"id":1,"command":"inject","events":[1,18,1,0,0,0,1,18,0,0,0,0]}` (EV_KEY
  KEY_E down, SYN, up, SYN), and detach with `exec 7>&-`.
- **Mouse and stylus input**: `input mouse tap X Y`, `input mouse scroll X Y --axis VSCROLL,-10`
  (negative scrolls down), `input stylus tap`/`input stylus swipe`. `input mouse` sends no button
  state, so a mouse drag never selects text. For that, register a `uinput` mouse the same fifo
  way: `"configuration":[{"type":"UI_SET_EVBIT","data":["EV_KEY","EV_REL","EV_SYN"]},
  {"type":"UI_SET_KEYBIT","data":[272,273,274]},{"type":"UI_SET_RELBIT","data":[0,1,8]}]`, move
  with `[2,0,dx,2,1,dy,0,0,0]`, press/release `[1,272,1,0,0,0]`/`[1,272,0,0,0,0]`, wheel
  `[2,8,-1,0,0,0]`. Its position isn't readable from `dumpsys input`: run
  `settings put system mouse_pointer_acceleration_enabled 0`, push it into the top-left corner
  with large negative moves, step out, and read the cursor off a `screencap` (it's drawn there) to
  get the px-per-unit factor (2.28 on a 320 dpi tablet). For stylus handwriting (API 34+),
  run `settings put secure stylus_handwriting_enabled 1`, then a short `input stylus swipe` inside a
  text field. Gboard switches to its handwriting toolbar instead of the keyboard and enters the
  stroke as text. `dumpsys input_method` shows `mSupportsStylusHandwriting=true` for Gboard.
- **When state is lost on rotation, separate "recreated" from "resized"** with `cmd uimode night
  yes`: it recreates the activity at the same window size. State that survives that but not a
  rotation points at composition that branches on window size, not at saving. Read `cmd uimode
  night` first: flipping to the mode already set recreates nothing. `settings put system
  font_scale 1.1` is the other same-size recreation. A 180° flip (`user_rotation` 1→3) recreates
  nothing either. Count `wm_relaunch_resume_activity` lines (`logcat -b events`) to know one ran.
  A 90° rotation is no scroll-keeping test when the content fits the new shape, or the keyboard
  closes on the way: the restored offset clamps to the new maximum. Use a same-size one.
  Run each state-loss check on the **first** recreation after a fresh launch (`force-stop`, start,
  then rotate once). A bug that fires once per process (an unsaved counter reset by a recreation)
  passes every later check and looks screen-specific.
  **A `verticalScroll` offset is lost only near the bottom.** `ScrollState` clamps the restored
  value to the first frame's `maxValue`, so something above the content that appears a frame late
  (a top bar set from a `LaunchedEffect`) moves only a value within its height of the end. A
  mid-page check passes with the bug in place. Log `snapshotFlow { value to maxValue }` once to
  find the dip, then test inside it.
- **Keyboard and focus after a recreation are a dumpsys read, not a screenshot**:
  `dumpsys input_method | grep -E "^\s*mInputShown"` says whether the soft keyboard is up, and a
  dump's `focused="true"` node says which field has focus. If the app restores focus after a
  recreation, also test a focused field the user scrolled off screen: the restored focus brings
  the field into view and undoes the saved scroll offset. To find out what a Compose
  `rememberSaveable` actually saved, give it a temporary `Saver` that logs in `save`: a value can
  be saved twice in one recreation, and the later save wins.
- **A Compose device test that shrinks the content with `Modifier.height` inside a theme's
  `Surface` gets the full screen**: `Surface` propagates min constraints and `height` obeys them.
  Use `requiredHeight`. `onRoot(useUnmergedTree = true).printToLog(tag)` shows the real bounds.
- **Theme/dark-mode check is a pixel read, not an impression**:
  `python3 -c "from PIL import Image; print(Image.open('shot.png').convert('RGB')
  .getpixel((X, Y)))"` against a known coordinate is the only reliable way to tell two
  screenshots apart when they differ by one color role, and it's what makes a *crop* at
  2x worth taking for something like a dark-on-dark status bar that's invisible at
  full-page scale.
- **Flipping night mode does not disturb the running screen**: `adb shell cmd uimode
  night yes` / `no` recreates the activity but keeps the back stack and any transient
  surface (an open dialog/sheet usually survives) — capture a state once, flip the mode,
  capture the other, instead of driving the app back to the same state twice. A request
  already in flight survives it too.
- **Planting local storage state before its UI exists** lets a storage-layer step verify
  on device without waiting for the screen that would normally set it. The concrete
  technique depends on the storage format (DataStore Preferences is an unchecksummed
  protobuf `map<string, Value>` that merges on repeated writes, so a single encoded entry
  can be *appended* to the file to set one key without disturbing the rest; a SQLite-backed
  store takes a direct `sqlite3`/`content` write instead) — record the concrete recipe
  once worked out for a given project in that project's own doc, since the encoding is
  file-format-specific. Whatever the mechanism, **force-stop the app first**, or the
  running process overwrites the file on its own next write. And note the quoting: `adb`
  flattens its arguments into one string that the *device's* shell re-parses, so inner
  single quotes get stripped and a `$VAR` expands device-side — use outer double quotes,
  no shell variables, and an absolute path (`run-as` does not leave you in the app's own
  data directory). **To plant a whole file (e.g. a synthesized legacy-format JSON fixture)
  rather than a single encoded value**, don't `adb push` it to `/sdcard` and then `run-as
  ... cp` it in — scoped storage blocks the app-UID process from reading an adb-pushed
  sdcard file even under `run-as`, failing with `cp: bad '/sdcard/...': Permission denied`.
  Pipe the local file through `adb shell`'s stdin instead, straight into the target path:
  `cat local.json | adb shell "run-as <pkg> sh -c 'cat > files/.../metadata.json'"` — no
  intermediate sdcard hop needed.
- **Picking a gallery image for an upload flow needs the file media-scanned first**, and
  a single-select system picker may still show a multi-select-style confirmation bar.
  `adb push`ing a file into `/sdcard/Pictures/` does not make it appear in a
  `GetContent()`-style picker on its own —
  `adb shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d
  file:///sdcard/Pictures/x.jpg` is what registers it with MediaStore. And depending on
  the picker's version, tapping a thumbnail may only *select* it — tapping an explicit
  **Done**/confirm control is what actually returns the `Uri` to the app. On an API 36
  `google_apis` AVD the photo picker's thumbnails have `content-desc` "Photo taken on …" and its
  confirm is "Done". Photos pushed in the same minute share that `content-desc`: push
  solid-colour JPEGs and tell the thumbnails apart by one `getpixel` each, which also makes
  "which image did the server store" a one-pixel check. `ACTION_IMAGE_CAPTURE` there opens `com.android.camera2`: tap
  `content-desc` "Shutter", then "Done"; the shot is the emulator's virtual scene.
- **Shortcutting a share/view-intent test with `am start -a android.intent.action.VIEW -d
  file:///...` commonly fails with `open failed: EACCES (Permission denied)`**, even when the
  URI points into the *target app's own* external files dir
  (`/sdcard/Android/data/<pkg>/files/`, world-readable, pushed there directly) — scoped storage
  blocks a `file://` URI delivered this way regardless of whose directory it names. Don't debug
  permissions or chase `MANAGE_EXTERNAL_STORAGE`; push the file to `/sdcard/Download/` instead,
  media-scan it (`MEDIA_SCANNER_SCAN_FILE`, as above), and drive the real system picker/share
  sheet to hand the app a proper `content://` grant. That route is also the more faithful test
  of the app's actual import/share-handling code path than a raw `file://` `Uri` would be.
  **Synthesizing the `content://` `Uri` itself instead (`am start -a VIEW -d
  content://com.android.externalstorage.documents/document/...`) fails too, even with
  `--grant-read-uri-permission`** — `SecurityException: UID 2000 does not have permission to
  content://...; you could obtain access using ACTION_OPEN_DOCUMENT or related APIs`. `adb shell
  am` runs as the `shell` UID, which never held a grant on that document to forward one. The real
  external-app handoff this is meant to simulate: launch a real file browser
  (`com.google.android.documentsui`'s standalone Files app, not the in-app SAF picker —
  `am start -n com.google.android.documentsui/com.android.documentsui.LauncherActivity`), tap a
  `.gpx` file, and Android's own "Open with" chooser lists the target app if its manifest
  registers a matching `<data android:mimeType=.../>` intent filter for `VIEW`/`SEND` — tap the
  app, then **Just once**, and it receives a real granted `Uri` exactly like a genuine external
  share would deliver.
- **Verifying an outgoing `FileProvider` share (own app hands out a `content://` URI via
  `ACTION_SEND`): a `SecurityException`/`FileUriExposedException` from `com.android.intentresolver`
  (or another system chooser package) in logcat right after the sheet opens is not proof the
  grant is broken.** The system chooser's own content-preview thumbnail loader
  (`ImageLoader`/similar, package `com.android.intentresolver`) tries to read the URI to render a
  preview *before* the user has picked a target, and that read is routinely denied — the grant is
  scoped to whichever app the user picks, not to the chooser UI process itself. Confirmed:
  `Permission Denial: opening provider ... from ProcessRecord{... com.android.intentresolver ...}
  that is not exported from UID <app>` appeared in logcat the moment a "Sharing image" chooser
  sheet opened (no thumbnail rendered, just a text-only header — the visible symptom), while the
  actual share to a real picked target (e.g. Messages) opened cleanly with zero exceptions once
  that target actually received the intent. Grep logcat for the exception with the *target app's*
  process name (or absence of any exception after tapping a specific chooser entry), not just
  "any SecurityException mentioning my provider" — a hit from the chooser package alone is cosmetic
  and doesn't mean the actual grant is broken.
- **Placing a home-screen widget.** `dumpsys appwidget | grep -i <app>` first confirms the
  provider registered. Then long-press empty home screen → "Widgets" → the app's entry. On the
  API 36 Pixel launcher, tap its preview, then the "Add <app> widget" button (`content-desc`).
  Older launchers (Samsung One UI, API 29) have no such button and a tap does nothing: drag it
  with `adb shell input draganddrop <cell center> <empty home cell> 2500`. Take both points from
  a dump. `dumpsys appwidget`'s `Widgets:` section lists the placed instance.
  On API < 31 each Glance render logs `Cannot set the rounded corner of views before Api 31`;
  counting those lines counts renders.
- **Forcing a WorkManager job**: `dumpsys jobscheduler` lists it by `#<WorkerClass>#` tag, in the
  `androidx.work.systemjobscheduler` namespace, so `cmd jobscheduler run -f` needs
  `-n androidx.work.systemjobscheduler <pkg> <id>` or it says "Could not find job". A forced
  *periodic* job still does not run early: WorkManager logs "executed before schedule" and
  re-enqueues it, and the first run comes a full period after enqueue. Don't wait it out; a
  one-time request of the same worker is the on-demand check.
- **A launcher icon lives in the app drawer, not necessarily the home screen** on
  launchers that only pin favorites to home — `adb shell input swipe 540 1800 540 600`
  (adjust to the device's resolution) pulls the drawer up. That swipe can silently no-op
  about as often as it works, with no error either way — screenshot after every attempt
  and retry rather than trusting a single call. `pm clear`/`force-stop` does not open or
  close the drawer; it's independent launcher state. If it keeps failing (four in a row on an
  API 37 Pixel launcher), check the icon's foreground on the splash screen instead when the
  splash uses the same `@mipmap` resource.
- **Themed (monochrome) icons on an API 36 Pixel launcher**: shell can't toggle them (the
  launcher's `grid_control` provider needs `BIND_WALLPAPER`). Open `am start -n
  com.google.android.apps.wallpaper/com.android.customization.picker.CustomizationPickerActivity`,
  tap "Home screen", scroll, tap "Themed icons". Only home-screen icons get tinted, not the app
  drawer: drag the icon to home (`input draganddrop <drawer icon> <empty cell> 2500`) to check it.

## Step 5b. TalkBack — driving and verifying without audio

A headless adb session can't hear TalkBack speak, so "does this announce correctly" needs a
different proof than listening. Find the service component first — there's no fixed name across
Android builds — then drive it, and verify via the accessibility tree rather than audio.

- **Finding the component name**: `settings get secure enabled_accessibility_services` returns
  `null` before anything's ever been enabled, so it can't be read off first. Use
  `adb shell dumpsys package <talkback-package> | grep -A20 "Service Resolver Table"` and look for
  the entry under `android.accessibilityservice.AccessibilityService` with categories
  `FEEDBACK_AUDIBLE`/`FEEDBACK_HAPTIC`/`FEEDBACK_SPOKEN` — that's the real TalkBack service, not
  the Select-to-Speak or Accessibility-Menu services the same package also registers.
- **Enabling/disabling**:
  `adb shell settings put secure enabled_accessibility_services <package>/<service>` then
  `settings put secure accessibility_enabled 1`. **To turn it back off, `settings put secure
  enabled_accessibility_services ""` fails with `Bad arguments`** — use `settings delete secure
  enabled_accessibility_services` instead, then `accessibility_enabled 0`.
- **A fresh enable can pop a system permission dialog** ("Allow \<Accessibility Suite app\> to send
  you notifications?") over whatever screen is on top, eating the next tap with no error — same
  class of hazard as a first-boot tutorial popup. Screenshot right after enabling before trusting
  a subsequent tap landed in the app.
- **Touch exploration changes what a plain `input tap` does.** With TalkBack on, a single tap
  performs an *explore* (sets accessibility focus, would speak it, does not activate). Two taps at
  the same coordinates roughly 150ms apart perform a real double-tap gesture and activate whatever
  has accessibility focus — reach for that instead of a single tap on any interactive element while
  TalkBack is enabled, or the tap silently only focuses instead of clicking/navigating.
- **`uiautomator dump` is the substitute for listening.** The accessibility node tree it reads is
  the same tree TalkBack itself consumes, so `content-desc`, `checkable`/`checked`, and node
  *merging* (one node covering a label + a control, vs. two separate nodes) in the dump are exactly
  what TalkBack would announce — a reliable proxy when there's no audio output to check against.
  Concretely: a toggle row built with `Modifier.toggleable(...)` on the row and `onCheckedChange =
  null` on the inner `Switch` collapses to a single `<node checkable="true" checked="..."
  clickable="true">` with the label/switch as non-focusable children underneath — confirm exactly
  that shape rather than trying to infer it from a screenshot.

## Step 5c. Before/after screenshots for a PR

A PR that changes something visible on screen carries before/after screenshots in its body
(user's rule, first in Wallosmobile, 2026-11-23).

1. **After** = the PR's build. **Before** = the base branch's build, from a separate worktree:
   `git worktree add --detach <dir> <base>`, build there (`./gradlew -p <dir> ...`), then
   `git worktree remove`. Don't `git checkout <base> -- <paths>` over the PR branch: files the PR
   added stay behind, and the "before" build fails or shows a mix. Same AVD, same data, same scroll
   position and screen state for both — otherwise the diff shows more than the change.
2. Put them side by side: `ffmpeg -i before.png -i after.png -filter_complex hstack pair.png`
   (no ImageMagick or Pillow needed).
3. `gh` can't attach images to a PR. Commit them to an orphan branch (e.g. `pr-assets`) under
   `pr-<n>/`, push, and embed
   `<img width="600" src="https://raw.githubusercontent.com/<owner>/<repo>/<sha>/pr-<n>/pair.png">`.
   Pin the commit sha, not the branch name. Edit the PR body with
   `gh api repos/<owner>/<repo>/pulls/<n> -X PATCH -F body=@file`: `gh pr edit` fails on a repo
   with Projects-classic (`GraphQL: Projects (classic) is being deprecated`).
   **Never delete that branch** — merged PRs' images point into it. If the branch doesn't exist yet, create it from a worktree so the working
   tree is untouched: `git worktree add --detach ../pr-assets && cd ../pr-assets && git
   checkout --orphan pr-assets && git rm -rf -q .`, then add the images, commit,
   `git push -u origin pr-assets`.
   If it already exists, work from the remote tip, not a local `pr-assets` branch (usually stale,
   so the push is rejected): `git fetch origin pr-assets && git worktree add --detach <dir>
   origin/pr-assets`, commit, `git push origin HEAD:pr-assets`.
4. In a public repo the screenshots are public too. Don't photograph a screen that shows more
   than the change needs (real emails, server URLs, tokens).

## Step 6. Write down what's new

If this session found a gotcha specific to *this* app (a screen's own field ordering, a
component that hides its placeholder from the dump, a particular error string), add it
to `docs/EMULATOR_TESTING.md`, following the template below. If it found something that
would apply to *any* Android/Compose app regardless of package — a new dump quirk, a new
launcher behavior, a new adb technique — sharpen this skill instead: edit this file
directly (it's a git checkout at `~/proj/grappim/agentic-grappim`), then commit and push it
to `master` there (`git pull --rebase` first, subject `emulator-testing: <what changed>`).
Don't add a project-specific fact here, and don't leave a generic technique stranded in
one project's doc where the next project won't find it.

## The project doc template

```markdown
# <Project> — Emulator testing

Project-specific facts for the `emulator-testing` skill. Generic adb/uiautomator
technique lives in the skill itself, not here — this file is only what's true about
*this* app.

## Device facts

- AVD: `<device kind, e.g. any 1080x2400 API 36 phone>`; the name on each machine is in `docs/machine.local.md`
- Package id(s): `<package-id>` (<flavor>), ...
- Activity: `<fully-qualified-activity-name>`
- Backend/local server, if any: `<how to reach it from the emulator, e.g. 10.0.2.2:port>`

## App-specific gotchas

<one bullet per discovered quirk — a screen whose fields grow during validation, a
component whose placeholder the dump can't see, an error string that misleads, a
storage-planting recipe with concrete keys/paths for this app's own format>
```
