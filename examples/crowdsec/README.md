<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# CrowdSec examples for Fluxer on MASH

Ready-to-copy configuration files to protect a MASH-deployed Fluxer instance with [CrowdSec](https://www.crowdsec.net/). Read [docs/crowdsec.md](../../docs/crowdsec.md) for the full architecture, prerequisites, Cloudflare caveats, remediation components, and verification commands.

## File map

| File in this directory | Target path / usage | Purpose |
| --- | --- | --- |
| `mash-traefik-vars.yml` | Merge into your MASH `inventory/host_vars/<host>/vars.yml` | Configures MASH Traefik JSON access logs, syslog identifier, Cloudflare trusted proxy IPs, and optional Traefik CrowdSec bouncer plugin |
| `acquis.d/mash-traefik.yaml` | `/etc/crowdsec/acquis.d/mash-traefik.yaml` | **Data Source**: reads `mash-traefik.service` from systemd journald |
| `parsers/s02-enrich/zz-fluxer-logs.yaml` | `/etc/crowdsec/parsers/s02-enrich/zz-fluxer-logs.yaml` | **Parser**: classifies Fluxer auth, admin, invite, and rate-limit events from parsed Traefik logs |
| `scenarios/fluxer-auth-bf.yaml` | `/etc/crowdsec/scenarios/fluxer-auth-bf.yaml` | **Scenario**: login, MFA, registration, and password-reset brute-force |
| `scenarios/fluxer-rate-limit-abuse.yaml` | `/etc/crowdsec/scenarios/fluxer-rate-limit-abuse.yaml` | **Scenario**: repeated HTTP 429 rate-limit triggers on Fluxer |
| `scenarios/fluxer-admin-probe.yaml` | `/etc/crowdsec/scenarios/fluxer-admin-probe.yaml` | **Scenario**: unauthorized `/admin` panel and admin API probing |
| `scenarios/fluxer-invite-enum.yaml` | `/etc/crowdsec/scenarios/fluxer-invite-enum.yaml` | **Scenario**: distinct invite code enumeration |
| `postoverflows/s01-whitelist/fluxer-trusted-ips.yaml` | `/etc/crowdsec/postoverflows/s01-whitelist/fluxer-trusted-ips.yaml` | **Whitelist**: prevents banning trusted operator IPs (pair with Hub `crowdsecurity/cdn-whitelist` for Cloudflare) |
| `profiles.yaml.local` | `/etc/crowdsec/profiles.yaml.local` | **Profile**: enforces `ban` decisions (never CAPTCHA) on Fluxer API/auth scenarios with escalating duration |

Before copying these files to a server:

- Replace placeholder values (`203.0.113.10`, `198.51.100.0/24`, `vault_crowdsec_traefik_bouncer_key`, router name if `fluxer_identifier` is not `mash-fluxer`, and `/admin` if `FLUXER_ADMIN_BASE_PATH` was customized).
- Install the required Hub collection `crowdsecurity/traefik` and postoverflow `crowdsecurity/cdn-whitelist` (when behind Cloudflare).
- Validate with `sudo crowdsec -t` before restarting CrowdSec.
