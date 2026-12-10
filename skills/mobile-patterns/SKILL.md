---
name: mobile-patterns
description: A growing reference of confirmed, project-agnostic Kotlin/KMP mobile architecture facts and platform behaviors — not a procedure to run, a knowledge base to check before answering a coroutines/ViewModel/lifecycle/navigation/module-boundary/CI/testing question in any Android or Kotlin Multiplatform project, and to add to whenever an investigation in one project confirms something that generalizes. Check it when reasoning about coroutine exception handling, ViewModel state restoration, deep-link/back-stack design, feature-module coupling, testing a JSSE/TLS trust layer, or similar cross-cutting mobile-architecture questions.
disable-model-invocation: true
---

# mobile-patterns

Confirmed facts and reusable patterns that came out of investigating one project but hold
generally for Kotlin/KMP mobile apps. Each entry names the project/date it was confirmed in so a
claim can be traced back to its evidence rather than taken on faith.

Read the relevant entry before answering a question in its area. Add a new entry whenever a
project's own investigation turns up something project-agnostic — this is what `finalize` routes
that kind of finding to, per its own Step 3 routing table.

## Architecture

### Cross-feature module coupling is sometimes the deliberate design, not unenforced tech debt

Confirmed TaigaMobileNova, 2026-09-01, while assessing whether to port a `feature-*` module
isolation rule (Gradle-level: build fails if one feature module depends on another) from
HedvigInsurance. Hedvig's rule fits *its* architecture — `feature-*` modules there are independent
vertical slices, reachable cross-feature only through a small `feature-x-navigation` module holding
just the nav keys. Porting the same rule to TaigaMobileNova would have been wrong: its `feature/*`
modules are decomposed by *layer* (ui/domain/data/mapper/dto) within a business domain, and those
domains reference each other's models directly by design (an epic has user stories, a task has an
assignee from `users`, etc.) — grepping every `feature/*/*/build.gradle.kts` found pervasive,
intentional `projects.feature.*` coupling, not drift from an unstated rule.

**Takeaway:** before recommending a module-isolation rule seen in another codebase, check which
shape of "feature module" the target project actually has — an independent-vertical-slice
architecture and a layered-domain-decomposition architecture look superficially similar (both have
a `feature/` directory) but call for opposite answers to "should features depend on each other."

## Coroutines

### An unhandled root-coroutine exception (no `CoroutineExceptionHandler`) behaves differently per platform

Confirmed TaigaMobileNova, 2026-08-29, investigating whether `provideApplicationScope`-style
top-level scopes need a `CoroutineExceptionHandler`.

- **JVM/Desktop**: falls through to the thread's default uncaught-exception handler, which prints
  the stack trace to `stderr` and lets that one pool thread die; the pool replaces it. Truly silent
  in production — nobody is watching stderr on a shipped desktop app.
- **Android**: the OS installs a process-wide default `Thread.UncaughtExceptionHandler` at startup
  that logs a "FATAL EXCEPTION" and kills the process. If a crash-reporting SDK (Crashlytics,
  Bugsnag, etc.) is present, it chains onto that same handler — reports the exception as a
  **fatal** crash, then still kills the process. So on Android this is generally *not* silent: it's
  either a reported crash (SDK present) or a visible, unreported "app has stopped" (SDK absent),
  contrary to how some articles frame this as universally invisible.
- **iOS/Kotlin-Native**: an uncaught exception in a worker/coroutine similarly terminates the
  process by default.
- **`SupervisorJob` has no bearing on any of this** — it only stops sibling coroutines/the parent
  from being cancelled by a child's failure. It says nothing about logging or crashing; that's a
  separate axis (`CoroutineExceptionHandler`) entirely.

**Takeaway:** "add a `CoroutineExceptionHandler` to every top-level/application-scope coroutine
scope" is universally good advice, but *why* it matters differs by platform — on JVM it turns an
invisible failure into a visible, logged one; on Android/iOS it turns an app crash into a
contained, logged failure instead (or, with a crash SDK, into a *correctly attributed* one instead
of an ANR/generic native crash).

### `viewModelScope` (androidx.lifecycle, common to Android/iOS/JVM) is backed by a `SupervisorJob`

Confirmed by reading `androidx.lifecycle`'s own `commonMain` source
(`androidx/lifecycle/viewmodel/internal/CloseableCoroutineScope.kt`, 2.11.0): `CloseableCoroutineScope(coroutineContext
= dispatcher + SupervisorJob())`. Two independent `viewModelScope.launch {}` calls (e.g. two
unrelated loads fired from `init`) cannot cancel each other on failure — each fails
independently. This is a real, general fact about the platform, not an assumption to re-derive
per project when reasoning about whether concurrent `init`-launched coroutines are safe.

