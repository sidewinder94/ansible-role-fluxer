# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check that Renovate detects the role's actual version pin without deployment."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RenovateTest(unittest.TestCase):
    def test_extract_fluxer_version(self):
        config = json.loads((ROOT / ".github/renovate.json").read_text())
        manager = config["customManagers"][0]
        self.assertEqual(config["enabledManagers"], ["custom.regex"])
        self.assertFalse(config["automerge"])
        self.assertEqual(manager["managerFilePatterns"], [r"/^defaults/main\.yml$/"])
        # This pattern uses only syntax shared by Python and RE2, except named groups.
        pattern = re.sub(r"\(\?<([A-Za-z]+)>", r"(?P<\1>", manager["matchStrings"][0])
        defaults = (ROOT / "defaults/main.yml").read_text()
        matches = list(re.finditer(pattern, defaults))
        self.assertEqual(len(matches), 1)
        dependency = matches[0].groupdict()
        self.assertEqual(dependency["datasource"], "docker")
        self.assertEqual(dependency["depName"], "ghcr.io/fluxerapp/fluxer")
        self.assertEqual(dependency["versioning"], "loose")
        self.assertRegex(dependency["currentValue"], r"^[0-9]{4}\.[0-9]+\.[0-9]+$")
        # Ensure updates retain the annotation and remain detectable on the next run.
        updated = defaults.replace(
            f"fluxer_version: {dependency['currentValue']}",
            "fluxer_version: 2027.101.123456",
        )
        self.assertEqual(re.search(pattern, updated).group("currentValue"), "2027.101.123456")


if __name__ == "__main__":
    unittest.main()
