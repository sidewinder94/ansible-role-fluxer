<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Testing a real MASH installation with Molecule

The `mash` scenario deploys the current local role through a real, revision-pinned MASH checkout on a **pre-existing disposable Debian/Ubuntu VM**. It uses SSH, not the host Docker socket. Molecule does not create, delete, or automatically clean up this VM; manage its lifecycle in virt-manager. The normal GitHub validation workflow remains controller-only and does not run this scenario.

## Prepare the hypervisor and VM

On CachyOS/Arch:

```sh
sudo pacman -Syu --needed qemu-desktop libvirt virt-manager virt-install dnsmasq edk2-ovmf cloud-utils uv
sudo systemctl enable --now libvirtd.service
sudo usermod -aG libvirt "$USER"
```

Log out and back in. Open virt-manager and connect to `QEMU/KVM` using `qemu:///system`. Create a Debian or Ubuntu VM with 2–4 CPUs, 4 GB RAM and a 30 GB disk. Use a libvirt NAT network, not a public bridge, and do not forward ports from your router. If the default network exists but is inactive, start it in virt-manager's network settings. Hardware virtualization must be enabled and `/dev/kvm` available.

The guest needs outbound Internet access for packages/images, SSH, Python 3, and an account with passwordless sudo. Use a dedicated SSH key. Inside the guest, install prerequisites and explicitly mark it as a disposable test target:

```sh
sudo apt-get update
sudo apt-get install -y openssh-server python3 sudo
sudo touch /etc/fluxer-molecule-test
```

Create that marker **only in the disposable VM**, never on your host or production server. Verify SSH access and accept its host key before running tests. The scenario does not disable SSH host-key checking.

## Install controller dependencies

Ansible Core 2.19 supports Python through 3.13, while CachyOS may ship a newer Python. Use a dedicated Python 3.13 environment:

```sh
uv venv --python 3.13 .venv-molecule
uv pip install --python .venv-molecule/bin/python -r molecule/requirements.txt
source .venv-molecule/bin/activate
```

## Run the deployment test

Replace the address, user and key with those of the VM:

```sh
export FLUXER_TEST_HOST=192.168.122.100
export FLUXER_TEST_USER=debian
export FLUXER_TEST_KEY="$HOME/.ssh/fluxer-test"
export FLUXER_TEST_CONFIRM=disposable-vm
molecule test -s mash
```

`FLUXER_TEST_PORT` optionally changes the SSH port. This command **really deploys services**. It refuses to proceed without explicit confirmation and checks the root-owned guest marker before preparation. The controller harness checks the marker again before every deployment. Use only a dedicated VM; confirmation and markers are safeguards, not a security sandbox.

The scenario:

1. Prepares an isolated MASH checkout under Molecule's ephemeral directory, pinned to the reference revision in `molecule/mash/harness.py`.
2. Copies the current local role into an inventory component, retaining its normal database and service-manager injections. It does not fetch a previously published Fluxer role tag.
3. Installs MASH's role dependencies and the required Docker collection on the controller.
4. Runs the generated MASH playbook with `install-all,start`, including Docker, PostgreSQL, Fluxer and the service manager.
5. Verifies readiness, systemd activation, database-network attachment, loopback HTTP exposure, disabled media ports, and an HTTP response.
6. Reruns installation and checks that the unchanged Fluxer container retains its identity.

The generated inventory uses `fluxer.test`, HTTP port **18080 bound only to the guest's loopback**, and `fluxer_livekit_enabled: false`. Traefik and the mail relay are disabled. No public DNS, ACME, Cloudflare, or open media ports are required. The VM needs no public incoming access. Libvirt NAT still permits access from the host and potentially other guests; it is not complete network isolation.

This initial scenario does **not** test Traefik, browser voice/video, registration, upgrades, uninstall preservation, or total playbook task idempotence. The repeated deployment specifically tests Fluxer's conditional-restart behavior; upstream MASH tasks may legitimately report changes.

## Inspect and repeat

The VM is deliberately left running, even after a failed test. To inspect the web page, open an SSH tunnel:

```sh
ssh -i "$FLUXER_TEST_KEY" -N -L 18080:127.0.0.1:18080 "$FLUXER_TEST_USER@$FLUXER_TEST_HOST"
```

Map `fluxer.test` to `127.0.0.1` on your workstation and open `http://fluxer.test:18080`. HTTP is sufficient for this smoke test, but is not suitable for testing browser camera/microphone functionality or production deployment.

Use `molecule converge -s mash` and `molecule verify -s mash` to rerun individual stages after preparation. If you change the local role, rerun `molecule prepare -s mash` first to copy the changes into the test checkout. For a fresh deployment, restore a clean guest snapshot or recreate the disposable VM and prepare again. `molecule destroy` does not destroy an unmanaged VM or uninstall MASH. Remove the VM/disk deliberately in virt-manager when finished.

Only run `molecule syntax -s mash` for a non-deploying scenario syntax check. `molecule test` is not a lint-only command.

The separate `default` scenario runs the controller-only Python tests and never deploys anything. Use `molecule test -s default` for that safe scenario; always specify `-s mash` when intentionally testing deployment. Do not use `--all` unless you intend to deploy the VM scenario too.
