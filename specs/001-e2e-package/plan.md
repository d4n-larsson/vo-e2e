# Implementation Plan: End-to-end tests for vo web services

**Branch**: `001-e2e-package` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

## Summary

The package is one module of vo, `src/server.vo`, which needs vo 0.20.0 or later.

`with_app_workers` does the following:
1. Runs `setup` once, to return its `err` before anything else.
2. Opens `tcp.listen("0")`.
3. Starts a `std.workers` worker that runs `web.serve_app(tcp.serve_address(l), workers, setup, app)`.
   A serving error is emitted on the worker's link.
4. Runs the scenario with a `Server`.
5. Stops the worker and closes the listener.
6. Returns `ok()`, or the serving error if one arrived.

`with_app` is `with_app_workers` with one worker.

The request functions are one function, `call_with`, under several names. It:
- adds `Content-Type: application/json` to a body and the `Cookie` header from the server's jar
- sends with `http.send` and a 10 s limit
- folds the result into an `Answer`
- updates the jar from `Set-Cookie`

Cleanup after a failed `expect` is `vo test`'s own: it ends the test's workers and closes its
listeners.

The tests follow `vo-postgres`: `tests/e2e.py` writes small projects that pin the package from this
checkout and runs `vo test` on them with the `vo` named by `VO`.

