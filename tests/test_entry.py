"""Unit tests for the make.fun out-of-office entry writer.

Uses TemporaryDirectory and patch.dict; never writes to real /output.
All temp files live inside TemporaryDirectory; /output is never touched.
"""

import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from main import write_entry, ONE_LINER


class TestEntryContent(unittest.TestCase):
    """ONE_LINER exact content, nonblank, 1-160 chars, no CR/LF."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.td.cleanup()

    def test_one_liner_exact_content(self):
        """write_entry must produce the exact ONE_LINER."""
        write_entry(ONE_LINER, output_dir=self.td.name)
        with open(os.path.join(self.td.name, "entry.txt"), "r", encoding="utf-8") as f:
            content = f.read()
        self.assertEqual(content, ONE_LINER)

    def test_one_liner_nonblank(self):
        """write_entry must reject blank/whitespace-only lines."""
        with patch.dict(os.environ, {}, clear=True):
            with self.subTest("whitespace rejected"):
                with self.assertRaises(ValueError) as ctx:
                    write_entry("   ", output_dir=self.td.name)
                self.assertIn("nonblank", ctx.exception.args[0])

    def test_one_liner_1_160_chars(self):
        """write_entry must accept 1-160 char lines and reject others."""
        with self.subTest("1-char line accepted"):
            short = "A"
            with patch.dict(os.environ, {}, clear=True):
                write_entry(short, output_dir=self.td.name)
            with open(os.path.join(self.td.name, "entry.txt"), "r") as f:
                self.assertEqual(f.read(), short)

        with self.subTest("161-char line rejected"):
            long_line = "A" * 161
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError) as ctx:
                    write_entry(long_line, output_dir=self.td.name)
                self.assertIn("1–160", ctx.exception.args[0])

        with self.subTest("0-char line rejected"):
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError) as ctx:
                    write_entry("", output_dir=self.td.name)
                self.assertIn("1–160", ctx.exception.args[0])

    def test_no_cr_lf(self):
        """write_entry must reject lines with CR or LF."""
        with self.subTest("embedded newline rejected"):
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError) as ctx:
                    write_entry("hello" + os.linesep + "world", output_dir=self.td.name)
                self.assertIn("nonblank", ctx.exception.args[0])

        with self.subTest("carriage return rejected"):
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError) as ctx:
                    write_entry("hello" + "\r" + "world", output_dir=self.td.name)
                self.assertIn("nonblank", ctx.exception.args[0])

    def test_exact_utf8_bytes(self):
        """Entry must be valid UTF-8; read back must match exact bytes."""
        with patch.dict(os.environ, {}, clear=True):
            write_entry(ONE_LINER, output_dir=self.td.name)
        with open(os.path.join(self.td.name, "entry.txt"), "rb") as f:
            raw = f.read()
        with open(os.path.join(self.td.name, "entry.txt"), "r", encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(raw.decode("utf-8"), text)
        self.assertEqual(len(raw), len(text))


class TestOutputPrecedence(unittest.TestCase):
    """MAKEFUN_OUTPUT_DIR precedence over OUTPUT_DIR > /output."""

    def setUp(self):
        self.td1 = tempfile.TemporaryDirectory(prefix="makefun_o1_")
        self.td2 = tempfile.TemporaryDirectory(prefix="makefun_o2_")

    def tearDown(self):
        self.td1.cleanup()
        self.td2.cleanup()

    def test_makefun_output_dir_precedence(self):
        """MAKEFUN_OUTPUT_DIR takes precedence over OUTPUT_DIR and /output."""
        fallback_dir = self.td2.name
        with patch.dict(os.environ, {
            "MAKEFUN_OUTPUT_DIR": self.td1.name,
            "OUTPUT_DIR": fallback_dir,
        }, clear=True):
            write_entry(ONE_LINER)
        self.assertTrue(os.path.isfile(os.path.join(self.td1.name, "entry.txt")))
        self.assertFalse(os.path.exists(os.path.join(fallback_dir, "entry.txt")))

    def test_output_dir_fallback(self):
        """OUTPUT_DIR is used when MAKEFUN_OUTPUT_DIR is absent."""
        with patch.dict(os.environ, {"OUTPUT_DIR": self.td1.name}, clear=True):
            write_entry(ONE_LINER)
        self.assertTrue(os.path.isfile(os.path.join(self.td1.name, "entry.txt")))

    def test_output_dir_creates_custom_dir(self):
        """OUTPUT_DIR creates a custom directory when it does not exist."""
        new_dir = os.path.join(self.td2.name, "created")
        self.assertFalse(os.path.exists(new_dir))
        with patch.dict(os.environ, {"OUTPUT_DIR": new_dir}, clear=True):
            write_entry(ONE_LINER)
        self.assertTrue(os.path.isdir(new_dir))
        self.assertTrue(os.path.isfile(os.path.join(new_dir, "entry.txt")))

class TestMissingOutput(unittest.TestCase):
    """/output-missing behavior by patching main.os.path.isdir only for '/output'."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory(prefix="makefun_missing_")

    def tearDown(self):
        self.td.cleanup()

    def test_output_missing_raises_only_for_output(self):
        """Missing grader-provided /output raises without creating or modifying it."""
        with patch.dict(os.environ, {}, clear=True):
            with patch("main.os.path.isdir", side_effect=lambda path: False if path == "/output" else True):
                with self.assertRaises(FileNotFoundError) as ctx:
                    write_entry(ONE_LINER)
                self.assertIn("/output", str(ctx.exception))
        self.assertTrue(os.path.isdir("/output"))

