<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Protecting Fluxer with CrowdSec

This guide explains how to protect a MASH-deployed Fluxer instance with [CrowdSec](https://www.crowdsec.net/), including deployments behind Cloudflare's proxy. Ready-to-copy configuration files live in [`examples/crowdsec/`](../examples/crowdsec/).

## Why CrowdSec reads Traefik logs, not `mash-fluxer.service`

CrowdSec needs the real client IP address (`source_ip`) to make IP ban decisions. In current Fluxer releases:

- Fluxer's own application logs (`[api]` and `[gateway]` in `journalctl -u mash-fluxer.service`) intentionally **do not log client IP addresses** (removed upstream in `fluxerapp/fluxer#4785`).
- Fluxer's bundled Caddy edge runs in proxy mode without per-site HTTP access logging enabled by default.

In a MASH deployment, **Traefik (`mash-traefik.service`)** already terminates HTTPS, logs every request to systemd's journal with the router name (`mash-fluxer@docker`), and supports trusted forwarded headers for Cloudflare. CrowdSec therefore acquires logs from `mash-traefik.service`, parses them with `crowdsecurity/traefik-logs`, and enriches Fluxer-specific endpoints with a dedicated parser.

## Architecture overview

| Layer | Component | Purpose |
| --- | --- | --- |
| Reverse proxy | MASH Traefik (`mash-traefik.service`) | Emits unbuffered JSON access logs with trusted client IP resolution |
| Data Source | `/etc/crowdsec/acquis.d/mash-traefik.yaml` | Streams `mash-traefik.service` entries from systemd `journalctl` |
| Base Parser | Hub collection `crowdsecurity/traefik` | Parses syslog + Traefik JSON (`s01-parse`) and HTTP fields (`s02-enrich`) |
| Fluxer Parser | `/etc/crowdsec/parsers/s02-enrich/zz-fluxer-logs.yaml` | Isolates Fluxer's router and tags auth, admin, invite, and 429 events |
| Scenarios | `/etc/crowdsec/scenarios/fluxer-*.yaml` | Detects auth brute-force, 429 floods, admin probing, and invite enumeration |
| Whitelists | `crowdsecurity/whitelists`, `crowdsecurity/cdn-whitelist`, `fluxer-trusted-ips.yaml` | Prevents banning RFC1918/loopback, Cloudflare proxy IPs, and operator IPs |
| Profile | `/etc/crowdsec/profiles.yaml.local` | Enforces `ban` (never CAPTCHA) with escalating ban duration for Fluxer |
| Remediation | Traefik bouncer plugin / Cloudflare Workers bouncer / Firewall bouncer | Blocks banned IPs on HTTP/WebSocket traffic and direct LiveKit ports |

## Step 1: Configure MASH Traefik for CrowdSec

Merge the relevant settings from [`examples/crowdsec/mash-traefik-vars.yml`](../examples/crowdsec/mash-traefik-vars.yml) into your MASH inventory `vars.yml` and rerun MASH setup (`just install-all` or `just setup-service traefik`):

1. Set `traefik_systemd_syslog_identifier: traefik` so `crowdsecurity/syslog-logs` extracts `program=traefik`, which `crowdsecurity/traefik-logs` expects.
2. Enable JSON access logs with immediate flushing (`traefik_config_accessLog_format: json` and `traefik_config_accessLog_bufferingSize: 0`). MASH's default buffering size of `100` delays detection on low-traffic instances.
3. Keep `traefik_config_accessLog_fields_headers_defaultMode: drop` and allowlist only `User-Agent: keep`. Never set `defaultMode: keep`, which would log `Authorization` tokens and `Cookie` headers.
4. **If behind Cloudflare**, configure `traefik_config_entrypoint_web_secure_forwardedHeaders_trustedIPs` with Cloudflare's published IPv4 and IPv6 ranges (`https://www.cloudflare.com/ips-v4/` and `https://www.cloudflare.com/ips-v6/`). **Never** set `forwardedHeaders_insecure: true`, which would allow any direct attacker to spoof `X-Forwarded-For`.

When `trustedIPs` is configured, Traefik keeps `X-Forwarded-For` only from Cloudflare peers and discards it from untrusted peers. Because `crowdsecurity/traefik-logs` takes the **rightmost** entry of `ClientHost` in JSON mode, a forged leading `X-Forwarded-For` value sent by an attacker is ignored and CrowdSec sees the real visitor IP appended by Cloudflare.

## Step 2: Install CrowdSec and required Hub items

Install the CrowdSec Security Engine on the host (see [CrowdSec's Linux installation guide](https://docs.crowdsec.net/u/getting_started/installation/linux/)), then install the base Hub collection and whitelists:

```sh
sudo cscli hub update
sudo cscli collections install crowdsecurity/traefik
sudo cscli parsers install crowdsecurity/whitelists
sudo cscli postoverflows install crowdsecurity/cdn-whitelist
```

- `crowdsecurity/traefik` installs `crowdsecurity/traefik-logs` (`s01-parse`), `crowdsecurity/http-logs` (`s02-enrich`), and generic HTTP probing/CVE scenarios.
- `crowdsecurity/whitelists` prevents banning RFC1918 and loopback addresses.
- `crowdsecurity/cdn-whitelist` automatically downloads and updates Cloudflare's IPv4/IPv6 ranges as a postoverflow whitelist, ensuring CrowdSec never bans Cloudflare's proxy edges.

If you run CrowdSec as a non-root user on the host, ensure it can read systemd's journal (typically membership in the `systemd-journal` group). If you run CrowdSec in Docker instead of natively on the host, either bind-mount the host journal read-only with `journalctl` available, or configure Traefik to write its access log to a shared file (`traefik_config_accessLog_filePath`) and use a `source: file` acquisition instead of `journalctl`.

## Step 3: Data Source (Acquisition)

Copy [`examples/crowdsec/acquis.d/mash-traefik.yaml`](../examples/crowdsec/acquis.d/mash-traefik.yaml) to `/etc/crowdsec/acquis.d/mash-traefik.yaml`:

```yaml
source: journalctl
journalctl_filter:
  - "_SYSTEMD_UNIT=mash-traefik.service"
labels:
  type: syslog
```

If your MASH stack uses a custom `mash_playbook_identifier`, replace `mash-traefik.service` with your actual Traefik systemd unit name.

## Step 4: Parser

Copy [`examples/crowdsec/parsers/s02-enrich/zz-fluxer-logs.yaml`](../examples/crowdsec/parsers/s02-enrich/zz-fluxer-logs.yaml) to `/etc/crowdsec/parsers/s02-enrich/zz-fluxer-logs.yaml`.

This `s02-enrich` parser runs after `crowdsecurity/traefik-logs` and `crowdsecurity/http-logs`:

- **Router isolation:** filters strictly on `evt.Meta.traefik_router_name startsWith 'mash-fluxer@'`, so other MASH services sharing Traefik are untouched. Update `mash-fluxer@` if you customized `fluxer_identifier`.
- **Preserves standard HTTP metadata:** keeps `evt.Meta.service == 'http'` and `evt.Meta.log_type == 'http_access-log'`, so all generic `crowdsecurity/http-*` scenarios continue working alongside Fluxer's custom scenarios.
- **Query-string normalization:** computes `evt.Parsed.fluxer_clean_path` without query parameters so matching and `distinct` invite counting cannot be bypassed by appending `?random=1`.
- **Event classification:**
  - `evt.Meta.fluxer_rate_limited == 'true'`: any HTTP `429` returned by Fluxer.
  - `evt.Meta.fluxer_event == 'fluxer_auth_failure'`: `POST` requests returning `400`, `401`, `403`, or `429` to Fluxer auth endpoints (`/api/v1/auth/...` and `/api/auth/...`, including login, TOTP/SMS/WebAuthn MFA, registration, password reset, and IP authorization). Note that Fluxer returns HTTP `400` on failed CAPTCHA/validation checks as well as bad input.
  - `evt.Meta.fluxer_event == 'fluxer_admin_probe'`: HTTP `401`, `403`, or `404` on `/admin`, `/admin/*`, or `/api/*/admin/*`. Update `/admin` if you changed `FLUXER_ADMIN_BASE_PATH`.
  - `evt.Meta.fluxer_event == 'fluxer_invite_probe'`: `GET` or `POST` returning `404` or `429` on `/api/*/invites/<code>`.

## Step 5: Scenarios

Copy the scenario files from [`examples/crowdsec/scenarios/`](../examples/crowdsec/scenarios/) to `/etc/crowdsec/scenarios/`:

| Scenario | Triggers on | Threshold | Rationale |
| --- | --- | --- | --- |
| `fluxer-auth-bf.yaml` | `fluxer_auth_failure` | >8 failures (leaks 1 / 30s) | Stops credential stuffing, MFA guessing, and registration/reset spam while tolerating normal typos |
| `fluxer-rate-limit-abuse.yaml` | `fluxer_rate_limited == 'true'` | >15 HTTP `429` responses (leaks 1 / 10s) | Escalates clients that ignore Fluxer's own built-in rate limits |
| `fluxer-admin-probe.yaml` | `fluxer_admin_probe` | >5 unauthorized/404 hits (leaks 1 / 30s) | Blocks unauthenticated probing of `/admin` and admin API routes |
| `fluxer-invite-enum.yaml` | `fluxer_invite_probe` | >6 **distinct** invite codes (leaks 1 / 30s) | Detects automated invite scraping while ignoring repeated clicks on one expired invite |

**False-positive note for generic Hub scenarios:** `crowdsecurity/traefik` includes `crowdsecurity/http-crawl-non_statics` and `crowdsecurity/http-probing`. On a busy chat instance with many users behind shared NAT (or a client polling API/media endpoints), monitor `sudo cscli alerts list` for false positives; if needed, tune or remove noisy generic scenarios while keeping the Fluxer-specific scenarios active.

## Step 6: Whitelists and Profile (Other pertinent components)

### Trusted operator whitelist

Copy [`examples/crowdsec/postoverflows/s01-whitelist/fluxer-trusted-ips.yaml`](../examples/crowdsec/postoverflows/s01-whitelist/fluxer-trusted-ips.yaml) to `/etc/crowdsec/postoverflows/s01-whitelist/fluxer-trusted-ips.yaml` and replace the RFC 5737 example addresses with your own static admin IP or VPN CIDR (or omit the file if you do not have one).

Together with `crowdsecurity/whitelists` (private/loopback ranges) and `crowdsecurity/cdn-whitelist` (Cloudflare edge ranges), this ensures neither Cloudflare nor your management IP gets locked out.

### Remediation profile (`ban`, not `captcha`)

Copy [`examples/crowdsec/profiles.yaml.local`](../examples/crowdsec/profiles.yaml.local) to `/etc/crowdsec/profiles.yaml.local`.

CrowdSec evaluates `profiles.yaml.local` before `profiles.yaml`. This profile ensures Fluxer scenarios always issue a **`ban`** decision (scaling `4h`, `8h`, `12h`, ... for repeat offenders) rather than `captcha`, because Fluxer's desktop and mobile apps cannot solve interactive browser CAPTCHA challenges on `/api/`, `/gateway`, or `/livekit/`.

## Step 7: Remediation Components (Bouncers)

CrowdSec's Security Engine detects attacks and creates decisions, but **nothing is blocked until you install at least one Remediation Component (bouncer)**. Choose the right bouncers for your network path:

### Behind Cloudflare (recommended combination)

Because HTTP/WebSocket traffic arrives at Traefik from Cloudflare's proxy IPs rather than directly from end users, a host firewall bouncer on port 443 **cannot** ban individual visitors behind Cloudflare.

1. **HTTP / WebSocket / API blocking — Traefik CrowdSec Bouncer Plugin (recommended):**
   - Create a bouncer key: `sudo cscli bouncers add traefik-bouncer`.
   - Enable the plugin in MASH's Traefik variables as shown in section 3 of [`examples/crowdsec/mash-traefik-vars.yml`](../examples/crowdsec/mash-traefik-vars.yml).
   - Set `forwardedHeadersTrustedIPs` in the plugin to the **exact same Cloudflare IP ranges** configured in Traefik's `web-secure` entrypoint so the plugin evaluates the real visitor IP.
   - Make sure Traefik can reach CrowdSec's Local API (`crowdsecLapiHost`) over a private interface/Docker network (never expose CrowdSec LAPI port 8080 publicly).
   - Works without Cloudflare Workers KV quota limits.

2. **Optional edge blocking — Cloudflare Workers Remediation Component:**
   - Alternatively (or additionally), deploy CrowdSec's [Cloudflare Remediation Component](https://docs.crowdsec.net/u/bouncers/cloudflare/) to drop banned IPs at Cloudflare's edge before traffic reaches your origin.
   - On Cloudflare's Free plan, note the 1,000 KV writes/day and Worker request limits, configure the Worker route to **Fail Open**, and keep remediation type as `ban` for Fluxer API paths.

3. **Direct LiveKit media ports (TCP 7881 / UDP 7882) and SSH — Firewall Bouncer:**
   - Install `crowdsec-firewall-bouncer-nftables` (or `crowdsec-firewall-bouncer-iptables`) on the host so banned IPs are also blocked from reaching Fluxer's direct LiveKit ports (`7881/tcp`, `7882/udp`) and SSH.
   - **Docker firewall caveat:** Docker publishes container ports by inserting rules that bypass the standard host `INPUT` chain. Configure the firewall bouncer to enforce on forwarded/Docker traffic too (`DOCKER-USER` in `iptables` mode, or `forward`/`prerouting` hooks in `nftables` mode) and verify with a test ban against a non-production IP.

### Without Cloudflare (direct HTTPS to Traefik)

When clients connect directly to Traefik, `crowdsec-firewall-bouncer` (with Docker `DOCKER-USER` / `nftables` forwarding hooks) blocks banned IPs across both HTTPS (ports 80/443) and LiveKit media (7881/7882). You can still add the Traefik bouncer plugin if you want HTTP-level blocking or optional AppSec WAF rules.

### Optional: AppSec WAF

The Traefik bouncer plugin supports CrowdSec's [AppSec Component](https://docs.crowdsec.net/docs/appsec/quickstart/traefik/) (`crowdsecurity/appsec-virtual-patching` and `crowdsecurity/appsec-generic-rules`). If you enable it in front of Fluxer, test file uploads (`/media/`), large API payloads (`/api/`), and WebSocket upgrades (`/gateway`, `/livekit/`) carefully and add path exclusions if any generic WAF rule triggers false positives on legitimate uploads or chat messages.

## Step 8: Validate and test

1. Validate all CrowdSec configuration files before restarting:

   ```sh
   sudo crowdsec -t
   sudo systemctl reload crowdsec || sudo systemctl restart crowdsec
   ```

2. Verify the parser and scenarios are loaded:

   ```sh
   sudo cscli parsers list
   sudo cscli scenarios list
   sudo cscli postoverflows list
   ```

3. Verify acquisition is reading `mash-traefik.service` and parsing events:

   ```sh
   sudo cscli metrics
   ```

   Look for `journalctl:_SYSTEMD_UNIT=mash-traefik.service` under acquisition metrics with parsed lines increasing as requests hit Fluxer.

4. Test the Fluxer parser and scenarios against a sample Traefik JSON log line without banning anyone:

   ```sh
   sudo cscli explain --type syslog --log 'Dec 21 20:00:01 mash traefik[1234]: {"ClientAddr":"172.70.10.5:44321","ClientHost":"192.0.2.99, 198.51.100.42","DownstreamContentSize":128,"DownstreamStatus":401,"Duration":5000000,"RequestAddr":"chat.example.com","RequestHost":"chat.example.com","RequestMethod":"POST","RequestPath":"/api/v1/auth/login","RequestProtocol":"HTTP/2.0","RouterName":"mash-fluxer@docker","ServiceAddr":"172.18.0.5:8080","request_User-Agent":"Test/1.0","time":"2026-12-21T20:00:01Z"}'
   ```

   Confirm `crowdsecurity/traefik-logs`, `sidewinder94/fluxer-logs-base`, and `sidewinder94/fluxer-logs-events` all succeed, `source_ip` resolves to `198.51.100.42` (not the forged `192.0.2.99`), and `sidewinder94/fluxer-auth-bf` is poured.

5. Test remediation with a temporary manual decision (use a test IP you control, not your active SSH IP):

   ```sh
   sudo cscli decisions add --ip 198.51.100.42 --duration 2m --reason "fluxer test"
   sudo cscli decisions list
   sudo cscli decisions delete --ip 198.51.100.42
   ```
