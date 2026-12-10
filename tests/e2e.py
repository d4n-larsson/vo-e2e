#!/usr/bin/env python3
"""The tests of the e2e package.

  e2e.py                 every group
  e2e.py --quick         fewer paired runs
  e2e.py --group NAME    one group: spec, failing, pairs, workers, init_web, replay, speed, docs, readme

The requirements in vo.spec are proved by tests/main.vo (group spec: this checkout's src/ pinned as the
package `e2e` in tests/, then `vo spec status`). The other groups check what a vo test cannot see from
inside; each writes a small project into a temporary directory, tests/sample/app.vo beside a main.vo of
tests, with src/ pinned. The vo run is the one named by VO (default: `vo` on PATH).
"""
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VO = os.environ.get("VO", "vo")
QUICK = "--quick" in sys.argv
SLOW = 20 if any(a in VO + os.environ.get("VO_BIN", "") for a in ("aarch64", "riscv64")) else 1  # under qemu
SAMPLE = os.path.join(ROOT, "tests", "sample")
EXPORTS = ["Server", "Answer", "with_app", "with_app_workers", "with_app_background", "session", "get", "post", "put", "patch",
           "delete", "call", "call_with"]
GRANT = 'uses net("localhost"), serve("0")'
failures = []
cases = 0


def case(name, ok, detail=""):
    global cases
    cases += 1
    if not ok:
        failures.append(name)
        print(f"FAIL {name}: {detail}")


def vo(d, words, timeout=120):
    r = subprocess.run([VO] + words, cwd=d, capture_output=True, text=True, timeout=timeout * SLOW)
    return r.returncode, r.stdout.splitlines(), r.stderr


def project(d, tests, sample="app.vo"):
    """d with the sample app, a main.vo of tests (after the imports), and the package pinned."""
    os.makedirs(d, exist_ok=True)
    shutil.copy(os.path.join(SAMPLE, sample), os.path.join(d, sample))
    with open(os.path.join(d, "main.vo"), "w") as f:
        f.write(f"import {sample[:-3]};\nimport e2e.server;\nimport std.http;\nimport std.web;\n\n{tests}")
    code, out, err = vo(d, ["package", "main.vo", "e2e", os.path.join(ROOT, "src")])
    if code != 0:
        print(f"  vo package failed: {out} {err[-400:]}")
    return d


def test_run(d, *extra):
    """vo test main.vo: (exit status, stdout lines, stderr)."""
    return vo(d, ["test", "--timeout", "60"] + list(extra) + ["main.vo"])


def passed(out):
    return [l for l in out if l.startswith("PASS")]


BASIC = f"""test "items over HTTP" {GRANT}, process("sleep") {{
    expect_eq(server.with_app(app.memory, app.sample_app(), fn(s) {{
        expect_eq(server.post(s, "/items", `{{"text": "milk"}}`).status, 201);
        let listed = server.get(s, "/items");
        expect_eq(listed.status, 200);
        expect_eq(listed.body, `[{{"id":1,"text":"milk"}}]`);
    }}), ok());
}}
"""


def group_spec(d):
    """tests/main.vo proves vo.spec: every test passes and every requirement is proven."""
    tests = os.path.join(ROOT, "tests")
    code, out, err = vo(tests, ["package", "main.vo", "e2e", os.path.join(ROOT, "src")])
    vo(tests, ["effects", "--update", "main.vo"])
    code, out, err = vo(tests, ["spec", "status", "main.vo"])
    summary = out[-1] if out else ""
    m = re.match(r"(\d+) requirements: 0 open, 0 failing, 0 unproven, (\d+) proven", summary)
    case("spec/every requirement in vo.spec is proven", code == 0 and m and m.group(1) == m.group(2),
         f"{code} {out} {err[-600:]}")


