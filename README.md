# vo-e2e

End-to-end tests for [vo](https://github.com/d4n-larsson/volang) web services. A test runs your
`std.web` app's real server on a port the system picks, sends it real HTTP requests, and checks the
answers: HTTP parsing, headers, cookies, sign-in and the worker processes, which
`web.handle_request` skips. Written in vo; needs vo 0.20.0 or later.

## Add it

```text
vo package src/main.vo e2e https://github.com/d4n-larsson/vo-e2e#src
```

## Use it

In a project from `vo init web`, add `import e2e.server;` to `src/app.vo`'s imports and this beside its
tests:

```vo
fn fresh() -> result[Items] {
    return ok(memory());
}

test "items over HTTP" uses net("localhost"), serve("0") {
    expect_eq(server.with_app(fresh, items_app(), fn(s) {
        expect_eq(server.post(s, "/items", `{"text": "milk"}`).status, 201);
        let listed = server.get(s, "/items");
        expect_eq(listed.status, 200);
        expect_eq(listed.body, `[{"id":1,"text":"milk"}]`);
    }), ok());
}
```

`vo test src/main.vo` runs it with the other tests.

- `with_app(setup, app, scenario)` serves the app with one worker, runs the scenario with the
  `Server`, stops the server, and returns `ok()`. If `setup` fails, it returns `err("setup failed:
  ...")` and the scenario doesn't run.
- `get`, `post`, `put`, `patch`, `delete`, `call` and `call_with` (with headers) return an `Answer`
  with `status`, `headers`, `body` and `error`, never a `result`, because a test can't use `try`. A
  request that gets no answer within 5 s has status 0, and `error` says why.
- A body sent with POST, PUT or PATCH is JSON (`Content-Type: application/json`) unless your headers
  say otherwise.
- `s.base` (`http://localhost:PORT`) and `s.port` are there for other clients: `std.websocket`,
  `std.sse`, `std.http`.

`vo doc e2e.server` lists every item.

## Grants

A test needs `serve("0")` (a port the system picks) and `net("localhost")` (the requests), plus whatever
your app's routes and setup use. No port number is written anywhere, so two runs at once don't
collide.

## One worker, unless you ask

`serve_app` runs `setup` in each worker process. With an in-memory database, two workers would mean two
databases: a POST and the GET after it could reach different ones. So `with_app` uses one worker, and
each scenario starts with an empty store. `with_app_workers(setup, app, n, scenario)` serves with n
workers (1 to 64), for setups whose state is shared, such as a file database. `setup` also runs once
before serving, so that a failing setup is reported before any request. It runs one more time than
there are workers.

## A background beside the server

An app that `main` serves with `web.serve_app_background` has a background function: a loop that passes
on events from outside the requests (a database's notifications, with `sse.publish`), or hands work to
workers. `with_app_background(setup, app, background, scenario)` serves the app with one worker and runs
`background` beside it, as `serve_app_background` does: in a process of its own, with a context of its own
from `setup` (one more run of it), and started again when it returns. What it does reaches the scenario
through the app, so its setup shares state as `with_app_workers` needs: a file database, not one in memory.

## Cookies and sessions

A `Server` keeps the cookies its answers set, as a browser does: the next request sends them. A later
`Set-Cookie` replaces a cookie, and `Max-Age=0` removes it. `server.session(s)` is a second client of
the same server with no cookies, for a second user or a signed-out view. `std.security`'s browser
sign-in works through it. Post the form with `call_with`, with `Content-Type:
application/x-www-form-urlencoded` and `Sec-Fetch-Site: same-origin`, as a browser on your own page
would. `Path`, `Domain` and `Expires` are ignored: there is one host, and the test controls the
clock. Cookies changed inside a `concurrent_map` task stay in that task's copy.

## What the app sees under `vo test`

The server runs in a worker forked from the test, so the app shares the test's fixed clock and seed.
`now_ms()` is the test's and `time.sleep` returns at once, which keeps times in answers deterministic.
From vo 0.21.0, what the test sleeps the server sees as well: `time.sleep(1100)` in the scenario lets a
second pass for the app (a token from an earlier second, an expiry). What the app sleeps itself moves only
its own clock.
For each test:
- an app set up on `sqlite.open_memory()` starts empty
- an app that keeps files under a `"home:"` or `"config:"` scope gets a fresh directory, removed after
  the test
- files under `data/` are shared across tests

When a test ends, even at a failed `expect`, `vo test` stops its server and closes its port.

## Record and replay

`vo test --record DIR` records a test that uses this package, and `--replay DIR` runs it offline. A
replay gives back the recorded answers and does **not** run your app. A changed app only shows as the
note "the program changed since this test was recorded". A replayed end-to-end test therefore checks
the test, not the app: run the tests live after changing the app.

## Not covered

- Starting `main` itself as a separate process (vo has no way to start a program and stop it later). The
  package tests the app that `main` serves.
- TLS, binary bodies, and WebSocket or SSE helpers (use `s.base` with `std.websocket` and `std.sse`).

## Tests

The package's requirements are in `vo.spec`. `tests/main.vo` proves them against the apps in
`tests/sample/`, and `vo spec status tests/main.vo` reports each one. `tests/e2e.py` pins this
checkout's `src/` in `tests/`, runs that, and checks what a vo test cannot see from inside:
- nothing is left behind after a failing test
- two runs at once both pass
- the workers' timing
- speed
- the docs' examples
- this README's test
- replay

```text
VO=path/to/vo python3 tests/e2e.py           # every group
VO=path/to/vo python3 tests/e2e.py --quick   # fewer paired runs
```
