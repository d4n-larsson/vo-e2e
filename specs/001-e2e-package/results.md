# Results: End-to-end tests for vo web services

**Spec**: [spec.md](spec.md) | **Date**: 2026-12-10 | **Toolchain**: vo 0.20.0

`src/server.vo` is 227 lines, 168 of them code. It contains:
- `Server`, `Answer`
- `with_app`, `with_app_workers`, `session`
- `get`, `post`, `put`, `patch`, `delete`, `call`, `call_with`

`tests/e2e.py` has 15 groups and 24 cases, and all pass in full and with `--quick` against
`volang/build/vo` 0.20.0.

| Criterion | Result |
|---|---|
| SC-001 | `init_web`: a `vo init web` project's four route tests, rewritten over HTTP in `src/app.vo`, pass. None has a `match`. Each is at most two lines longer than its `handle_request` version; the only addition is the `with_app(...)` line and its closing `}), ok());`, which replace `let items = memory();`. A `fresh()` setup (3 lines) is added once. |
| SC-002 | `failing`: a scenario whose `expect_eq` fails is reported with both values, and the next test passes. After `vo test` exits, no process has the project as its directory, and the scenario's port can be listened on again. |
| SC-003 | `pairs`: 40 of 40 runs pass, two `vo test` at once. |
| SC-004 | 168 lines of code (227 with comments), under the 200 asked for. |
| SC-005 | A test that starts a server, sends one request and stops: median 3 ms over 20 runs, at most 4 ms. |

Also measured:
- **Workers:** four `/slow` (300 ms) requests through `concurrent_map` take 1219 ms with one worker
  and 311 ms with four.
- **Timeout:** a request to a route that takes 11 s comes back after 10 s with status 0 and "timed
  out", and the test goes on.
- **Sign-in:** a `std.security` browser sign-in works over real HTTP. The form post answers 303 with
  `__Host-session`. `/me` is 200 with that cookie, and 401 through `session(s)`.

Deviations from the plan:
- **Test-first was not followed for T004/T005.** The module was written, from the prototype, before
  the `basic`, `paths` and `json` groups. The groups exercise it over real HTTP, so they are not
  vacuous, but they never failed first.
- **Under `vo test` the app sees the test's clock.** Found while writing the `workers` group: the
  server is a fork of the test, so `time.sleep` in the app returns at once and `now_ms()` is the
  test's. The sample's `/slow` and `/sleep` therefore run `process.run("sleep", ...)` (the effect set
  `Sleeps`), and the README says what the app sees.
- **Serving errors are reported after the scenario.** There is no readiness signal, so the scenario
  runs before a serving error can be seen. FR-002 was amended. `setup` errors are still found before
  serving, by the up-front call.
- **The browser sign-in** needs `Sec-Fetch-Site: same-origin` and the form content type on the post,
  as a browser on the app's own page sends them. The README says so.
- **The README's "Use it" test** is written for a `vo init web` project, not the sample app. The
  `readme` group runs that exact block in a fresh `vo init web` project.
- **The timeout group's last check** expects 200: once the worker is through with `/sleep`, the next
  request is answered. That is "the test goes on".
- **`delete` takes a body**, as `post` does: `delete(s, path, body)`.

Not done:
- The repository is not on GitHub, and no tag exists, so `vo package ... https://github.com/d4n-larsson/vo-e2e#src`
  does not work yet. The tests pin the package from the local `src/`.
- Not run under qemu.