class TestAtomicWrite(unittest.TestCase):
    """mode 0644 and .entry.tmp absent after success; atomic failure preserves old entry."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory(prefix="makefun_atomic_")

    def tearDown(self):
        self.td.cleanup()

    def test_mode_0644(self):
        """Entry file must have mode 0644 after chmod."""
        with patch.dict(os.environ, {}, clear=True):
            write_entry(ONE_LINER, output_dir=self.td.name)
        entry_path = os.path.join(self.td.name, "entry.txt")
        mode = os.stat(entry_path).st_mode & 0o777
        self.assertEqual(mode, 0o644)

    def test_temp_file_absent_after_success(self):
        """Temp file .entry.tmp must not remain after successful write."""
        tmp_path = os.path.join(self.td.name, ".entry.tmp")
        self.assertFalse(os.path.exists(tmp_path))
        with patch.dict(os.environ, {}, clear=True):
            write_entry(ONE_LINER, output_dir=self.td.name)
        self.assertFalse(os.path.exists(tmp_path))

    def test_atomic_failure_preserves_old_entry(self):
        """On os.replace failure, old entry.txt remains and .entry.tmp is removed."""
        entry_path = os.path.join(self.td.name, "entry.txt")
        with open(entry_path, "wb") as f:
            f.write(b"KEEP")

        with patch("main.os.replace", side_effect=OSError("simulated failure")):
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(OSError):
                    write_entry(ONE_LINER, output_dir=self.td.name)
            # Old entry.txt must still exist unchanged
            with open(entry_path, "rb") as f:
                self.assertEqual(f.read(), b"KEEP")
        # Temp file must be cleaned up
        tmp_path = os.path.join(self.td.name, ".entry.tmp")
        self.assertFalse(os.path.exists(tmp_path))


class TestDeterminism(unittest.TestCase):
    """deterministic output on repeated writes."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory(prefix="makefun_det_")

    def tearDown(self):
        self.td.cleanup()

    def test_deterministic_repeated_writes(self):
        """Writing the same line twice must produce byte-identical output."""
        with patch.dict(os.environ, {}, clear=True):
            write_entry(ONE_LINER, output_dir=self.td.name)
        with open(os.path.join(self.td.name, "entry.txt"), "rb") as f:
            first = f.read()
        write_entry(ONE_LINER, output_dir=self.td.name)
        with open(os.path.join(self.td.name, "entry.txt"), "rb") as f:
            second = f.read()
        self.assertEqual(first, second)


class TestEndToEndSubprocess(unittest.TestCase):
    """End-to-end: main.py with MAKEFUN_OUTPUT_DIR -> exact bytes, no stdout/stderr."""

    def test_subprocess_with_makefun_output_dir(self):
        """main.py run with MAKEFUN_OUTPUT_DIR produces correct entry.txt."""
        td = tempfile.mkdtemp(prefix="makefun_e2e_")
        try:
            env = os.environ.copy()
            env["MAKEFUN_OUTPUT_DIR"] = td
            env.pop("OUTPUT_DIR", None)

            result = subprocess.run(
                ["python3", "main.py"],
                capture_output=True,
                text=True,
                timeout=30,
                env=env,
            )
            self.assertEqual(result.stdout, "",
                             f"Expected no stdout, got: {result.stdout!r}")
            self.assertEqual(result.stderr, "",
                             f"Expected no stderr, got: {result.stderr!r}")

            entry_path = os.path.join(td, "entry.txt")
            self.assertTrue(os.path.isfile(entry_path),
                           "entry.txt must exist in MAKEFUN_OUTPUT_DIR")

            with open(entry_path, "rb") as f:
                content = f.read()

            self.assertEqual(content, ONE_LINER.encode("utf-8"))
            self.assertEqual(len(content), len(ONE_LINER))
        finally:
            import shutil
            shutil.rmtree(td, ignore_errors=True)