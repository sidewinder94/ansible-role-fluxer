<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Configuration and operation

All defaults are documented in [defaults/main.yml](../defaults/main.yml). For upstream options, see the [Fluxer settings reference](https://docs.fluxer.com/operator/settings/).

## Voice and video

**Enabled by default.** To turn off voice, video and screen-sharing calls:

```yaml
fluxer_livekit_enabled: false
```

This emits `FLUXER_LIVEKIT_ENABLED=false`, stops Fluxer from running bundled LiveKit, and removes the published TCP/UDP media ports on the next service restart. The chat/API/web gateway still works.

When enabled, the role publishes **TCP 7881** and **UDP 7882** on all host interfaces. Allow those ports in your firewall and forward them through NAT to the MASH server. The role does not change firewall rules. Docker-published ports may bypass some host firewall tools; enforce your desired policy in Docker-aware firewall rules. `/livekit` signalling is proxied through Traefik on the normal HTTPS hostname; a Traefik HTTP route cannot carry the direct media traffic.

If STUN does not discover the correct public address, set:

```yaml
fluxer_livekit_node_ip: "203.0.113.10"  # Replace with the server's actual public IP
```

This also defaults `fluxer_livekit_use_external_ip` to false. TCP and UDP port numbers can be changed with `fluxer_livekit_tcp_port` and `fluxer_livekit_udp_port`; they control both LiveKit's listener and its default host mapping. Keep host and container media ports aligned unless you have verified an explicit NAT configuration. `fluxer_container_livekit_tcp_host_bind_port` and `fluxer_container_livekit_udp_host_bind_port` accept `<port>` or `<ip>:<port>`; empty disables the respective mapping.

## Reverse proxy

If the web hostname is Cloudflare-proxied, see [Cloudflare and LiveKit networking](cloudflare.md). Web and signalling use one proxied hostname while media goes directly to the server; no additional Traefik router is needed.

Fluxer's internal edge always runs in `proxy` mode on container port 8080. The role does not publish HTTP by default and does not claim host ports 80/443. Traefik connects through its Docker network and routes the entire hostname, including the API, gateway, admin UI, media and LiveKit signalling. Do not put generic basic authentication or restrictive camera/microphone headers in front of this route: they can break clients and calls.

For another reverse proxy, disable Traefik labels and attach its network using `fluxer_container_additional_networks_custom`, or set `fluxer_container_http_host_bind_port: 127.0.0.1:8080` for a proxy running on the host. It must forward WebSockets and allow sufficiently large uploads and long-lived connections. See [upstream proxy guidance](https://docs.fluxer.com/operator/reverse-proxy/).

The edge trusts `private_ranges` by default, matching Fluxer's container proxy setup. Keep the HTTP listener private. Restrict `fluxer_edge_trusted_proxies` to your proxy's actual IP/CIDR if you need a narrower trust boundary. Additional networks are not created by this role.

## Email

Email is not silently configured to use a third-party service or MASH's relay. Fluxer supports username-based accounts without email. For verification and password-reset email, configure SMTP explicitly:

```yaml
fluxer_email_delivery: smtp
fluxer_email_smtp_host: smtp.example.com
fluxer_email_smtp_port: 587
fluxer_email_smtp_username: fluxer@example.com
fluxer_email_smtp_password: "{{ vault_fluxer_smtp_password }}"
fluxer_email_from_email: noreply@example.com
```

Fluxer normally uses STARTTLS on 587 and implicit TLS on 465. Additional SMTP controls can be set through `fluxer_environment_variables_additional_variables`. If you use MASH's Exim relay, attach its existing Docker network using `fluxer_container_additional_networks_custom` and configure its hostname/port and TLS mode explicitly. Settings saved in Fluxer's admin UI may override the environment; consult upstream before changing them.

## First administrator

On first startup Fluxer generates its setup token and cryptographic secrets and persists them inside its data directory. Retrieve the token on the deployed server:

```sh
docker exec mash-fluxer fluxerd setup-token
```

Replace `mash-fluxer` with your `fluxer_identifier` if different. Open your Fluxer hostname and follow the setup wizard. Alternatively set `fluxer_setup_token` to a secret of 32–256 printable characters in Ansible Vault. No admin password is hardcoded or logged by the role.

## Data, backups and upgrades

`fluxer_data_path` defaults to `{{ fluxer_base_path }}/data` and is mounted at `/var/lib/fluxer`. It holds uploads, generated secrets, the message queue and bundled search data. Keep it on a persistent local Linux filesystem. Do not change UID/GID on an established instance without migrating existing file ownership; this role does not recursively chown Fluxer's generated files.

**Fluxer's own backups omit an external PostgreSQL database.** Because this role always uses external PostgreSQL, back up the Fluxer database through MASH's PostgreSQL backup tooling **and** the Fluxer data directory. Coordinate consistent backups and protect them as secrets. A Fluxer backup alone is not a complete backup of this deployment. See [upstream backup limitations](https://docs.fluxer.com/operator/backups/#with-your-own-services).

Optional Fluxer-local scheduled backups:

```yaml
fluxer_backup_schedule: daily
fluxer_backup_keep: 7
fluxer_backup_hour: 3  # In fluxer_environment_variables_tz (UTC by default)
```

For an upgrade, review upstream release notes and backups, update `fluxer_version` (or the image tag/digest), and rerun MASH setup with its service manager. Fluxer handles its application migrations at startup. The role reports `fluxer_restart_necessary` when image/configuration/unit/network state changes, including a previous setup that wrote files but never restarted the container. Installation itself does not restart the service. Image pulls use MASH's module/command preference and retries. Automatic in-container upgrades are not configured.

Disabling the role removes its service but preserves the data directory, support files, image and database. It deletes only its primary Docker network by default; set `fluxer_container_network_deletion_enabled: false` if that network is shared. Removing data or the PostgreSQL database is a separate, deliberate administrator action.

## Advanced upstream settings

```yaml
fluxer_environment_variables_additional_variables:
  FLUXER_SEARCH_ENGINE: none
  FLUXER_EMAIL_SMTP_TLS_MODE: starttls
```

These are a dictionary of single-line Docker env-file values. Do not shell-quote them: quotes are literal characters in Docker env files. Booleans render as lowercase `true`/`false`. For JSON values, use a YAML string containing JSON. The role rejects duplicate managed keys such as `FLUXER_POSTGRES_URL`, `FLUXER_LIVEKIT_ENABLED`, or `FLUXER_EDGE_MODE`; use the dedicated role variables instead. More advanced external search/S3 configurations also need the appropriate network, mounts, secrets and backup procedures.

The image's healthcheck uses `fluxerd health`; it is retained. Check service logs with `journalctl -u mash-fluxer.service` and health with `docker exec mash-fluxer fluxerd health`. Docker logs are disabled in favor of systemd's attached stdout/stderr, following MASH conventions. A failing healthcheck does not by itself trigger a systemd restart.

For brute-force, rate-limit, and probing protection with CrowdSec (using MASH Traefik's access logs, because Fluxer intentionally omits client IPs from its own application logs), see [Protecting Fluxer with CrowdSec](crowdsec.md).
