# SPDX-License-Identifier: AGPL-3.0-or-later
"""Controller harness for an explicitly authorized, pre-existing disposable VM."""

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
MASH_REVISION = "f2e98ad0cd166ae6c3026431a2231fa7476a9329"


def settings():
    if os.environ.get("FLUXER_TEST_CONFIRM") != "disposable-vm":
        raise SystemExit("Require FLUXER_TEST_CONFIRM=disposable-vm; never use production.")
    host = os.environ.get("FLUXER_TEST_HOST", "")
    key = Path(os.environ.get("FLUXER_TEST_KEY", "/nonexistent")).expanduser()
    if not host or host in {"localhost", "127.0.0.1", "::1"} or not key.is_file():
        raise SystemExit("Require a dedicated VM address and existing FLUXER_TEST_KEY.")
    state = os.environ.get("MOLECULE_EPHEMERAL_DIRECTORY")
    if not state:
        raise SystemExit("Run through Molecule: missing MOLECULE_EPHEMERAL_DIRECTORY.")
    return host, key.resolve(), Path(state) / "mash-checkout"


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def write_yaml(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False))


def prepare():
    host, key, checkout = settings()
    if not checkout.exists():
        run("git", "clone", "https://github.com/mother-of-all-self-hosting/mash-playbook.git", str(checkout))
    run("git", "checkout", "--detach", MASH_REVISION, cwd=checkout)
    inventory = checkout / "inventory"
    component = inventory / "components/fluxer"
    shutil.copytree(ROOT / "examples/mash/components/fluxer", component, dirs_exist_ok=True)
    (component / "requirements.yml").unlink()
    role = component / "roles/fluxer"
    for directory in ["defaults", "meta", "tasks", "templates"]:
        shutil.copytree(ROOT / directory, role / directory, dirs_exist_ok=True)
    config = yaml.safe_load((component / "component.yml").read_text())
    config["setup"] = {"priority": 1000, "entry": [{"role": "./roles/fluxer"}]}
    write_yaml(component / "component.yml", config)
    write_yaml(inventory / "hosts", {
        "mash_servers": {"hosts": {"fluxer-molecule": {
            "ansible_host": host,
            "ansible_user": os.environ.get("FLUXER_TEST_USER", "debian"),
            "ansible_port": int(os.environ.get("FLUXER_TEST_PORT", "22")),
            "ansible_ssh_private_key_file": str(key),
            "ansible_python_interpreter": "/usr/bin/python3",
        }}}
    })
    variables_path = inventory / "host_vars/fluxer-molecule/vars.yml"
    existing = yaml.safe_load(variables_path.read_text()) if variables_path.exists() else {}
    write_yaml(variables_path, {
        "mash_playbook_generic_secret_key": existing.get("mash_playbook_generic_secret_key", secrets.token_hex(32)),
        "mash_playbook_docker_installation_enabled": True,
        "devture_docker_sdk_for_python_installation_enabled": True,
        "mash_playbook_reverse_proxy_type": "none",
        "exim_relay_enabled": False,
        "postgres_enabled": True,
        "postgres_connection_password": existing.get("postgres_connection_password", secrets.token_hex(32)),
        "fluxer_enabled": True,
        "fluxer_hostname": "fluxer.test",
        "fluxer_scheme": "http",
        "fluxer_public_port": 18080,
        "fluxer_container_http_host_bind_port": "127.0.0.1:18080",
        "fluxer_livekit_enabled": False,
    })
    variables_path.chmod(0o600)
    run(sys.executable, "bin/optimize.py", "--components-path", "components",
        "--inventory-path", "inventory", "--playbook-path", ".",
        "--dst-requirements-yml-path", "requirements.yml",
        "--dst-setup-yml-path", "setup.yml",
        "--dst-group-vars-path", "group_vars/mash_servers", cwd=checkout)
    run("ansible-galaxy", "role", "install", "-r", "requirements.yml", "-p", "roles/galaxy", cwd=checkout)
    run("ansible-galaxy", "collection", "install", "-r", str(ROOT / "requirements.yml"), cwd=checkout)
    (checkout / ".fluxer-test-prepared").write_text(json.dumps({"host": host, "key": str(key)}))


def converge():
    host, key, checkout = settings()
    marker = checkout / ".fluxer-test-prepared"
    if not marker.exists() or json.loads(marker.read_text()) != {"host": host, "key": str(key)}:
        raise SystemExit("Run molecule prepare for this exact VM/key before converging.")
    # Check the guest marker on EVERY deployment, including direct molecule converge.
    run("ansible", "fluxer-molecule", "-i", "inventory/hosts", "--become",
        "-m", "ansible.builtin.command", "-a", "test -f /etc/fluxer-molecule-test", cwd=checkout)
    run("ansible-playbook", "-i", "inventory/hosts", "setup.yml", "--become",
        "--tags", "install-all,start", cwd=checkout)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "converge"])
    arguments = parser.parse_args()
    {"prepare": prepare, "converge": converge}[arguments.action]()
