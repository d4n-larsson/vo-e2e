# What the e2e package must do. `vo spec status tests/main.vo` says where each requirement stands;
# tests/main.vo proves them against the apps in tests/sample/.
FR-001 with_app serves the app on a port the system picks, runs the scenario with the Server, stops the server and returns ok().
FR-002 When setup fails, with_app returns "setup failed: " and the reason, and the scenario does not run.
FR-003 Requests give an Answer, never a result: status, headers and body of the response, error "".
FR-004 A path that does not start with / gives status 0 and an error, and nothing is sent.
FR-005 A request with no answer within 5 s gives status 0 and the reason, and the test goes on.
FR-006 A body of POST, PUT or PATCH is sent as application/json unless the headers give a Content-Type.
FR-007 call_with sends the headers given, in their order.
FR-008 A Server keeps the cookies its answers set and sends them back: a later value replaces one, Max-Age=0 removes it.
FR-009 session(s) is another client of the same server with cookies of its own.
FR-010 A std.security browser sign-in works through the session cookie.
FR-011 with_app_workers serves with 1 to 64 workers; another count is refused before anything starts.
FR-012 with_app_background serves the app as web.serve_app_background does: its background runs beside the server, with a context of its own from setup, and what it does reaches the scenario through the app.

# Checked outside vo by tests/e2e.py, since a vo test cannot observe them from inside:
#   nothing is left after a test, even a failing one (no process, the port free again);
#   two vo test runs at once both pass (no fixed port);
#   four workers answer four slow requests at once (wall-clock time);
#   a test that serves and sends one request takes under 100 ms;
#   every exported item has a doc comment and an example that holds;
#   the README's test passes in a project from vo init web, and so do that project's four route tests
#   rewritten over HTTP;
#   a recording replays offline, and a replay does not run the app.
