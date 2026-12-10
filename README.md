# agentic-grappim

Shared Claude Code skills and agents for grappim projects.

## How it's wired

A skill lives in this repo; a machine opts in by symlinking it from either
`~/.claude/skills/` (every project on that machine sees it) or a given project's own
`.claude/skills/` (only that project does). Claude Code follows either symlink and reads
`SKILL.md` from the target, so a `git pull` here updates everywhere it's linked, no
matter which style a given machine uses. This repo doesn't mandate one — different
machines running it may wire it differently; pick whichever fits and stay consistent on
that machine.

A project-scoped link is **relative**, so it resolves on any machine where the repos are
siblings and can be committed to the project:

```
<project>/.claude/skills/finalize -> ../../../agentic-grappim/skills/finalize
```

A user-account link is machine-local (typically absolute) and isn't committed anywhere.

## Setup (new machine / fresh clone)

```bash
git clone https://github.com/Grigoriym/agentic-grappim.git ~/proj/grappim/agentic-grappim

# agents are still per account — there is no per-project agents symlink convention yet
mkdir -p ~/.claude/agents
ln -s ~/proj/grappim/agentic-grappim/agents/koin-expert.md ~/.claude/agents/koin-expert.md
```

Then, either every project on the machine:

```bash
mkdir -p ~/.claude/skills
for s in bro finalize investigate-issue masvs-review update-gradle-wrapper emulator-testing android-baseline-profile kover-coverage-sweep compose-stability-audit mobile-patterns adversarial-review grappim-kit-swap esp32-flash-verify enclosure-preprint-review; do
  ln -s ~/proj/grappim/agentic-grappim/skills/$s ~/.claude/skills/$s
done
```

or just the projects that want them:

```bash
cd ~/proj/grappim/<project>
mkdir -p .claude/skills
for s in bro finalize investigate-issue masvs-review update-gradle-wrapper emulator-testing android-baseline-profile kover-coverage-sweep compose-stability-audit mobile-patterns adversarial-review grappim-kit-swap esp32-flash-verify enclosure-preprint-review; do
  ln -s ../../../agentic-grappim/skills/$s .claude/skills/$s
done
```

**Never copy this repo into a project.** A stale copy still resolves, so its skills keep
working while silently serving old content — the same failure mode as a duplicated
agent. Link, don't vendor.

## Machine-local facts

A project can be worked on from more than one machine. Its committed docs say what it needs:
which services, ports, credentials of a local test instance, which kind of emulator. Facts
true on one machine only stay out of git: folder paths, AVD names, container names, where the
real service runs, the exact reset commands. They go in `docs/machine.local.md`, and the
project's `.gitignore` has `*.local.md`. A committed doc points to that file and does not
repeat it. On a new machine, a missing file means the setup is not done there yet: build it
to the committed contract, then write the file.

## Contents

### `skills/`

