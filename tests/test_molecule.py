# SPDX-License-Identifier: AGPL-3.0-or-later
"""Controller-only checks for deployment harness safeguards."""

import os
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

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

    def test_inventory_secrets_survive_repeated_preparation(self):
        spec = importlib.util.spec_from_file_location("fluxer_harness", ROOT / "molecule/mash/harness.py")
        harness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(harness)
        with TemporaryDirectory() as directory:
            state = Path(directory)
            key = state / "key"
            key.touch()
            env = dict(
                FLUXER_TEST_CONFIRM="disposable-vm",
                FLUXER_TEST_HOST="192.0.2.100",
                FLUXER_TEST_KEY=str(key),
                MOLECULE_EPHEMERAL_DIRECTORY=str(state),
            )
            # Mock every external command: this test must never deploy or fetch anything.
            with patch.dict(os.environ, env), patch.object(harness, "run"):
                harness.prepare()
                variables = state / "mash-checkout/inventory/host_vars/fluxer-molecule/vars.yml"
                before = yaml.safe_load(variables.read_text())
                harness.prepare()
                after = yaml.safe_load(variables.read_text())
            for name in ["postgres_connection_password", "mash_playbook_generic_secret_key"]:
                self.assertGreaterEqual(len(before[name]), 32)
                self.assertEqual(before[name], after[name])
            self.assertEqual(after["fluxer_container_http_host_bind_port"], "127.0.0.1:18080")
            self.assertFalse(after["fluxer_livekit_enabled"])


if __name__ == "__main__":
    unittest.main()