**Related correctness check, not platform-specific but easy to skip:** two concurrent coroutines
writing to the same `StateFlow` via `.update {}` are only safe from each other if they write
*disjoint* fields — `.update {}` is atomic per call, but says nothing about ordering between two
independent calls. If both write the same field, the last one to finish wins regardless of which
was launched first; that's a real race if the two writes aren't meant to agree. Confirmed
TaigaMobileNova, 2026-08-30, reasoning about whether concurrent independent `init` loads are a
production risk (they weren't, in that case — disjoint fields).

## ViewModel / Compose state restoration

### `SavedStateHandle`-backed restoration needs an explicit "already restored" gate, or `init` re-fetches over it

Candidate pattern flagged TaigaMobileNova, 2026-08-29 (not yet adopted there as of that date —
check the project's own docs for current status before assuming it's live). The problem: a
ViewModel that both (a) restores prior state from `SavedStateHandle`/a serialized blob and (b)
unconditionally kicks off a network/repo load from `init` will have that `init` load overwrite the
just-restored state the moment it resolves — restoration "worked" for a frame and then got
stomped.

The fix shape: wrap the saved-state read in a state holder that exposes whether it actually
restored something this instantiation (`isStateRestored: Boolean` or equivalent), and gate the
`init`-time load on it — skip the fetch when state was restored, run it normally on a fresh
instantiation. This is a general MVVM/Compose pattern, not specific to any one project's
architecture.

Two caveats that surfaced while assessing this for a KMP project, and are probably relevant
anywhere this pattern gets proposed:
- The pattern as usually described online assumes single-platform Android + Hilt
  (`@HiltViewModel constructor(savedStateHandle: SavedStateHandle)`). Check case by case whether
  `SavedStateHandle` (or its KMP equivalent) is actually usable the same way before presenting it
  as a drop-in recipe in a KMP or non-Hilt-DI project.
- `@Parcelize` is the natural serialization choice for the restored state class on Android, but
  doesn't play well with `kotlinx-collections-immutable` types (`ImmutableList`, etc.) out of the
  box. For a project already on kotlinx-serialization, `@Serializable` + a JSON blob in the saved
  state is the more portable alternative.

## Navigation (Navigation 3 / synthetic back stacks)

Three related patterns from reading HedvigInsurance's real Navigation 3 implementation
(`agentic-grappim/investigations/reference-app-scouting.md`, 2026-09-01, since deleted once its
findings landed here and in the two projects' own docs). None was implemented anywhere yet as of
that date — TaigaMobileNova's and WallosMobile's `Navigator`s both have only a single `goBack()`
pop primitive and no deep-link handling, so there was nothing to verify by running code. Recorded
here so a session adding deep links to a hand-rolled Nav3-style backstack doesn't have to
re-discover the shape from scratch.

### Marker interfaces on a nav key for cross-cutting shell concerns

Instead of a shell-level `when (key) { ... }` or a single boolean field bolted onto every
destination key, give each cross-cutting concern (is this a tab root? does this key need a
synthetic parent stack when reached via deep link? should a push notification be suppressed while
it's shown?) its own small marker interface that a key opts into; the shell does `key is
ThatInterface` checks without importing anything from the owning feature module. A key can
implement several. **Only pays off once the shell needs to ask "does this screen do X" for more
than one X** — a single existing need (e.g. "is this a top-level tab root") is better served by a
plain `Set<NavKey>`/boolean field; reaching for marker interfaces before a second concern exists is
premature abstraction.

### Reserve a deep-link-aware "up" for the top-app-bar back arrow only

If a back-stack system has (or grows) two different pop operations — a plain temporal pop, and a
"smarter" one that can rebuild a synthetic parent stack for a screen reached via deep link — the
smarter one must be wired *only* to the top app bar's system-back-affordance arrow. Every
"done"/"close"/"continue" button, success screen, or programmatic pop after an in-app action should
use the plain pop instead. Mixing them makes a button's behavior depend on how the screen was
*reached*, which is surprising and can diverge from predictive/system back. This is a naming/usage
discipline, not a mechanism — the footgun only exists once a codebase has two pop operations with
different semantics, so it's irrelevant until deep links (or another synthetic-stack feature) are
added.

### Deep-link matcher aggregation + a single pending-deep-link slot for the logged-out case

Three separable ideas for wiring up deep links in a modular app: (1) each feature contributes its
own URL-matching patterns into one app-wide aggregated matcher, instead of a central registry
hardcoding every feature's patterns; (2) a deep link arriving before auth state has resolved is
held as **at most one** pending target and landed after login, rather than dropped or raced against
the login flow; (3) a synthetic-parent-stack marker (see above) on the target key supplies a
sensible "up" destination so a deep-linked screen doesn't strand the user with nowhere logical to
navigate up into. The logged-out-queueing behavior (2) is the part most likely to be gotten wrong
on a first attempt — a naive implementation either drops the link or crashes navigating before the
graph is ready.

### A singleton top-level nav key defeats real Nav3's per-entry ViewModelStore disposal — "reset to X" doesn't actually reset X's ViewModel

Confirmed TaigaMobileNova, 2026-09-09, investigating "Dashboard still shows the old
account's data until a manual refresh" after logout → login as a different account,
inside one continuous process (a fresh process always looked fine, which is what made
this easy to miss — see the caution below).

Real `androidx.navigation3` (`navigation3-runtime` + `lifecycle-viewmodel-navigation3`)
only disposes a `NavEntry`'s `ViewModelStore` when `NavEntryDecorator.onPop` fires for
that entry's `contentKey`, and `onPop` only fires when the entry's key structurally
*disappears* from the backstack list the decorator is tracking (traced directly in the
`navigation3-runtime:1.1.1`/`lifecycle-viewmodel-navigation3:2.11.0` sources —
`DecoratedNavEntries.kt`'s `PrepareBackStack`/`decorateEntry` diff `entries.toList()` via
`remember`/`DisposableEffect` keys, both of which compare by `equals()`). If a
top-level/tab-root nav key is a payload-less singleton (`data object` in Kotlin — exactly
one instance ever exists), then any "reset this section to its root" operation that
writes that same singleton back into the backstack (`stack[0] = key`, or any equivalent
"replace the current entry" primitive) is **structurally a no-op**: the list content
before and after is `equals()`-identical, so `remember`'s cached value never
recomputes, the disposal-tracking `DisposableEffect` never re-keys, `onPop` never fires,
and the `ViewModelStore` — and therefore any `koinViewModel()`/`viewModel()` resolved
against it — silently survives forever. A "logout" or "switch account" flow that relies
on this kind of reset to also reset per-screen ViewModel state does not actually do so;
the screen just keeps showing whichever account's data loaded it first, until something
else (a manual pull-to-refresh) explicitly re-triggers the fetch on that same surviving
instance.

**This only affects payload-less top-level keys.** A key carrying a real payload (e.g.
`ProjectSelectorNavDestination(isFromLogin: Boolean)`) generally differs in value across
navigations, so writing a new-valued instance back *does* register as a structural
change and disposal works normally — the bug is specific to the "just a marker,
`data object`" shape that top-level/tab-root destinations very commonly take.

**Fix that doesn't touch the navigation library**: force a full Compose-level teardown
of the whole nav tree instead of relying on Nav3's per-entry pop detection. Wrap the nav
host's composition root (everything downstream of wherever the backstack/`Navigator`
state is created) in `key(sessionGeneration) { ... }`, where `sessionGeneration` is a
`rememberSaveable`-held counter bumped once per logout. A `key()` value change discards
the entire previous composition subtree — every `remember`d `ViewModelStoreProvider`
inside every section's decorator, every `rememberSaveable`/`rememberSerializable`-backed
backstack — and rebuilds it from scratch, which isn't defeated by singleton-key equality
the way Nav3's own pop detection is. Use `rememberSaveable`, not plain `remember`, for
the counter — otherwise a process death mid-session (counter > 0) restores against a
different composite key than what the backstack was actually saved under, silently
losing the deeper backstack on relaunch.

**If you own the navigation layer instead of just consuming it** (confirmed fixed this
way in `grappim-kit-navigation`, 2026-09-09): scope the `key()` to just the nav-entry
decoration step, not the whole screen, and bump the counter only from the specific
operation that's documented to mean "forget everything" (e.g. a `resetTo`/`clearAndReset`
primitive) — not from every navigation call. This fixes the same disposal problem with a
much smaller blast radius: ordinary tab switches and back navigation never discard
anything, only the explicit "start fresh" op does. Before touching the library itself,
trace which of its functions your bug's actual repro goes through — a report that
implicates "every function that writes into a backstack slot" can be broader than the
real bug: in this case a sibling function with the identical "write same singleton into a
slot" mechanism (a plain tab-switch) turned out to be the library's *intended* behavior
(switching tabs is supposed to preserve the tab you left), not part of the leak, and
didn't need touching at all.

**Removing the app-level workaround once a library-level fix ships is not a pure deletion**
(confirmed TaigaMobileNova, 2026-09-09, swapping onto the `grappim-kit-navigation` fix above):
`key(sessionGeneration)`'s full-subtree teardown doesn't just free `ViewModelStore`s, it also
recreates the `Navigator`/backstack state from scratch — which re-seeds it to whatever key it's
initialized with. If the explicit "navigate to the reset destination" call was deleted when the
workaround was introduced (on the reasoning that the teardown-and-reseed already lands there),
deleting only the `key()` wrap and counter leaves nothing to perform that navigation anymore.
Before removing a `key()`-based teardown workaround, grep for what the pre-workaround code did
explicitly at that same trigger and confirm it's either still present or gets restored alongside
the removal — don't assume the wrap's only job was the one bug it was named for.

**Verification trap to avoid**: force-stopping/killing the app process between two test
logins gives every top-level screen a genuinely fresh `ViewModelStore` regardless of
whether this bug is present — a fresh process never had a chance to create the stale
instance in the first place. A GUI check that does this can pass for the wrong reason
and hide the bug entirely; the only way to actually exercise it is two logins inside one
continuous process, with no process restart in between.

## Compose Multiplatform

### A scope-builder's `item()`-style registration call is often not itself `@Composable` — only its lambda parameters are

Confirmed grappim-kit, 2026-09-12, porting a `NavigationSuiteScaffold`-based widget (Material3
adaptive navigation suite) between two apps. Hoisting a `@Composable` call (e.g. a string
resolution helper) into a plain `val` inside a `forEach { destination -> ... }` loop, then reading
that `val` from inside `NavigationSuiteScope.item(icon = { ... }, label = { ... })`'s call-site
argument list, failed one target (`compileKotlinIosArm64`, Kotlin/Native) with "`@Composable`
invocations can only happen from the context of a `@Composable` function" — even though the
surrounding `navigationSuiteItems = { ... }` lambda is itself typed `@Composable`. The cause:
`NavigationSuiteScope.item(...)` (like `LazyListScope.item {}`, `LazyListScope.items {}`, and
similar scope-builder DSLs) is a plain function, not `@Composable` — only its `icon`/`label`/
`content`-shaped lambda *parameters* carry the `@Composable` annotation. A composable call has to
happen inside one of those lambda parameters, not in a statement that merely precedes the call to
the registration function, even when that statement sits lexically inside a composable-typed outer
lambda. Fix: call the `@Composable` helper separately inside each lambda parameter that needs its
result, rather than sharing one hoisted value across them.

### A green `jvmTest` doesn't prove `commonMain` compiles everywhere

Confirmed TaigaMobileNova, 2026-11-14. `StringBuilder.replace(start, end, str)` in `commonMain`
compiled and passed `jvmTest`, because the JVM compilation resolves `java.lang.StringBuilder`'s
members. `compileKotlinIosArm64` rejected it (the common overload is `replace(Regex, …)`; use
`setRange`). Any new `commonMain` code that touches stdlib/JDK-looking APIs needs one Native
compile, e.g. `:module:compileKotlinIosArm64`, before calling it done.

## CI / Android Gradle Plugin

### AndroidX Macrobenchmark's structured JSON output beats a hand-rolled Perfetto capture for CI regression tracking

Flagged TaigaMobileNova, 2026-08-29, not yet proven end-to-end as of that date (check the
project's own docs before citing this as confirmed — it was still an open prototype question).
The idea: a `MacrobenchmarkRule` with `StartupTimingMetric`/`FrameTimingMetric` captures a
Perfetto trace under the hood automatically and emits a structured `*-benchmarkData.json` result
per run — a much better artifact to diff run-over-run for a CI regression signal than a by-hand
`adb shell perfetto` capture plus a Python `trace_processor` analysis script. If a project already
depends on AndroidX Macrobenchmark for Baseline Profile generation, this is largely wiring up
infra it already has rather than a new dependency.

### A custom static-analysis rule can enforce a "we picked X over Y" convention that's currently only prose

Flagged TaigaMobileNova, 2026-09-01, from reading HedvigInsurance's `Material2Detector` (a custom
Android Lint `Detector`) — not built or verified in any grappim project as of that date. The
general shape, independent of Lint vs. Detekt: resolve each call/reference expression to its
declaring package/class (not text matching, so it survives renames and import aliasing) and flag
it if it matches a banned one, with a `StringOption`-style allow-list for the rare
still-needed exception instead of a blanket ban. Reach for this once a project has a CLAUDE.md-only
convention ("use `ImmutableList`, not `List`, in state classes"; "Ktor only, no second HTTP client")
that review keeps failing to catch — Detekt supports the same shape (a custom `Rule` visiting the
PSI/AST via a `RuleSet` provider). **Check for live drift before writing one**: on 2026-09-01,
TaigaMobileNova's own `ImmutableList` convention (the motivating example) had zero violations across
~50 state classes — a real static-analysis rule for a convention already fully held by every author
by hand isn't worth its setup cost; the pattern is for a convention that's actually getting
violated, not a hypothetical one.

### A large KMP multi-target build can OOM the Gradle/Kotlin daemon mid-migration — stop and retry with fewer workers, don't debug the code first

Flagged from a Claude Code usage-insights report covering 2026-08-30 to 2026-09-11's
`grappim-kit` migration sessions (surfaced independently more than once across that
window; the report didn't pin it to one specific project). A full gate run across
JVM/Android/iOS/desktop targets in one session spins up multiple Gradle/Kotlin daemons at
once, and a large multiplatform module swap can exhaust available memory this way — the
build fails with an OOM from the daemon process itself, not from the code under test, and
reads misleadingly like a real compile or test failure since the error surfaces attached
to whichever task happened to be running. `./gradlew --stop` (kill the stuck daemons),
then retry the same task with `--max-workers=2` (or the project's own documented
lower-than-default CI worker count, if it has one) resolved it every time this was hit.
Check for an OOM/`GC overhead limit exceeded` line in the daemon's own output before
spending time on the module change that happened to be running when it died.

### R8 can emit different dex from identical inputs, which breaks F-Droid's reproducible build

Confirmed WallosMobile, 2026-12-09 (#177). R8 9.5.29 (bundled with AGP 9.5.3) flipped one
optimized method's parameter type (`Continuation` vs `ContinuationImpl`) between runs on the same
tree, machine and JDK. Rerunning `minify<Variant>WithR8 --rerun` alone did it 1 time in 8.
F-Droid's rebuild and the GitHub release landed on different outcomes, and F-Droid reported
`classes*.dex` and `baseline.prof` as differing (the profile follows the dex). Pinning
`com.android.tools:r8:<newer>` on the root `buildscript` classpath, ahead of AGP's bundled copy,
gave 30 of 30 identical runs.

**Diagnosis that settles it in minutes:**
- The failed APK is in the job's artifacts:
  `https://gitlab.com/api/v4/projects/fdroid%2Fcheckupdates-bot-fdroiddata/jobs/<id>/artifacts`
  (`tmp/<appid>_<code>.apk`).
- `dexdump -d` both APKs and diff them, ignoring the `r8-map-id-…` source-file lines. What's left
  is the real difference.
- The `~~R8{…}` marker string in `classes.dex` names the R8 version, and its `pg-map-id` fingerprints
  the output. Comparing `pg-map-id` across N `--rerun`s tests determinism without unpacking an APK.
- "Clean caches and rebuild", F-Droid's usual advice, is the hypothesis to test, not the fix. Here
  the build cache and JDK were irrelevant.
- Because the flip is random, catching it needs repeated runs, not one comparison. Ten runs catch
  a 1-in-8 flip about three times in four.

## Testing

### A real self-signed HTTPS server (no Docker) proves a custom `X509TrustManager` survives an actual JSSE handshake

Confirmed TaigaMobileNova, 2026-09-11, verifying a `grappim-kit-domain` swap that changed what a
`CompositeTrustManager.checkServerTrusted` throw site throws (a portable commonMain `Exception`
now, wrapped in `java.security.cert.CertificateException` so JSSE's handshake code still catches
it — see `grappim-kit/CONSUMING.md`'s `domain` section for the full writeup). A unit test that
hand-builds the exception chain (`SSLHandshakeException().apply { initCause(...) }`) only proves
the app's own mapping logic, not that the JDK's TLS internals actually accept the throw — the
exact thing that changed. A plain JVM test can prove the real path with no Docker/emulator:
shell out to `keytool -genkeypair` (via `System.getProperty("java.home") + "/bin/keytool"`, not
relying on `PATH`) into a `File.createTempFile(...)`-named path that's been `.delete()`d first
(`keytool` refuses to write into a pre-existing *empty* file — "Keystore file exists, but is
empty" — `createTempFile` always creates one), load it into a `KeyManagerFactory`/`SSLContext`,
serve it from `com.sun.net.httpserver.HttpsServer` on `127.0.0.1:0`, then drive the app's actual
HTTP client engine against it. Applicable anywhere a custom `X509TrustManager`/trust-pinning
layer exists (wallosmobile has the same `CompositeTrustManager` shape) — this is the pattern to
reach for before trusting a hand-built exception chain proves a JSSE-facing behavior change.
