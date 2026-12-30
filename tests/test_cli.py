import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from pasteplain.cli import run


def run_cli(args, stdin_bytes=b""):
    stdin = io.BytesIO(stdin_bytes)
    out = io.BytesIO()
    err = io.StringIO()
    code = run(args, stdin=stdin, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


class StdinTests(unittest.TestCase):
    def test_utf8_with_emoji_joiner_is_preserved(self):
        data = "café 東京 🌱 👩\u200d💻".encode("utf-8")
        self.assertEqual(run_cli(["--keep-joiners"], data), (0, data, ""))

    def test_check_keep_joiners(self):
        data = "a\u200cb\u200dc".encode("utf-8")
        self.assertEqual(
            run_cli(["--check", "--keep-joiners"], data),
            (0, b"standard input: clean\n", ""),
        )

    def test_check_does_not_repeat_report(self):
        self.assertEqual(
            run_cli(["--check", "--report"], "a\u2014b".encode("utf-8")),
            (1, b"standard input: 1 fix (dashes 1)\n", ""),
        )

    def test_json_and_report_use_separate_streams(self):
        code, out, err = run_cli(["--json", "--report"], "a\u2014b".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["text"], "a--b")
        self.assertEqual(err, "pasteplain: 1 fix (dashes 1)\n")

    def test_published_report_example(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        code, out, err = run_cli(["--report"], (examples / "ai_reply.txt").read_bytes())
        self.assertEqual(code, 0)
        self.assertEqual(out, (examples / "ai_reply.clean.txt").read_bytes())
        self.assertEqual(
            err,
            "pasteplain: 15 fixes (quotes 6, dashes 6, spaces 1, invisible 1, ellipsis 1)\n",
        )

    def test_stdin_cleaned_text(self):
        code, out, err = run_cli([], "say \u201chi\u201d\r\n".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(out, b'say "hi"\r\n')
        self.assertEqual(err, "")

    def test_stdin_dash_is_standard_input(self):
        code, out, _ = run_cli(["-"], "a\u2014b".encode("utf-8"))
        self.assertEqual((code, out), (0, b"a--b"))

    def test_report_on_stderr(self):
        code, out, err = run_cli(["--report"], "a\u2014b".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(out, b"a--b")
        self.assertEqual(err, "pasteplain: 1 fix (dashes 1)\n")

    def test_report_warns_about_bidi(self):
        code, out, err = run_cli(["--report"], "x\u202ey".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(out, b"xy")
        self.assertIn("pasteplain: 1 fix (bidi 1)\n", err)
        self.assertIn("warning: removed 1 hidden or bidirectional", err)

    def test_report_clean_input(self):
        code, out, err = run_cli(["--report"], b"nothing to do\n")
        self.assertEqual(code, 0)
        self.assertEqual(out, b"nothing to do\n")
        self.assertEqual(err, "pasteplain: clean\n")

    def test_json_output(self):
        code, out, err = run_cli(["--json"], "\u201cx\u201d\u00a0".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        data = json.loads(out.decode("utf-8"))
        self.assertEqual(
            data,
            {
                "changed": True,
                "total": 3,
                "counts": {"quotes": 2, "spaces": 1},
                "dangerous": False,
                "text": '"x" ',
            },
        )

    def test_em_dash_single_flag(self):
        code, out, _ = run_cli(["--em-dash", "single"], "a\u2014b".encode("utf-8"))
        self.assertEqual((code, out), (0, b"a-b"))

    def test_keep_joiners_flag(self):
        text = "a\u200db".encode("utf-8")
        code, out, _ = run_cli(["--keep-joiners"], text)
        self.assertEqual((code, out), (0, text))
        code, out, err = run_cli(["--keep-joiners", "--report"], text)
        self.assertEqual(err, "pasteplain: clean\n")

    def test_check_clean_stdin(self):
        code, out, err = run_cli(["--check"], b"already clean\n")
        self.assertEqual(code, 0)
        self.assertEqual(out, b"standard input: clean\n")
        self.assertEqual(err, "")

    def test_check_dirty_stdin_exits_one_and_prints_no_text(self):
        code, out, err = run_cli(["--check"], "a\u2014b".encode("utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(out, b"standard input: 1 fix (dashes 1)\n")
        self.assertEqual(err, "")

    def test_check_warns_about_hidden_characters(self):
        code, out, err = run_cli(["--check"], "a\u202eb".encode("utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(out, b"standard input: 1 fix (bidi 1)\n")
        self.assertIn("warning", err)

    def test_check_json_stdin(self):
        code, out, _ = run_cli(["--check", "--json"], "a\u00a0b".encode("utf-8"))
        self.assertEqual(code, 1)
        data = json.loads(out.decode("utf-8"))
        self.assertTrue(data["changed"])
        self.assertEqual(len(data["files"]), 1)
        entry = data["files"][0]
        self.assertEqual(entry["path"], "standard input")
        self.assertTrue(entry["changed"])
        self.assertEqual(entry["total"], 1)
        self.assertEqual(entry["counts"], {"spaces": 1})
        self.assertFalse(entry["dangerous"])

    def test_check_clean_json(self):
        code, out, _ = run_cli(["--check", "--json"], b"ok")
        self.assertEqual(code, 0)
        data = json.loads(out.decode("utf-8"))
        self.assertFalse(data["changed"])
        self.assertEqual(data["files"][0]["path"], "standard input")


class FileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.dirty = self.dir / "dirty.md"
        self.dirty.write_bytes("It\u2019s fine\u2026\n".encode("utf-8"))
        self.clean = self.dir / "clean.txt"
        self.clean.write_bytes(b"plain, with CRLF\r\nand \xc3\xa9 accent\r\n")

    def test_in_place_without_final_newline(self):
        self.dirty.write_bytes("end\u2026".encode("utf-8"))
        self.assertEqual(run_cli(["--in-place", str(self.dirty)]), (0, b"", ""))
        self.assertEqual(self.dirty.read_bytes(), b"end...")

    def test_json_combines_files_in_argument_order(self):
        code, out, err = run_cli(["--json", str(self.dirty), str(self.clean)])
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["text"], "It's fine...\n" + self.clean.read_bytes().decode("utf-8"))
        self.assertEqual(data["counts"], {"quotes": 1, "ellipsis": 1})

    def test_check_stdin_between_files(self):
        code, out, err = run_cli(
            ["--check", str(self.clean), "-", str(self.dirty)], "a\u2014b".encode("utf-8")
        )
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(
            out.decode("utf-8").splitlines(),
            [
                f"{self.clean}: clean",
                "standard input: 1 fix (dashes 1)",
                f"{self.dirty}: 2 fixes (quotes 1, ellipsis 1)",
            ],
        )

    def test_multiple_files_to_stdout(self):
        code, out, err = run_cli(
            ["--report", str(self.clean), str(self.dirty)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            out, b"plain, with CRLF\r\nand \xc3\xa9 accent\r\nIt's fine...\n"
        )
        self.assertEqual(err, "pasteplain: 2 fixes (quotes 1, ellipsis 1)\n")

    def test_stdin_is_not_read_when_files_are_given(self):
        class ExplodingStdin(io.BytesIO):
            def read(self, *args):  # pragma: no cover - must not run
                raise AssertionError("stdin should not be read")

        out = io.BytesIO()
        err = io.StringIO()
        code = run(
            [str(self.clean)], stdin=ExplodingStdin(), out=out, err=err
        )
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), self.clean.read_bytes())
        self.assertEqual(err.getvalue(), "")

    def test_check_multiple_files(self):
        code, out, err = run_cli(
            ["--check", str(self.clean), str(self.dirty)]
        )
        self.assertEqual(code, 1)
        self.assertEqual(
            out,
            (
                f"{self.clean}: clean\n"
                f"{self.dirty}: 2 fixes (quotes 1, ellipsis 1)\n"
            ).encode("utf-8"),
        )
        self.assertEqual(err, "")
        # --check never modifies files.
        self.assertEqual(
            self.dirty.read_bytes(), "It\u2019s fine\u2026\n".encode("utf-8")
        )

    def test_check_json_multiple_files(self):
        code, out, _ = run_cli(
            ["--check", "--json", str(self.clean), str(self.dirty)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out.decode("utf-8"))
        self.assertTrue(data["changed"])
        self.assertEqual(
            [entry["path"] for entry in data["files"]],
            [str(self.clean), str(self.dirty)],
        )
        self.assertEqual(
            [entry["changed"] for entry in data["files"]], [False, True]
        )

    def test_in_place_rewrites_only_changed_files(self):
        clean_before = self.clean.read_bytes()
        code, out, err = run_cli(
            ["--in-place", "--report", str(self.clean), str(self.dirty)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(out, b"")
        self.assertEqual(
            err,
            f"{self.clean}: clean\n"
            f"{self.dirty}: 2 fixes (quotes 1, ellipsis 1)\n",
        )
        self.assertEqual(self.clean.read_bytes(), clean_before)
        self.assertEqual(self.dirty.read_bytes(), b"It's fine...\n")
        code, out, _ = run_cli(["--check", str(self.clean), str(self.dirty)])
        self.assertEqual(code, 0)
        code, _, err = run_cli(["-i", "--report", str(self.dirty)])
        self.assertEqual((code, err), (0, f"{self.dirty}: clean\n"))

    def test_in_place_strips_bom_and_keeps_crlf(self):
        path = self.dir / "bom.txt"
        path.write_bytes(b"\xef\xbb\xbfkey: value\r\nnext\r\n")
        code, out, err = run_cli(["--in-place", str(path)])
        self.assertEqual((code, out, err), (0, b"", ""))
        self.assertEqual(path.read_bytes(), b"key: value\r\nnext\r\n")

    def test_in_place_requires_files(self):
        code, out, err = run_cli(["--in-place"])
        self.assertEqual(code, 2)
        self.assertEqual(out, b"")
        self.assertEqual(
            err, "pasteplain: error: --in-place needs at least one file\n"
        )

    def test_in_place_rejects_stdin(self):
        code, _, err = run_cli(["--in-place", "-"])
        self.assertEqual(code, 2)
        self.assertEqual(
            err,
            "pasteplain: error: --in-place cannot be used with standard input\n",
        )

    def test_check_and_in_place_conflict(self):
        code, _, err = run_cli(["--check", "--in-place", str(self.clean)])
        self.assertEqual(code, 2)
        self.assertIn("--check and --in-place cannot be combined", err)

    def test_in_place_and_json_conflict(self):
        code, _, err = run_cli(["--in-place", "--json", str(self.clean)])
        self.assertEqual(code, 2)
        self.assertIn("--in-place and --json cannot be combined", err)

    def test_missing_file(self):
        missing = str(self.dir / "missing.txt")
        code, out, err = run_cli([missing])
        self.assertEqual(code, 2)
        self.assertEqual(out, b"")
        self.assertEqual(
            err, f"pasteplain: error: {missing}: no such file\n"
        )

    def test_directory_as_file(self):
        code, _, err = run_cli([str(self.dir)])
        self.assertEqual(code, 2)
        self.assertIn("is a directory", err)

    def test_invalid_utf8_file(self):
        bad = self.dir / "bad.txt"
        bad.write_bytes(b"\xff\xfe\x00")
        code, out, err = run_cli([str(bad)])
        self.assertEqual(code, 2)
        self.assertEqual(out, b"")
        self.assertIn("not valid UTF-8", err)


class ErrorTests(unittest.TestCase):
    def test_invalid_utf8_stdin(self):
        code, out, err = run_cli([], b"\xff\xfe")
        self.assertEqual(code, 2)
        self.assertEqual(out, b"")
        self.assertTrue(
            err.startswith("pasteplain: error: standard input: not valid UTF-8")
        )

    def test_unknown_option(self):
        code, _, err = run_cli(["--bogus"])
        self.assertEqual(code, 2)
        self.assertIn("pasteplain: error:", err)
        self.assertIn("--bogus", err)

    def test_help_returns_zero(self):
        # argparse prints help to the real stdout, which the test captures.
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code, out, err = run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertEqual(out, b"")
        self.assertEqual(err, "")
        self.assertIn("usage: pasteplain", buffer.getvalue())

    def test_version_returns_zero(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code, _, _ = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(buffer.getvalue().strip(), "pasteplain 1.0.0")


if __name__ == "__main__":
    unittest.main()
