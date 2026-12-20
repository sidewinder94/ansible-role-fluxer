# SPDX-License-Identifier: AGPL-3.0-or-later
"""Controller-only tests: no task execution, Docker access, or target connection."""

from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess
import unittest

from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template


ROOT = Path(__file__).resolve().parents[1]


def trusted(value):
    if isinstance(value, str):
        return trust_as_template(value)
    if isinstance(value, dict):
        return {key: trusted(item) for key, item in value.items()}
    if isinstance(value, list):
        return [trusted(item) for item in value]
    return value


class TemplatesTest(unittest.TestCase):
    def variables(self, **overrides):
        variables = DataLoader().load_from_file(str(ROOT / "defaults/main.yml"))
        variables.update(
            fluxer_hostname="chat.example.com",
            fluxer_database_hostname="mash-postgres",
            fluxer_database_password="test-secret",
        )
        variables.update(overrides)
        return trusted(variables)

    def render(self, path, **overrides):
        templar = Templar(variables=self.variables(**overrides))
        result = templar.template(
            trust_as_template((ROOT / "templates" / path).read_text()),
            escape_backslashes=False,
        )
        self.assertNotIn("{{", result)
        return result

    def validation_failures(self, **overrides):
        """Evaluate assert expressions directly without running Ansible tasks."""
        variables = self.variables(**overrides)
        failures = []
        tasks = DataLoader().load_from_file(str(ROOT / "tasks/validate_config.yml"))
        for task in tasks:
            local = dict(variables)
            local.update(trusted(task.get("vars", {})))
            templar = Templar(variables=local)
            items = templar.template(trusted(task["loop"])) if "loop" in task else [None]
            for item in items:
                local["item"] = item
                templar = Templar(variables=local)
                for expression in task["ansible.builtin.assert"]["that"]:
                    if not templar.evaluate_expression(trust_as_template(expression)):
                        failures.append(str(expression))
        return failures

    def test_defaults(self):
        self.assertEqual(self.validation_failures(), [])
        env = self.render("env.j2")
        self.assertIn("FLUXER_POSTGRES_URL=postgres://fluxer:test-secret@mash-postgres:5432/fluxer?sslmode=disable", env)
        self.assertIn("FLUXER_EDGE_MODE=proxy", env)
        self.assertIn("FLUXER_LIVEKIT_ENABLED=true", env)
        self.assertNotIn("FLUXER_SETUP_TOKEN=", env)
        unit = self.render("systemd/fluxer.service.j2")
        self.assertIn("-p 7881:7881/tcp", unit)
        self.assertIn("-p 7882:7882/udp", unit)
        self.assertNotIn("-p 8080", unit)
        self.assertIn("--user=65532:65532", unit)
        self.assertIn("TimeoutStopSec=160", unit)

    def test_disable_livekit(self):
        self.assertIn("FLUXER_LIVEKIT_ENABLED=false", self.render("env.j2", fluxer_livekit_enabled=False))
        unit = self.render("systemd/fluxer.service.j2", fluxer_livekit_enabled=False)
        self.assertNotIn("-p 7881", unit)
        self.assertNotIn("-p 7882", unit)

    def test_credentials_and_ipv6(self):
        env = self.render("env.j2", fluxer_database_username="user/name", fluxer_database_password="p@ss:/?# %", fluxer_database_hostname="2001:db8::1")
        self.assertIn("user%2Fname:p%40ss%3A%2F%3F%23%20%25@[2001:db8::1]", env)

    def test_single_hostname_router(self):
        for enabled in [True, False]:
            labels = self.render("labels.j2", fluxer_livekit_enabled=enabled)
            self.assertIn("routers.fluxer.rule=Host(`chat.example.com`)", labels)
            self.assertEqual(labels.count(".rule="), 1)
            self.assertNotIn("routers.fluxer-livekit", labels)

    def test_mash_wiring(self):
        variables = self.variables()
        variables.update(trusted(dict(
            mash_playbook_service_identifier_prefix="mash-",
            mash_playbook_service_base_directory_name_prefix="",
            mash_playbook_base_path="/mash",
            mash_playbook_uid=991,
            mash_playbook_gid=991,
            mash_playbook_generic_secret_key="test-key",
            mash_playbook_reverse_proxyable_services_additional_network="mash-traefik",
            mash_playbook_traefik_labels_enabled=True,
            mash_playbook_reverse_proxy_traefik_middleware_compession_enabled=False,
            postgres_enabled=True,
            postgres_identifier="mash-postgres",
            postgres_connection_hostname="mash-postgres",
            postgres_connection_port=5432,
            postgres_container_network="mash-postgres",
            traefik_entrypoint_primary="web-secure",
            traefik_certResolver_primary="default",
        )))
        component = ROOT / "examples/mash/components/fluxer"
        for file in ["wiring.yml", "with/postgres.yml", "with/traefik.yml"]:
            variables.update(trusted(DataLoader().load_from_file(str(component / file))))
        variables["fluxer_enabled"] = True
        templar = Templar(variables=variables)
        self.assertEqual(templar.template(variables["fluxer_container_additional_networks"]), ["mash-traefik", "mash-postgres"])
        self.assertEqual(templar.template(variables["fluxer_systemd_required_services_list_auto"]), ["mash-postgres.service"])
        injected = DataLoader().load_from_file(str(component / "component.yml"))["inject"]
        self.assertTrue(templar.template(trusted(injected["postgres"]["managed_databases"][0]["when"])))
        variables["fluxer_database_hostname"] = "external.example.com"
        templar = Templar(variables=variables)
        self.assertFalse(templar.template(trusted(injected["postgres"]["managed_databases"][0]["when"])))
        self.assertEqual(templar.template(variables["fluxer_container_additional_networks"]), ["mash-traefik"])

    def test_proxy_and_advanced_settings(self):
        env = self.render("env.j2", fluxer_public_port=8443, fluxer_livekit_node_ip="203.0.113.10", fluxer_environment_variables_additional_variables={"FLUXER_SEARCH_ENGINE": "none", "FLUXER_UNFURL_ENABLED": False})
        self.assertIn("FLUXER_PUBLIC_ORIGIN=https://chat.example.com:8443", env)
        self.assertIn("FLUXER_LIVEKIT_USE_EXTERNAL_IP=false", env)
        self.assertIn("FLUXER_SEARCH_ENGINE=none", env)
        self.assertIn("FLUXER_UNFURL_ENABLED=false", env)
        labels = self.render("labels.j2", fluxer_container_labels_traefik_enabled=False)
        self.assertEqual(labels.strip(), "traefik.enable=false")
        unit = self.render("systemd/fluxer.service.j2", fluxer_container_additional_networks_custom=["proxy"], fluxer_container_http_host_bind_port="127.0.0.1:8080")
        self.assertIn("network connect proxy fluxer", unit)
        self.assertIn("-p 127.0.0.1:8080:8080", unit)

    def test_reject_unsafe_configuration(self):
        for overrides in [
            {"fluxer_hostname": "https://chat.example.com/path"},
            {"fluxer_uid": "0"},
            {"fluxer_base_path": "/"},
            {"fluxer_base_path": "/mash/../etc"},
            {"fluxer_container_network": "host"},
            {"fluxer_database_password": ""},
            {"fluxer_container_stop_grace_time_seconds": 10},
            {"fluxer_email_smtp_password": "bad\nvalue"},
            {"fluxer_environment_variables_additional_variables": {"FLUXER_POSTGRES_URL": ""}},
            {"fluxer_environment_variables_additional_variables": {"INVALID-NAME": "value"}},
        ]:
            with self.subTest(overrides=overrides):
                self.assertTrue(self.validation_failures(**overrides))

    def test_unit_cleanup_shell_syntax(self):
        unit = self.render("systemd/fluxer.service.j2")
        line = next(line for line in unit.splitlines() if line.startswith("ExecStartPre=/bin/sh"))
        script = re.fullmatch(r"ExecStartPre=/bin/sh -c '(.*)'", line).group(1)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cleanup.sh"
            path.write_text(script)
            subprocess.run(["/bin/sh", "-n", str(path)], check=True)

    def test_staleness_expression(self):
        tasks = DataLoader().load_from_file(str(ROOT / "tasks/util/determine_container_staleness.yml"))
        expression = trusted(tasks[-1]["ansible.builtin.set_fact"]["fluxer_container_stale"])
        for running, image, modified, expected in [
            (False, "old", 200, False),
            (True, "current", 50, False),
            (True, "old", 50, True),
            (True, "current", 200, True),
        ]:
            with self.subTest(running=running, image=image, modified=modified):
                variables = dict(
                    fluxer_container_staleness_container_running=running,
                    fluxer_container_staleness_container_image_id=image,
                    fluxer_container_staleness_container_created_timestamp=100,
                    fluxer_container_staleness_image_inspect_result={"rc": 0, "stdout": "current"},
                    fluxer_container_staleness_file_stat_results={"results": [{"stat": {"exists": True, "mtime": modified}}]},
                )
                self.assertEqual(Templar(variables=variables).template(expression), expected)

    def test_staleness_missing_container(self):
        tasks = DataLoader().load_from_file(str(ROOT / "tasks/util/determine_container_staleness.yml"))
        expression = trusted(tasks[-1]["ansible.builtin.set_fact"]["fluxer_container_stale"])
        self.assertFalse(Templar(variables={"fluxer_container_staleness_container_running": False}).template(expression))


if __name__ == "__main__":
    unittest.main()
