# Feature Specification: End-to-end tests for vo web services

**Feature Branch**: `001-e2e-package`

**Created**: 2026-12-10

**Status**: Implemented (2026-12-10; not published)

**Input**: an integration test package for vo, so that web services can be tested end to end: the
service's real server, real HTTP, from an ordinary `vo test`.

Review (2026-12-10):
- **What already exists.** `web.handle_request` tests an app's routing, input checks and operations
  without a network, and the `vo init web` template's tests use it. It skips everything between the
  socket and the app: HTTP parsing and framing, headers, cookies, content types, the worker
  processes, `serve_app`'s setup per worker, and streaming. Those are what an end-to-end test adds.
- **vo 0.20.0 made the package possible without new language features:**
  - `tcp.listen("0")` plus `tcp.serve_address(l)` (spec 097) serve an app on a port the system picks,
    known before serving starts, so a test needs no port number and no polling for readiness.
  - A server runs in a `std.workers` worker, beside the test.
  - `std.http.send` is the client.
  - `vo test` already cleans up after every test, however it ended: no worker outlives its test, and
    its connections and listeners are closed. A failing `expect` therefore leaves nothing behind, and
    the package needs no cleanup of its own.
  - Under `vo test`, `"home:"` and `"config:"` file scopes point into a home made for that test and
    removed after it, which gives an app that keeps files there a clean store per test.
- **A prototype (2026-12-10) is 28 lines** and runs the `vo init web` project's app over a real socket
  in about 50 ms. The package is mostly ergonomics on top of it.
- **The ergonomics matter more than the mechanism.** A `test` cannot use `try`, so every call that
  returns a `result` costs a `match` in the test. The package's request functions therefore never
  return a `result`: a request that fails to get an answer is an answer with status 0 and the reason.
  A test reads `.status` and `.body` directly. Starting a server can fail, so `with_app` runs a
  scenario against a started server and returns `ok()` or the reason it could not start, and the test
  checks that once with `expect_eq(..., ok())`. `expect` works inside the scenario's function literal
  (checked on 0.20.0).
- **One worker by default.** `serve_app` runs `setup` in each worker process. An app set up on an
  in-memory database therefore has one database per worker, and with two workers a POST and the GET
  after it can reach different databases. The default is one worker. More workers is an explicit
  choice, for setups whose state is shared (a file database).
- **Black-box tests of `main` are out of scope.** Starting the whole program as a separate process
  that can be stopped later needs a `process.start` with a handle, which vo does not have. The package
  tests the app, which is what `main` serves.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A route tested over HTTP (Priority: P1) 🎯 MVP

A developer with a `std.web` app adds the package and writes a test that sends real HTTP requests
to the app's real server and checks the answers.

**Independent Test**: the `vo init web` project, with the package added, gets a test that posts an
item over HTTP, lists the items over HTTP, and checks both answers. `vo test src/main.vo` passes.

**Acceptance Scenarios**:

1. **Given** the package added with `vo package`, **When** a test does
   ```text
   expect_eq(server.with_app(memory_setup, app.items_app(), fn(s) {
       expect_eq(server.post(s, "/items", "{\"text\":\"milk\"}").status, 201);
       let listed = server.get(s, "/items");
       expect_eq(listed.status, 200);
       expect(text.contains(listed.body, "milk"));
   }), ok());
   ```
   **Then** it passes, and no port number appears in the test or its grants.
2. **Given** that test, **Then** its grants are `serve("0")` and `net("localhost")` plus the app's
   own effects, and `vo effects --update` records nothing else for the package.
3. **Given** a request whose answer does not come (the app hangs past the time limit, or the connection
   fails), **Then** the call returns an answer with status 0 and `error` saying why, within the time
   limit (10 s by default), and the test goes on.
4. **Given** a POST, PUT or PATCH with a body, **Then** it is sent as `application/json`.

### User Story 2 - Nothing left behind (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a scenario whose `expect` fails, **When** the test ends, **Then** the test is reported as
   failed with the expectation's location and values, as any test is. The next test starts with no
   server running, and no `vo` process or listening socket from the test remains after `vo test`
   exits.
2. **Given** two `vo test` runs of the same file started at once, **Then** both pass. Each server has
   its own port.
3. **Given** an app whose setup cannot start (its `setup` returns `err`), **Then** `with_app` returns
   that `err` text, and the scenario does not run.

### User Story 3 - Headers and sessions (Priority: P2)

A developer tests what `handle_request` cannot show: headers, cookies, a browser session from
`std.security`.

**Acceptance Scenarios**:

1. **Given** `server.call_with(s, method, path, headers, body)`, **Then** the request carries those
   headers in that order, and the answer's `headers` are the response's headers.
2. **Given** requests through a `Server`, **Then** cookies set by an answer (`Set-Cookie`) are sent with
   its later requests, by name, last value wins, as a browser does. A cookie with `Max-Age=0` is
   dropped. `server.session(s)` gives a second client of the same server with no cookies, and two
   clients keep separate cookies.
3. **Given** a std.security browser sign-in (session cookie), **When** a client signs in and then
   reads a page that requires a user, **Then** the page answers 200. The same page through
   `server.session(s)` answers as signed out.