A prototype written while planning (2026-12-10) confirmed the risky parts on 0.20.0:
- the scoped grants in a package
- `expect` inside the scenario literal
- a failing scenario reported with its values and leaving nothing behind
- record and replay (see the spec's Edge Cases)

## Design decisions

- **Records.**
  - `Server { base: str; port: int; cookies: map[str, str]; }`. `cookies` is the client's jar.
    Records and maps are shared references in vo, so `set s.cookies[name] = value` inside a request
    function is seen by the scenario's later requests.
  - `Answer { status: int; headers: list[http.Header]; body: str; error: str; }`.
  - `session(s)` is `new Server { base: s.base, port: s.port, cookies: new map[str, str] }`.
- **Signatures.**
  - `with_app_workers[C, E: effects, F: effects, G: effects](setup: fn() -> result[C] uses F,
    app: web.App[C, uses E], workers: int, scenario: fn(Server) uses G) -> result[void]
    uses serve("0"), E, F, G`
  - `call_with(s: Server, method: str, path: str, headers: list[http.Header], body: str) -> Answer
    uses net("localhost")`
  - `call`, `get`, `post`, `put`, `patch` and `delete` pass `new list[http.Header]` and fill in the
    method.
- **The setup check.** `setup()` is called once in the test before serving. On `err(e)`,
  `with_app_workers` returns `err("setup failed: " + e)`, and nothing has been started. Each worker
  calls `setup` again, as `serve_app` always does. The README says that setup runs once more than the
  worker count.
- **Serving errors.** The worker body matches `serve_app`. On `err(e)` it emits `e` on its link (the
  worker's `Out` is `str`). After the scenario, `workers.receive(w, Wait.at_most(0))`. If a message
  arrived, the result is `err("serving failed: " + e)`. The scenario's requests then failed with
  status 0, so the test's own expectations have already reported it. The result says why.
- **Workers out of range.** `workers < 1 or workers > 64` gives `err("workers must be 1 to 64")`
  before the setup check.
- **Requests.**
  - A path not starting with `/` gives `Answer { status: 0, error: "the path must start with /" }`
    and sends nothing.
  - A non-empty body with POST, PUT or PATCH adds `Content-Type: application/json`, unless the caller's
    headers already have a `Content-Type` (compared case-insensitively).
  - The jar's cookies go in one `Cookie` header, `name=value` pairs joined by `"; "` in name order.
  - `http.send` errors become `Answer { status: 0, error: e }`. The headers stay empty and the body is
    `""`.
- **The jar.** Each `Set-Cookie` header (name compared case-insensitively) is cut at the first `;`.
  Its `name=value` is split at the first `=`; a header without `=` is ignored. An attribute
  `Max-Age=0` (case-insensitive, among the `;` parts) removes the name; otherwise it is set, and the
  last value wins. Other attributes (`Path`, `Domain`, `Expires`, `Secure`) are ignored: there is
  one host and the test controls the time. `Secure` cookies are kept, although the connection is
  plain HTTP, because tests run apps whose cookies are `Secure` by default (std.web's `cookie`).
- **Effects.** `with_app*` declares `serve("0")` plus the generic effects; the request functions
  declare `net("localhost")`. A test's grant is therefore
  `uses net("localhost"), serve("0")` (in the formatter's order) and the app's.
- **The minimum toolchain.** `src/vo.packages` holds only the line `vo 0.20.0`. An older toolchain
  would also stop at `tcp.serve_address` (E0201); the manifest line makes the reason explicit (E0712).
- **Docs.** Every export gets a doc comment and an example of the form
  `EXPR is VALUE`, checked as `vo-postgres`'s `group_docs` checks its own.
  - Request examples use a bad path, which gives status 0 without a network:
    `get(new Server { base: "http://localhost:1", port: 1, cookies: new map[str, str] }, "x").status is 0`.
  - The `with_app*` examples use an invalid worker count: `... with_app_workers(f, a, 0, g) ==
    err("workers must be 1 to 64") is true`.
- **The README** covers:
  - Add it, and Use it, with the spec's User Story 1 test
  - the grants
  - one worker by default and why
  - cookies and `session`
  - setup running once more than the worker count
  - test data (memory databases, `"home:"` scopes, `data/` shared)
  - record and replay (the finding)
  - what is out of scope
- **`tests/e2e.py` groups**, each writing a project under a temporary directory with
  `vo package main.vo e2e ROOT/src`:
  - `basic` (US1): the scenario of User Story 1 against `tests/sample/app.vo`
  - `failing` (US2.1, SC-002): a scenario with a failing `expect`. The test fails with its values, and
    afterwards no `vo` process from the run remains and the port is free.
  - `setup` (US2.3): a setup that fails gives its `err`, and the scenario does not run (it would
    print).
  - `pairs` (US2.2, SC-003): two `vo test` at once, 20 times (3 with `--quick`).
  - `timeout` (US1.3): the sample's `/sleep` route sleeps 11 s, past the package's 10 s limit. The
    answer has status 0 and the timeout's text, within 12 s. `--quick` skips the group.
  - `paths` and `json`: a bad path, and the JSON content type.
  - `cookies` (US3.1-3.2): the sample app's `/set?name=value`, `/clear?name` (`Max-Age=0`) and
    `/echo-cookies`. Two clients through `session`.
  - `signin` (US3.3): a `std.security` browser sign-in app, from volang's guide example "Signing in
    browsers", in `tests/sample/signin.vo`.
  - `workers` (US4): `/slow` (300 ms) four times through `concurrent_map` with 4 workers takes under
    two thirds of the time it takes with 1 worker. Also n=0 and n=65.
  - `init_web` (SC-001): `vo init web` in a temporary directory, then the four route tests rewritten
    over HTTP in a new test file beside it, which passes. The line counts are compared with the
    `handle_request` versions.
  - `speed` (SC-005): the median of 20 runs of a one-request test is under 100 ms natively (skipped
    under qemu).
  - `replay`: record `basic`, replay it, and get the note after the app changes.
  - `docs`: as `vo-postgres`.

## Constitution Check

volang's principles, applied to a package:

| Principle | Check | Status |
|---|---|---|
| Agent-first | No ports, no `match` in tests; failures are the test's own `expect` output. | Pass |
| Machine-readable feedback | `vo test --json` as for any test; `Answer.error` states the reason. | Pass |
| Determinism | No fixed ports; cookie order by name; replay documented, including its limit. | Pass |
| Test-first | `tests/e2e.py` groups are written before `server.vo` and fail first. | Pass |
| Minimal surface | One module, three records, `with_app`, `with_app_workers`, `session` and seven request functions; no assertion helpers. | Pass |

## Project Structure

```text
vo-e2e/
├── LICENSE                 MIT, as vo-postgres
├── README.md
├── src/
│   ├── server.vo           the module e2e.server
│   └── vo.packages         `vo 0.20.0`
├── tests/
│   ├── e2e.py              the harness (VO: the vo binary, default `vo` on PATH)
│   └── sample/
│       ├── app.vo          items in memory, /health, /slow, /sleep, cookies, echoes
│       └── signin.vo       a std.security browser sign-in
└── specs/001-e2e-package/  this spec, plan and tasks
```

## Complexity Tracking

- ponytail: the jar ignores `Path`, `Domain` and `Expires`. One host, and the test controls the
  clock. Add them when an app's tests need path-scoped cookies.
- ponytail: the 10 s limit is a constant, not an option. Add `call_with_limit` when a test needs
  another one.
- ponytail: `setup` runs once more than needed (the up-front check), because there is no readiness
  signal from the worker. That's cheaper than a probe request, which would need a route the app may
  not have.
