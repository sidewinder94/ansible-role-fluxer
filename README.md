<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Ansible role for Fluxer

Run [Fluxer](https://github.com/fluxerapp/fluxer), a self-hosted chat application with voice and video, using the conventions of the [MASH playbook](https://github.com/mother-of-all-self-hosting/mash-playbook).

## Features

- Official, version-pinned all-in-one image (`ghcr.io/fluxerapp/fluxer`, with the version in `defaults/main.yml`), managed by systemd rather than Docker Compose.
- **MASH PostgreSQL by default**, with a dedicated database and user registered by the supplied component. No bundled PostgreSQL server is started.
- Traefik labels and private container networks; Fluxer's internal edge runs in proxy mode.
- **Voice and video enabled by default**. Set `fluxer_livekit_enabled: false` to disable them and remove both media port mappings.
- Persistent uploads, search data and generated secrets, restrictive file permissions, non-root execution, dropped capabilities, and a 130-second shutdown grace period.
- MASH-compatible setup/install tags, automatic restart detection, and non-destructive disable/uninstall.

## Requirements

Use Ansible Core 2.19+, the `community.docker` collection, Docker, and a Linux host running systemd. Fluxer's image supports amd64 and arm64. Upstream recommends at least 2 CPU cores, 2 GB RAM and 20 GB free disk for a small instance. PostgreSQL must be version 14 or newer; allow room for approximately 39 additional database connections with Fluxer's default pools.

Fluxer requires its own hostname, such as `chat.example.com`; hosting under `/fluxer` is not supported. The role assumes PostgreSQL and any additional container networks already exist. It does not install Docker, PostgreSQL, or a reverse proxy.

## Using with MASH

See [MASH integration](docs/mash-integration.md) for the ready-to-copy component and installation instructions. The minimal inventory configuration is:

```yaml
fluxer_enabled: true
fluxer_hostname: chat.example.com
```

MASH supplies the shared UID/GID, base directory, database hostname, deterministic database password, database creation, network attachments, Traefik entrypoint/certificate resolver, and service-manager registration. You must install the supplied component for database creation and lifecycle management; adding only the role to an existing playbook is not sufficient.

See [configuration and operation](docs/configuring-fluxer.md) for voice/video, email, backups, advanced settings and upgrades.

Using Cloudflare? See [Cloudflare and LiveKit networking](docs/cloudflare.md). Web and signalling share one proxied hostname. Media traffic needs a direct path to the advertised server IP, with no additional Traefik router.

Protecting Fluxer with CrowdSec? See [CrowdSec integration](docs/crowdsec.md) and [`examples/crowdsec/`](examples/crowdsec/) for the Traefik acquisition, Fluxer parser, scenarios, whitelists, profile, and remediation setup.

## Standalone use

Install the collection with `ansible-galaxy collection install -r requirements.yml`. Supply an existing PostgreSQL database and either a reverse proxy network or a published HTTP port:

```yaml
fluxer_hostname: chat.example.com
fluxer_database_hostname: postgres.example.internal
fluxer_database_password: "{{ vault_fluxer_database_password }}"
fluxer_container_labels_traefik_enabled: false
fluxer_container_http_host_bind_port: 127.0.0.1:8080
```

The role writes the unit but **does not start or enable it during installation**. Outside MASH, reload systemd and start/enable `fluxer.service` with your playbook after setup; restart it when `fluxer_restart_necessary` is true. MASH handles this through its service manager. Use root/become for setup tasks. Running the role with `fluxer_enabled: false` stops/disables and removes the unit, but preserves all data, support files, images and the external database.

## Validation without deployment

```sh
ansible-galaxy collection install -r requirements.yml
yamllint .
ansible-lint --offline
ansible-playbook -i localhost, tests/syntax.yml --syntax-check
python -m unittest discover -s tests -v
```

The Python tests use Ansible's templating engine directly and evaluate validation expressions without executing any role tasks. They cover MASH database/network wiring, URL-escaped credentials, IPv6 PostgreSQL, disabling LiveKit, single-hostname Traefik routing, restart/staleness detection, advanced environment settings, and unsafe configurations. The syntax-check playbook must **not** be executed without `--syntax-check`. No deployment or runtime test instance is provided; passing these checks does not establish runtime compatibility. GitHub Actions runs the same controller-only checks with Python 3.13.

## Deployment testing with Molecule

The optional `mash` scenario deploys the local role through a real MASH installation on a dedicated VM, with loopback-only HTTP and voice/video disabled. See [testing with Molecule](docs/testing-with-molecule.md) for the KVM/virt-manager setup, required safeguards, and commands. Unlike the checks above, `molecule test -s mash` **executes a deployment**; it is not part of the normal GitHub validation workflow.

## Automated container update PRs

[Renovate](https://github.com/apps/renovate) is configured in [`.github/renovate.json`](.github/renovate.json) to read `fluxer_version` from `defaults/main.yml` and look up published `ghcr.io/fluxerapp/fluxer` image tags. It opens PRs for newer numeric release tags and **does not auto-merge**. Only the Fluxer image pin is monitored; GitHub Actions versions, collection requirements, and example role release tags are not updated by this configuration.

After publishing the repository on GitHub:

1. Install or configure the Renovate GitHub App and grant it access to this repository. For an organization, an administrator may need to approve the installation.
2. Complete any onboarding PR the app opens. Keep GitHub Issues enabled for Renovate's Dependency Dashboard.
3. Review and merge update PRs after the existing validation workflow passes. Check Fluxer's release notes for configuration changes or upgrade requirements; controller-only checks do not test the new image at runtime.

No scheduled GitHub Actions workflow or personal access token is needed when using the hosted app. The bot periodically checks the registry; PRs do not require manual Dependency Dashboard approval. Merging a PR changes the role's default image version only: it does not deploy Fluxer, publish a role release, or update a MASH installation pinned to an older role release. Publish/tag your updated role and bump the consuming playbook's role version separately.

Keep the `# renovate:` annotation immediately above `fluxer_version` so the custom manager can detect the pin. The repository tests verify extraction against the actual defaults file.

## License and attribution

AGPL-3.0-or-later. The role structure, lifecycle tasks, systemd template, labels and staleness detection are adapted from [MASH's Miniflux role](https://github.com/mother-of-all-self-hosting/ansible-role-miniflux) and its [component](https://github.com/mother-of-all-self-hosting/mash-playbook/tree/main/components/miniflux). Their copyright notices are retained. See [UPSTREAM.md](UPSTREAM.md) for the exact reference revisions and Fluxer's deployment sources.
