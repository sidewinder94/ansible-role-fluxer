<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Upstream references

Implementation references checked on December 20, 2026:

- Fluxer release `fluxer-release@2026.1220.24258`: official `deploy/docker/compose.yaml`, `deploy/docker/fluxer.env`, `packaging/monolith/Dockerfile`, operator documentation, and `fluxer_native/internal/children/env.go`. In this release, a nonempty `FLUXER_POSTGRES_URL` disables the bundled PostgreSQL child process. The image uses non-root UID/GID 65532, bundles LiveKit and supports amd64/arm64.
- [MASH playbook](https://github.com/mother-of-all-self-hosting/mash-playbook), revision `f2e98ad0cd166ae6c3026431a2231fa7476a9329`: `components/miniflux/`, component developer documentation and inventory extension documentation.
- [MASH Miniflux role](https://github.com/mother-of-all-self-hosting/ansible-role-miniflux), revision `b45832eb411a2e2ae03ba47daebda762a1fe7228`: `defaults/main.yml`, `tasks/{main,install,uninstall}.yml`, `tasks/util/determine_container_staleness.yml`, `templates/labels.j2` and `templates/systemd/miniflux.service.j2`. Copyright attribution is preserved in adapted files.

This role is published at [sidewinder94/ansible-role-fluxer](https://github.com/sidewinder94/ansible-role-fluxer). The supplied MASH component references that repository and currently tracks `main`; pin a published release tag or full commit ID for reproducible installations.
