"""Every requirement in SPEC.md is covered by a tagged test, and every tag names a requirement.

Run: python3 tests/test_spec_trace.py
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSpecTrace(unittest.TestCase):
    def test_every_requirement_is_covered(self):
        # covers: R14
        p = subprocess.run([sys.executable, os.path.join("tools", "spec_trace.py"), "SPEC.md", "tests"],
                           capture_output=True, text=True, timeout=60, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("spec-trace: GREEN requirements covered", p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
