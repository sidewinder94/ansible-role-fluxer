<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# MASH integration

This role targets MASH's current **component-based** layout, not older playbooks with hand-edited generated `setup.yml` and `group_vars` files. The component lives in [examples/mash/components/fluxer](../examples/mash/components/fluxer).

## Installing the component

1. Use the supplied `examples/mash/components/fluxer/requirements.yml`, which references [sidewinder94/ansible-role-fluxer](https://github.com/sidewinder94/ansible-role-fluxer). It currently tracks `main` because no release tags have been published yet. For reproducible installations, replace `version: main` with a published release tag or a full commit ID.
2. Copy that `fluxer` directory into `inventory/components/fluxer/` in your MASH checkout. Alternatively, maintain it in the playbook's `components/fluxer/` directory. Do not install both: MASH rejects duplicate component names.
3. Set these inventory variables:

   ```yaml
   fluxer_enabled: true
   fluxer_hostname: chat.example.com
   ```

4. Point DNS at your MASH server. Keep MASH's PostgreSQL enabled. If voice/video remains enabled, allow/forward TCP 7881 and UDP 7882 directly to the server; HTTPS signalling goes through Traefik.
5. Use your usual MASH installation command (for example, `just install-all`). MASH generates requirements, setup and group variables from the component, creates the database, installs the role and starts it via the service manager. The role's setup tags are `setup-fluxer` / `setup-all`; install-only tags are `install-fluxer` / `install-all`.

These are deployment instructions for your future MASH instance; the role is not deployed by this repository's validation commands.

For local development without fetching the role from GitHub, copy the role into `inventory/components/fluxer/roles/fluxer/` (only `defaults/`, `meta/`, `tasks/`, and `templates/` are required). Remove the component's `requirements.yml` and add this to `component.yml`:

```yaml
setup:
  priority: 1000
  entry:
    - role: ./roles/fluxer
      tags: [setup-all, setup-fluxer, install-all, install-fluxer]
```

The rest of the component stays unchanged. Role paths beginning with `./` are resolved relative to the component by MASH. MASH already installs the Docker collection; when using another playbook, install this role's collection requirements yourself.

## What the component wires

- `component.yml`: registers the systemd service at priority 2000 and contributes a dedicated database/user to `postgres_managed_databases_auto` only when Fluxer points at the enabled MASH PostgreSQL instance.
- `wiring.yml`: disables Fluxer until inventory enables it, supplies MASH paths and UID/GID, joins the proxy and PostgreSQL networks, and orders startup after the database service.
- `with/postgres.yml`: supplies database connection settings and derives a password using MASH's established `generic-secret + ':fluxer.db'` pattern. This key is used only for the database password, not Fluxer's persistent cryptographic identity.
- `with/traefik.yml`: uses MASH's primary entrypoint and certificate resolver.

User inventory takes precedence over these integration defaults. `*_auto` lists are for playbook wiring; use `*_custom` lists for your additions.

## External PostgreSQL

Override `fluxer_database_hostname`, `fluxer_database_port`, `fluxer_database_username`, `fluxer_database_name`, `fluxer_database_password`, and `fluxer_database_sslmode` in inventory. The role always connects to external PostgreSQL; MASH's shared PostgreSQL is simply the default external server.

When the hostname differs from MASH's PostgreSQL hostname, the component does not register a database, attach its PostgreSQL network or require its PostgreSQL unit. Provision that database/user separately, with ownership and schema permissions needed by Fluxer's migrations. For remote databases, configure TLS deliberately (for example `require` or `verify-full`) and consult [Fluxer's PostgreSQL settings](https://docs.fluxer.com/operator/settings/#fluxer_postgres_url) for CA handling.

The role does not implement Unix-socket database connections, database migrations from previous Fluxer layouts, or an embedded PostgreSQL fallback.