def group_workers(d):
    """Four workers answer four slow requests at once (wall-clock time, which a vo test cannot see)."""
    tests = ""
    for n in (1, 4):
        tests += f"""test "{n} workers" {GRANT}, process("sleep") {{
    expect_eq(server.with_app_workers(app.memory, app.sample_app(), {n}, fn(s) {{
        expect_eq(concurrent_map([1, 2, 3, 4], 4, fn(i) => server.get(s, "/slow").status), [200, 200, 200, 200]);
    }}), ok());
}}

"""
    project(d, tests)
    code, out, err = test_run(d)
    took = {int(m.group(1)): int(m.group(2)) for m in re.finditer(r"PASS (\d) workers \((\d+)ms\)", "\n".join(out))}
    case("workers/four answer at once", len(took) == 2 and took[4] < took[1] * 2 / 3, f"{took} {out[-3:]} {err[-300:]}")


def group_failing(d):
    """User Story 2, scenario 1 (SC-002): a failing expect is reported, and nothing is left behind."""
    project(d, f"""test "a failing scenario" {GRANT}, process("sleep"), console {{
    expect_eq(server.with_app(app.memory, app.sample_app(), fn(s) {{
        print("port " + str(s.port));
        expect_eq(server.get(s, "/nothing").status, 200);
    }}), ok());
}}

test "the next test" {GRANT}, process("sleep") {{
    expect_eq(server.with_app(app.memory, app.sample_app(), fn(s) {{
        expect_eq(server.get(s, "/health").status, 200);
    }}), ok());
}}
""")
    code, out, err = test_run(d)
    text = "\n".join(out)
    m = re.search(r"port (\d+)", text)
    reported = code == 1 and "FAIL a failing scenario" in text and "actual:   404" in text and "PASS the next test" in text
    left = [p for p in os.listdir("/proc") if p.isdigit() and cwd_of(p) == os.path.realpath(d)]
    free = False
    if m:
        s = socket.socket()  # (SO_REUSEADDR: the closed connections' TIME_WAIT is not a listener)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", int(m.group(1))))
            s.listen(1)
            free = True
        except OSError:
            pass
        finally:
            s.close()
    case("failing/reported with its values, the next test runs", reported, f"{code} {out} {err[-600:]}")
    case("failing/no process left and the port free", m and not left and free, f"port {m and m.group(1)}, left {left}, free {free}")


def cwd_of(pid):
    try:
        return os.path.realpath(os.readlink(f"/proc/{pid}/cwd"))
    except OSError:
        return ""


