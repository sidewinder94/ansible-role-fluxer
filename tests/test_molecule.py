# SPDX-License-Identifier: AGPL-3.0-or-later
"""Controller-only checks for deployment harness safeguards."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class MoleculeHarnessTest(unittest.TestCase):
    def test_refuse_unconfirmed_deployment(self):
        env = dict(os.environ, FLUXER_TEST_CONFIRM="", FLUXER_TEST_HOST="")
        for action in ["prepare", "converge"]:
            result = subprocess.run(
                [sys.executable, str(ROOT / "molecule/mash/harness.py"), action],
                env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Require FLUXER_TEST_CONFIRM", result.stderr)

    def test_unmanaged_scenario(self):
        config = yaml.safe_load((ROOT / "molecule/mash/molecule.yml").read_text())
        self.assertFalse(config["driver"]["options"]["managed"])
        self.assertEqual(config["scenario"]["test_sequence"], ["syntax", "prepare", "converge", "verify"])


if __name__ == "__main__":
    unittest.main()