| Skill | Description |
|-------|-------------|
| `bro` | Restates the previous message in plain language — no jargon, no preamble, shorter |
| `finalize` | End-of-session wrap-up — captures what was learned into the project's `CLAUDE.md`, its docs and memory; a lesson that isn't project-specific is edited straight into the skill here, then committed and pushed |
| `masvs-review` | Reviews a mobile app against OWASP MASVS v2 from source and maintains the project's security register in `docs/security/masvs.md` — deliberate deviations get recorded once, with their bounds, instead of being re-flagged every run |
| `investigate-issue` | Investigation-first process for bug reports — evidence-based root cause, an investigation doc in `docs/issues/`, options with tradeoffs, then a stop for the user's decision before any code |
| `update-gradle-wrapper` | Updates the Gradle wrapper to a given version, fetching the SHA-256 checksum from Gradle's distribution server |
| `emulator-testing` | Generic adb/`uiautomator` technique for verifying a change on a real Android emulator — screenshots, coordinate scaling, process-death testing — kept package-name-agnostic, with each project's own package id, AVD name and app-specific gotchas maintained in that project's `docs/EMULATOR_TESTING.md` |
| `android-baseline-profile` | Sets up (or diagnoses) an Android Baseline Profile / Macrobenchmark module to remove JIT warm-up jank on cold navigation — the `com.android.test` producer module, `BaselineProfileRule` journeys, and the easy-to-miss "generated but never applied" `profileinstaller` gap |
| `kover-coverage-sweep` | Ranks a Kover-instrumented Kotlin/KMP project's packages by missed branches/lines, reads the XML report without falling for its denominator-noise traps, and recognizes the recurring shapes that mean a residual isn't worth a test (generated code, Composable-blocked branches, an unreachable elvis arm, a no-op-backend lambda) |
| `compose-stability-audit` | Wires up and runs the Compose Compiler's own stability reports, and triages unstable classes/composable parameters — including the common multi-module cause where a domain type reads as `Unstable` everywhere simply because its module never applies the Compose compiler plugin |
| `mobile-patterns` | A growing reference of confirmed, project-agnostic Kotlin/KMP mobile architecture facts and platform behaviors (coroutine exception handling per platform, ViewModel state-restoration patterns, CI tooling, testing a JSSE/TLS trust layer) — not a procedure, a knowledge base to check and add to |
| `adversarial-review` | Spawns a fresh, context-free subagent to adversarially review the current diff for correctness and simplicity, write up the assumptions/design decisions it infers from the code, and publish both as an Artifact — a second opinion unpolluted by the session that wrote the change |
| `grappim-kit-swap` | Swaps a consuming app's local module for a published `grappim-kit-<module>` Maven Central artifact — diffs per-platform sources against the source app's current HEAD, updates the version catalog, runs the full gate suite, verifies on an emulator when the module has runtime behavior, then updates `CONSUMING.md` and opens a PR |
| `esp32-flash-verify` | Flashes an ESP-IDF project and proves the board is running the new build before any on-device check is trusted: right port and board (MAC via `esptool chip-id`), a flash that really ended in `Done`, a TTY-less serial capture, and the boot log's build hash; plus the traps that made a device check "pass" against old firmware |
| `enclosure-preprint-review` | Item-by-item review of a 3D-printed enclosure model before it's ordered, for what a clash check can't see: measured screws against pilot size and depth, plastic round holes, gaps between mating parts with screw-hole play, hooks, guessed dimensions, openings against the real functional area (display test patterns), tool access, supports; and which checks to turn into model asserts |

### `agents/`

| Agent | Description |
|-------|-------------|
| `koin-expert` | Koin DI expert for TaigaMobileNova KMP — diagnoses `NoBeanDefinitionException`, broken expect/actual `@Configuration`, missing module wiring, and `KoinGraphTest` failures |

### `agent-qa/` (in progress)

On-device QA runs driven by headless `claude -p` sessions. A **planner** turns a git range into
a checklist, an **executor** drives the emulator through it, and a runner decides pass/fail from
deterministic checks (backend API, logcat, app storage). Each app repo supplies its own build,
test backend, seed data, scenarios and checks. Not a skill yet: there's no runner.
**Start with `agent-qa/DESIGN.md`.** Its *Trial 1* section (2026-11-23, TaigaMobileNova) overrides
the older sections where they disagree, and its *Plan* table names the next task.

## Adding a skill

1. Create `skills/<name>/SKILL.md` with `name` and `description` frontmatter. Long
   reference material goes in `skills/<name>/references/`, not in `SKILL.md`.
   Add **`disable-model-invocation: true`** — every skill here is manual-only, invoked
   as `/<name>` and never auto-triggered. It also keeps the description out of context
   in every unrelated session.
2. Link it in, either style (see "How it's wired"): `ln -s
   ~/proj/grappim/agentic-grappim/skills/<name> ~/.claude/skills/<name>`
3. Add a row to the table above, and commit.

