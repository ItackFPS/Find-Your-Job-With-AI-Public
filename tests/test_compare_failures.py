"""Tests for scripts/compare_failures.py (the /issue-run known-failures check)."""

from __future__ import annotations

import subprocess

import scripts.compare_failures as cf

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase classname="tests.test_a.TestA" name="test_ok" />
  <testcase classname="tests.test_a.TestA" name="test_f"><failure message="boom" /></testcase>
  <testcase classname="tests.test_x" name="test_x"><error message="collection" /></testcase>
  <testcase classname="tests.test_b" name="test_skip"><skipped /></testcase>
</testsuite></testsuites>
"""

FAILED = {"tests.test_a.TestA::test_f", "tests.test_x::test_x"}


def _junit(tmp_path, text=JUNIT):
    path = tmp_path / "result.xml"
    path.write_text(text, encoding="utf-8")
    return path


def _known(tmp_path, ids):
    (tmp_path / "t.txt").write_text("# hdr\n" + "".join(f"{i}\n" for i in ids), encoding="utf-8")


def _run(tmp_path, *extra):
    return cf.main(["--junit", str(tmp_path / "result.xml"), "--env", "t",
                    "--known-dir", str(tmp_path), *extra])


def test_parse_junit_counts_failures_and_errors(tmp_path):
    assert cf.parse_junit(_junit(tmp_path)) == FAILED


def test_load_known_ignores_comments_blanks_and_crlf(tmp_path):
    path = tmp_path / "k.txt"
    path.write_bytes(b"# hdr\r\n\r\ntests.a::t1\r\n  tests.b::t2  \n")
    assert cf.load_known(path) == {"tests.a::t1", "tests.b::t2"}


def test_compare_splits_new_and_now_passing():
    assert cf.compare({"a", "b"}, {"b", "c"}) == ({"a"}, {"c"})


def test_main_ok_line_and_exit_0(tmp_path, capsys):
    _junit(tmp_path)
    _known(tmp_path, sorted(FAILED) + ["tests.old::gone"])
    assert _run(tmp_path) == 0
    assert capsys.readouterr().out.strip() == "OK: no new failures (3 known, 1 now passing)"


def test_main_new_failures_line_and_exit_1(tmp_path, capsys):
    _junit(tmp_path)
    _known(tmp_path, ["tests.test_x::test_x"])
    assert _run(tmp_path) == 1
    assert capsys.readouterr().out.strip() == "NEW FAILURES (1): tests.test_a.TestA::test_f"


def test_main_no_baseline_exit_2(tmp_path, capsys):
    _junit(tmp_path)
    assert _run(tmp_path) == 2
    assert capsys.readouterr().out.startswith("NO BASELINE for t")


def test_main_no_junit_exit_2(tmp_path, capsys):
    _known(tmp_path, [])
    assert _run(tmp_path) == 2
    assert capsys.readouterr().out.strip() == "NO RESULT: pytest wrote no junit file"


def test_main_update_writes_sorted_list(tmp_path, capsys):
    _junit(tmp_path)
    assert _run(tmp_path, "--update") == 0
    lines = (tmp_path / "t.txt").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# known failures, t, ")
    assert lines[1:] == sorted(FAILED)
    assert b"\r\n" not in (tmp_path / "t.txt").read_bytes()
    assert capsys.readouterr().out.strip() == "UPDATED t: 2 known failures"
    assert _run(tmp_path) == 0
    assert capsys.readouterr().out.strip() == "OK: no new failures (2 known, 0 now passing)"


def _fake_pytest(monkeypatch, code, junit_text=JUNIT):
    def fake_run(argv, **kwargs):
        junit = next(a for a in argv if a.startswith("--junitxml=")).split("=", 1)[1]
        with open(junit, "w", encoding="utf-8") as fh:
            fh.write(junit_text)
        return subprocess.CompletedProcess(argv, code)

    monkeypatch.setattr(cf.subprocess, "run", fake_run)


def test_run_usage_or_internal_error_is_no_result(tmp_path, monkeypatch, capsys):
    _known(tmp_path, sorted(FAILED))
    _fake_pytest(monkeypatch, 4)
    assert cf.main(["--run", "--env", "t", "--known-dir", str(tmp_path)]) == 2
    assert capsys.readouterr().out.strip() == "NO RESULT: pytest exited with code 4"


def test_run_nothing_collected_is_no_result(tmp_path, monkeypatch, capsys):
    _known(tmp_path, [])
    _fake_pytest(monkeypatch, 5, "<testsuites><testsuite name='pytest'/></testsuites>")
    assert cf.main(["--run", "--env", "t", "--known-dir", str(tmp_path)]) == 2
    assert capsys.readouterr().out.strip() == "NO RESULT: pytest exited with code 5"


def test_junit_without_test_cases_is_no_result(tmp_path, capsys):
    _junit(tmp_path, "<testsuites><testsuite name='pytest'/></testsuites>")
    _known(tmp_path, [])
    assert _run(tmp_path) == 2
    assert capsys.readouterr().out.strip() == "NO RESULT: no test case in the junit file"


def test_update_refuses_bad_run(tmp_path, monkeypatch):
    _fake_pytest(monkeypatch, 4)
    assert cf.main(["--run", "--update", "--env", "t", "--known-dir", str(tmp_path)]) == 2
    assert not (tmp_path / "t.txt").exists()


def test_parse_junit_error_without_names_uses_message(tmp_path):
    path = _junit(tmp_path, "<testsuites><testsuite><testcase classname='' name=''>"
                            "<error message='ERROR collecting /x/y.py'/></testcase></testsuite></testsuites>")
    assert cf.parse_junit(path) == {"::ERROR collecting /x/y.py"}


def test_run_builds_pytest_command(tmp_path, monkeypatch, capsys):
    _known(tmp_path, sorted(FAILED))
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        junit = next(a for a in argv if a.startswith("--junitxml=")).split("=", 1)[1]
        with open(junit, "w", encoding="utf-8") as fh:
            fh.write(JUNIT)
        return subprocess.CompletedProcess(argv, 1)

    monkeypatch.setattr(cf.subprocess, "run", fake_run)
    code = cf.main(["--run", "--env", "t", "--known-dir", str(tmp_path), "--", "tests/test_a.py"])
    argv = seen["argv"]
    p = argv.index("pytest")
    assert argv[p + 1:p + 3] == ["-m", "not network"]
    assert argv[-1] == "tests/test_a.py"
    assert code == 0
    assert capsys.readouterr().out.strip() == "OK: no new failures (2 known, 0 now passing)"
