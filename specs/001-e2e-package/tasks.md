---

description: "Task list for vo-e2e spec 001: end-to-end tests for vo web services"
---

# Tasks: End-to-end tests for vo web services

## Phase 1: Setup

- [X] T001 `git init`, `LICENSE` (MIT, as `vo-postgres`), `src/vo.packages` with the line `vo 0.20.0`,
  and an empty `src/server.vo` holding the module's header comment.
- [X] T002 `tests/e2e.py` skeleton, modelled on `vo-postgres/tests/postgres.py`:
  - `VO` (default `vo` on PATH) and `SLOW` under qemu
  - `--quick` and `--group NAME`
  - `case` and `failures`
  - `project(d, files)`: writes the files and runs `vo package main.vo e2e ROOT/src`
  - `vo(d, words)`
- [X] T003 `tests/sample/app.vo`, a `std.web` app with no package dependency:
  - items in an in-memory SQLite database (`GET`/`POST /items`)
  - `/health`
  - `/slow` (300 ms)
  - `/sleep` (11 s)
  - `/set?name=value` (Set-Cookie)
  - `/clear?name=n` (`Max-Age=0`)
  - `/echo-cookies` (the Cookie header as the body)
  - `/echo-type` (the Content-Type header)
  - `/echo-header` (the X-Test header)

  Plus a `memory()` setup. Check it with `vo check` and `vo fmt --check`.

## Phase 2: User Story 1 - A route tested over HTTP (Priority: P1) 🎯 MVP

- [X] T004 [US1] The `basic`, `paths` and `json` groups. `basic` is User Story 1's scenario against
  the sample app. `paths`: `get(s, "items")` gives status 0 and the path error, and nothing is sent.
  `json`: a POST body arrives as `application/json`, and a caller's own `Content-Type` is kept.
  Confirm they fail, because the module is empty.
- [X] T005 [US1] `src/server.vo`: `Server`, `Answer`, `with_app_workers` (the worker count check,
  the setup check, listen, the worker emitting a serving error, the scenario, stop, close, the
  receive) and `with_app`.
- [X] T006 [US1] `call_with` (path check, content type, `http.send` with 10 s, folding into
  `Answer`), then `call`, `get`, `post`, `put`, `patch` and `delete`. T004 passes.
- [X] T007 [US1] The `timeout` group (skipped by `--quick`): `/sleep` gives status 0 with the timeout
  text in under 12 s.

## Phase 3: User Story 2 - Nothing left behind (Priority: P1)

- [X] T008 [US2] The `failing` group: a scenario with a failing `expect_eq`. The test reports FAIL with
  both values. After `vo test` exits, `pgrep` finds no `vo` process started under the project's
  directory, and the port printed by the scenario (`print(str(s.port))` before the failing check) is
  free: a Python socket can bind it. This is SC-002.
- [X] T009 [US2] The `setup` group: `setup` returning `err("no db")` gives
  `err("setup failed: no db")`, and the scenario's `print` does not appear.
- [X] T010 [US2] The `pairs` group: two `vo test` runs of the `basic` project at once, 20 times (3 with
  `--quick`), all passing. This is SC-003.

## Phase 4: User Story 3 - Headers and sessions (Priority: P2)

- [X] T011 [US3] The `cookies` group:
  - `/set?a=1`, then `/echo-cookies` shows `a=1`
  - `/set?b=2` and `/set?a=3` give `a=3; b=2` (name order, last value wins)
  - `/clear?name=a` gives `b=2`
  - a `session(s)` client shows no cookies, and its own `/set` does not reach `s`
  - `call_with` with an `X-Test` header: `/echo-header` shows it, and the answer's headers include
    the response's `Set-Cookie`

  Confirm it fails.
- [X] T012 [US3] The jar in `call_with`: send the `Cookie` header, and read `Set-Cookie` (cut, split,
  `Max-Age=0`). Add `session(s)`. T011 passes.
- [X] T013 [US3] `tests/sample/signin.vo` from volang's guide example "Signing in browsers"
  (`std.security`, browser session cookie), and the `signin` group: sign in, then the protected page
  is 200, and through `session(s)` it is signed out.

## Phase 5: User Story 4 - Several workers (Priority: P2)

- [X] T014 [US4] The `workers` group: four `/slow` requests through `concurrent_map` take under two
  thirds as long with 4 workers as with 1; `with_app_workers(..., 0, ...)` and `65` give
  `err("workers must be 1 to 64")`, and the scenario does not run.

## Phase 6: Polish

- [X] T015 [P] Doc comments and examples on every export, as in the plan. The `docs` group checks them
  as `vo-postgres`'s `group_docs` does.
- [X] T016 [P] The `init_web` group (SC-001): `vo init web` in a temporary directory, the package
  pinned, and a `src/e2e_test.vo` holding the four route tests over HTTP. It passes, has no `match`,
  and each test is at most its `handle_request` version's length plus two lines.
- [X] T017 [P] The `replay` group: `vo test --record rec`, then `--replay rec` passes offline. After
  the sample app's `/health` changes, the replay still passes and shows the note "the program changed
  since this test was recorded".
- [X] T018 [P] The `speed` group (SC-005, skipped under qemu): the median of 20 runs of a one-request
  test, from `vo test --json`'s time, is under 100 ms.
- [X] T019 [P] `README.md`, with the sections listed in the plan. Its "Use it" example is the
  `basic` group's test, copied by the harness from the README and run, so the two cannot drift.
- [X] T020 Run `tests/e2e.py` in full with the local `vo` 0.20.0
  (`VO=../volang/build/vo`) and then with `--quick`. Confirm `src/` is about 200 lines or fewer
  (SC-004). Write `results.md`, set the spec's status and commit.

## Dependencies

- T001-T003 → T004 → T005 → T006 → T007.
- Phase 3 needs Phase 2. Phase 4 needs T006. Phase 5 needs T005.
- Phase 6 needs every earlier phase; T015-T019 can run in parallel.