**If a skill needs project-specific facts to be useful** (package ids, screen names,
server addresses, an AVD name), keep the skill itself generic and have it read/maintain
a project-local doc for those facts (`docs/security/masvs.md`, `docs/EMULATOR_TESTING.md`)
rather than baking one project's specifics into the skill or duplicating the skill's
generic technique into every project's own doc. `masvs-review` and `emulator-testing`
are the two skills built this way — copy their Step 0 ("read the project doc first, create
it from a template if absent") rather than reinventing the split.

A skill must be a folder containing `SKILL.md`. A loose `.md` file in `skills/` will
not be picked up.

## How a session improves a skill

The `finalize` skill edits this repo **directly**, from whichever project it runs in —
that is the point of it. A lesson that isn't specific to one project belongs in the
skill, not in a queue of documents waiting to be applied.

What keeps that safe is git, not a gate: the session that makes an edit **commits and
pushes it straight to `master`** (`git pull --rebase` first, one commit per skill, subject
`<skill>: <what changed>`), and its report names the file and commit. Nothing is left
uncommitted for later; a working-tree edit goes unreviewed and collects other sessions'
changes. Review after the fact:

```bash
cd ~/proj/grappim/agentic-grappim && git log -p
```

Drop what you disagree with using `git revert <sha>`. A shared edit is supposed to
be rare — one occurrence in one project is that project's knowledge and belongs in its
`CLAUDE.md`.

## Third-party content

The repo is Apache-2.0, with one exception worth knowing before you copy anything out of it:

| File | Contains | Licence |
|---|---|---|
| `skills/masvs-review/references/masvs-controls.md` | the 24 MASVS v2 control statements, quoted verbatim | © OWASP Foundation, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

The commentary around those quotes is ours. Nothing here is derived from any third-party
skill collection — the control text comes from OWASP's own `OWASP_MASVS.yaml`, and the
MASTG test mapping is read live from the OWASP repo rather than copied.

## Plugins

Unlike skills (symlinked in), a plugin is installed through Claude Code's own
plugin/marketplace mechanism, because a plugin can bundle a hook — something a bare
skill cannot declaratively wire up. This repo doubles as its own local marketplace via
`.claude-plugin/marketplace.json` at the root, with plugin folders under `plugins/`.

### Install (local, no GitHub push required)

```
/plugin marketplace add ~/proj/grappim/agentic-grappim
/plugin install ollama-relay@agentic-grappim
```

A `git pull` here updates the marketplace entry; re-run `/plugin install` to pick up
changes on a given machine.

### How to test a new plugin safely, before trusting it

`ollama-relay` ships in **shadow mode** — its hook never blocks anything until you
explicitly set `OLLAMA_RELAY_ENFORCE=1` in your shell before starting `claude`. Before
flipping that switch:

1. Install it, then use Claude normally for a while with `OLLAMA_RELAY_ENFORCE` unset.
2. Review the plugin's `hook.log` (under its `CLAUDE_PLUGIN_DATA` directory) to see
   what it *would* have blocked, and whether the line-count threshold
   (`OLLAMA_RELAY_MIN_LINES`, default 350) feels right for your files.
3. Run `plugins/ollama-relay/bin/bench.sh` directly from a terminal against a couple of
   real files to compare your locally pulled models before picking a default via
   `OLLAMA_RELAY_MODEL`.
4. Only then set `OLLAMA_RELAY_ENFORCE=1` and watch a few real denials get redirected
   to `/ollama-relay:bulk-read` before relying on it unattended.

To enforce per project rather than per shell, put `"env": {"OLLAMA_RELAY_ENFORCE": "1"}` in
that project's gitignored `.claude/settings.local.json`, not the committed
`.claude/settings.json`: the flag only means anything on a machine with the plugin
installed. As of 2026-11-14 that's the four grappim apps and `grappim-watcher`.

### `plugins/`

| Plugin | Description |
|--------|-------------|
| `ollama-relay` | Delegates bulk multi-file reads to a local Ollama model over HTTP — shadow-mode by default, fails open if Ollama is unreachable, and refuses (rather than silently truncating) any request that would exceed its tested-safe `num_ctx` ceiling |

### Adding a plugin

1. Create `plugins/<name>/.claude-plugin/plugin.json` with `name` and `description`.
   Add `hooks/`, `bin/`, `skills/` at the plugin's root, never inside `.claude-plugin/`.
2. Add an entry to `.claude-plugin/marketplace.json`'s `plugins` array.
3. Install locally with `/plugin marketplace add <path-to-this-repo>` then
   `/plugin install <name>@agentic-grappim` and verify behavior before enabling
   anything destructive/blocking by default — see "How to test a new plugin safely."
4. Add a row to the table above, and commit.

## Projects using these skills

| Project | Path |
|---------|------|
| MealieMobile | `../MealieMobile/` |
| TaigaMobileNova | `../TaigaMobileNova/` |
| HateItOrRateIt | `../HateItOrRateIt/` |
| WallosMobile | `../wallosmobile/` |
| Wayprint | `../wayprint/` |

Listed for reference only — no wiring lives in these projects.