### User Story 4 - Several workers (Priority: P2)

**Acceptance Scenarios**:

1. **Given** `server.with_app_workers(setup, app, n, scenario)` with n from 1 to 64, **Then** the app is
   served by n worker processes, and requests sent at once from the scenario are answered at once (as
   `serve_app` does).
2. **Given** n outside 1-64, **Then** `err` with the reason and no server.

### Edge Cases

- A path that does not start with `/` is an answer with status 0 and an `error`, and nothing is sent.
- Answers are text, as `std.http` gives them. A binary body is out of scope; use `std.http` against
  `s.base` directly.
- `s.base` (`http://localhost:PORT`) and `s.port` are there for clients the package does not wrap:
  `std.websocket.ws_connect`, `std.sse.read_events`, and `std.http` itself.
- A scenario that starts a second server (nested `with_app`) gets its own port. Both servers run
  until their scenarios end.
- `vo test --record` and `--replay` of tests that use the package: checked on 0.20.0 while writing
  the plan. Recording works, and the replay passes offline. But a replay gives back the recorded
  answers and does not run the app: a changed app shows only as the note "the program changed since
  this test was recorded". The README says so. A replayed end-to-end test checks the test, not the
  app.
- Cookies changed inside a `concurrent_map` task stay in that task's copy of the client.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The package is a vo package, added with
  `vo package main.vo e2e https://github.com/d4n-larsson/vo-e2e#src`. It has one module,
  `e2e.server`, and needs vo 0.20.0 or later (its `vo.packages` says so).
- **FR-002**: `with_app(setup, app, scenario) -> result[void]` serves `app` with one worker on a port the
  system picks, runs `scenario(s)` with the started `Server`, stops the server and returns `ok()`. It
  returns `err` with the reason when `setup` fails, and then the scenario does not run. When serving
  fails in the worker, the scenario's requests get status 0 and `with_app` then returns
  `err("serving failed: ...")`. There is no readiness signal to wait for first.
- **FR-003**: `Server` has `base` (`http://localhost:PORT`) and `port`.
- **FR-004**: Requests return an `Answer { status, headers, body, error }` and never a `result`:
  - `get(s, path)`
  - `post`, `put`, `patch`, `delete(s, path, body)`
  - `call(s, method, path, body)`
  - `call_with(s, method, path, headers, body)`

  A request that gets no answer has status 0 and `error` set. A request that gets one has `error` empty.
  Each request is bounded by a time limit (10 s), and `call_with` takes headers as `std.http` does.
- **FR-005**: A `Server` keeps cookies as User Story 3 says. `session(s)` gives another client of the
  same server with no cookies. The request functions are the same for both.
- **FR-006**: `with_app_workers(setup, app, workers, scenario)`, as User Story 4.
- **FR-007**: The package declares only `serve("0")` and `net("localhost")` beyond the app's own
  effects.
- **FR-008**: Every exported item has a doc comment with an example, so that `vo doc e2e.server`
  documents the package. The README has "Add it", "Use it", the one-worker rule and why, what the
  package does not cover (black-box `main`, binary bodies, WebSocket and SSE clients), and the
  record/replay finding.
- **FR-009**: The package's own tests run with `vo test` and a small Python harness, as `vo-postgres`
  does:
  - each user story against a sample app in `tests/`
  - the `vo init web` project's routes over HTTP (SC-001)
  - the paired runs (User Story 2)
  - the check that nothing is left behind after a failing test

## Success Criteria *(mandatory)*

- **SC-001**: The four route tests of the `vo init web` project, rewritten over HTTP with the package,
  pass. Each is at most as many lines as its `handle_request` version plus two, and none has a
  `match`.
- **SC-002**: After a `vo test` run with a failing scenario, no `vo` process started by the run
  remains, and the server's port is free again.
- **SC-003**: 20 paired runs of the package's tests (two `vo test` at once) pass with no failure.
- **SC-004**: `src/` is at most about 200 lines of vo.
- **SC-005**: A test that starts a server, sends one request and stops takes under 100 ms natively.

## Assumptions

- vo 0.20.0 (spec 097) is the minimum. Nothing in the package needs a change to vo. If the plan finds
  that something does (for example, record and replay), that becomes a volang spec, and the package
  documents the limit until then.
- The module name `e2e.server` and the function names are the API. The `Answer` shape follows
  `std.http.Response`, with `error` added.
- JSON parsing of answers is left to `std.json` (`json.parse_json(answer.body)`). The package adds no
  assertion helpers: `expect` and `expect_eq` already show the values on failure.
- Test data: an app set up on `sqlite.open_memory()` starts empty in every scenario. An app that keeps
  files gets a clean store per test under a `"home:"` or `"config:"` scope. An app with files under
  `data/` shares them across tests, and the README says so.
- Out of scope:
  - starting `main` as a separate process (needs `process.start` with a handle in vo)
  - TLS on a free port (spec 097 leaves it out)
  - WebSocket and SSE clients beyond `s.base` and `s.port`
  - binary bodies
  - load testing