def group_pairs(d):
    """User Story 2, scenario 2 (SC-003): two runs at once, each on its own port."""
    n = 3 if QUICK else 20
    dirs = [project(os.path.join(d, str(k)), BASIC) for k in range(2)]
    good, bad = 0, []
    for _ in range(n):
        results = [None, None]

        def one(k):
            results[k] = test_run(dirs[k])

        ts = [threading.Thread(target=one, args=(k,)) for k in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        for code, out, err in results:
            if code == 0:
                good += 1
            else:
                bad.append((code, out, err[-300:]))
    case(f"pairs/{2 * n} runs two at a time pass", good == 2 * n, f"{good}/{2 * n} {bad[:1]}")


INIT_TESTS = f"""
fn fresh() -> result[Items] {{
    return ok(memory());
}}

@spec("FR-001")
test "over HTTP: POST /items adds an item with the next id, and GET /items lists them" {GRANT} {{
    expect_eq(server.with_app(fresh, items_app(), fn(s) {{
        expect_eq(server.post(s, "/items", `{{"text": "first"}}`).status, 201);
        expect_eq(server.post(s, "/items", `{{"text": "second"}}`).body, `{{"id":2,"text":"second"}}`);
        expect_eq(server.get(s, "/items").body, `[{{"id":1,"text":"first"}},{{"id":2,"text":"second"}}]`);
    }}), ok());
}}

@spec("FR-002")
test "over HTTP: one item: read it, delete it" {GRANT} {{
    expect_eq(server.with_app(fresh, items_app(), fn(s) {{
        let _ = server.post(s, "/items", `{{"text": "first"}}`);
        expect_eq(server.get(s, "/items/1").body, `{{"id":1,"text":"first"}}`);
        expect_eq(server.delete(s, "/items/1", "").status, 204);
        expect_eq(server.get(s, "/items/1").status, 404);
    }}), ok());
}}

@spec("FR-003")
test "over HTTP: a missing text is 400, an empty one 422, an unknown item or path 404" {GRANT} {{
    expect_eq(server.with_app(fresh, items_app(), fn(s) {{
        expect_eq(server.post(s, "/items", "{{}}").status, 400);
        expect_eq(server.post(s, "/items", `{{"text": ""}}`).status, 422);
        expect_eq(server.delete(s, "/items/7", "").status, 404);
        expect_eq(server.get(s, "/nothing").status, 404);
    }}), ok());
}}

@spec("FR-004")
test "over HTTP: GET /health answers 200" {GRANT} {{
    expect_eq(server.with_app(fresh, items_app(), fn(s) {{
        expect_eq(server.get(s, "/health").status, 200);
    }}), ok());
}}
"""


def test_lengths(text):
    """{name without "over HTTP: ": lines} of each test in text."""
    found = {}
    for m in re.finditer(r'^test "(?:over HTTP: )?([^"]+)".*?^}$', text, re.M | re.S):
        found[m.group(1)] = m.group(0).count("\n") + 1
    return found


def group_init_web(d):
    """SC-001: the vo init web project's four route tests, over HTTP."""
    code, out, err = vo(d, ["init", "web"])
    app_path = os.path.join(d, "src", "app.vo")
    before = open(app_path).read()
    with open(app_path, "w") as f:
        f.write(before.replace("import std.web;\n", "import std.web;\nimport e2e.server;\n", 1) + INIT_TESTS)
    vo(os.path.join(d, "src"), ["package", "main.vo", "e2e", os.path.join(ROOT, "src")])
    code, out, err = vo(os.path.join(d, "src"), ["test", "app.vo"])
    over = [l for l in out if l.startswith("PASS over HTTP")]
    case("init_web/the four route tests over HTTP pass", code == 0 and len(over) == 4, f"{code} {out} {err[-800:]}")
    old, new = test_lengths(before), test_lengths(INIT_TESTS)
    longer = {k: (old.get(k), v) for k, v in new.items() if old.get(k) is None or v > old[k] + 2}
    case("init_web/each at most two lines longer, no match", not longer and "match" not in INIT_TESTS, longer)


def group_replay(d):
    """A recording replays offline; a replay gives the recorded answers and does not run the app."""
    project(d, BASIC)
    code, out, err = test_run(d, "--record", "rec")
    code2, out2, err2 = test_run(d, "--replay", "rec")
    case("replay/recorded and replayed", code == 0 and code2 == 0 and any("replayed" in l for l in out2),
         f"{code} {out} / {code2} {out2} {err2[-400:]}")
    path = os.path.join(d, "app.vo")
    text = open(path).read()
    with open(path, "w") as f:
        f.write(text.replace("values (?)", "values (? || '!')"))
    code3, out3, _ = test_run(d)
    code4, out4, err4 = test_run(d, "--replay", "rec")
    case("replay/a changed app fails live, and its replay passes with the note",
         code3 == 1 and code4 == 0 and "the program changed since this test was recorded" in "\n".join(out4 + [err4]),
         f"live {code3}, replay {code4} {out4} {err4[-300:]}")


def group_speed(d):
    """SC-005: a test that starts a server, sends one request and stops, under 100 ms natively."""
    if SLOW > 1:
        return
    project(d, f"""test "one request" {GRANT}, process("sleep") {{
    expect_eq(server.with_app(app.memory, app.sample_app(), fn(s) {{
        expect_eq(server.get(s, "/health").status, 200);
    }}), ok());
}}
""")
    times = []
    for _ in range(20):
        code, out, err = test_run(d)
        m = re.search(r"PASS one request \((\d+)ms\)", "\n".join(out))
        if m:
            times.append(int(m.group(1)))
    med = statistics.median(times) if times else None
    case("speed/median under 100 ms", len(times) == 20 and med < 100, f"{len(times)} runs, median {med} ms")


def top_level(text):
    """text split at each `; ` outside brackets, braces and strings (as vo-postgres's)."""
    parts, depth, quoted, start, i = [], 0, False, 0, 0
    while i < len(text):
        c = text[i]
        if c == '"' and (i == 0 or text[i - 1] != "\\"):
            quoted = not quoted
        elif not quoted and c in "([{":
            depth += 1
        elif not quoted and c in ")]}":
            depth -= 1
        elif not quoted and depth == 0 and text.startswith("; ", i):
            parts.append(text[start:i])
            start = i + 2
        i += 1
    return parts + [text[start:]]


def qualified(text):
    return re.sub(r"(?<![.\w])(%s)\b(?!:)" % "|".join(EXPORTS), r"server.\1", text)


def group_docs(d):
    """FR-008: every exported item has a comment and an example, and every example holds."""
    project(d, "")
    code, out, err = vo(d, ["doc", "--json", "e2e.server"])
    items, missing, tests = 0, [], []
    for line in out:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if item.get("kind") != "doc":
            continue
        items += 1
        if not item.get("description") or not item.get("example"):
            missing.append(item.get("name"))
            continue
        parts = top_level(item["example"])
        expr, _, value = parts[-1].rpartition(" is ")
        body = "".join(f"    {qualified(p)};\n" for p in parts[:-1])
        tests.append(f'test "example of {item["name"]}" {GRANT}, console {{\n{body}    expect_eq({qualified(expr)}, {value});\n}}\n')
    case("docs/every exported item has a comment and an example", items >= len(EXPORTS) and not missing,
         f"{items} items, missing {missing} {err[-300:]}")
    with open(os.path.join(d, "main.vo"), "a") as f:
        f.write("\n".join(tests))
    code, out, err = test_run(d)
    case("docs/every example holds", code == 0 and len(passed(out)) == len(tests), f"{code} {out} {err[-600:]}")


def group_readme(d):
    """The README's "Use it" test, as written, in a project from vo init web."""
    text = open(os.path.join(ROOT, "README.md")).read()
    m = re.search(r"## Use it\n.*?```vo\n(.*?)```", text, re.S)
    if not m:
        case("readme/a vo block under Use it", False, "none in README.md")
        return
    code, out, err = vo(d, ["init", "web"])
    src = os.path.join(d, "src")
    path = os.path.join(src, "app.vo")
    before = open(path).read()
    with open(path, "w") as f:
        f.write(before.replace("import std.web;\n", "import std.web;\nimport e2e.server;\n", 1) + "\n" + m.group(1))
    vo(src, ["package", "main.vo", "e2e", os.path.join(ROOT, "src")])
    code, out, err = vo(src, ["test", "--filter", "items over HTTP", "main.vo"])
    case("readme/its test passes", code == 0 and len(passed(out)) == 1, f"{code} {out} {err[-600:]}")


GROUPS = {"spec": group_spec, "failing": group_failing, "pairs": group_pairs, "workers": group_workers,
          "init_web": group_init_web, "replay": group_replay, "speed": group_speed, "docs": group_docs,
          "readme": group_readme}


def main():
    args = sys.argv[1:]
    names = list(GROUPS)
    if "--group" in args:
        names = [a for i, a in enumerate(args) if i and args[i - 1] == "--group"]
    with tempfile.TemporaryDirectory() as d:
        for n in names:
            sub = os.path.join(d, n)
            os.mkdir(sub)
            GROUPS[n](sub)
    print(f"e2e: {len(names)} groups, {cases} cases, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
