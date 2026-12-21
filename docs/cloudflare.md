<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Cloudflare and LiveKit networking

**Web traffic and LiveKit signalling share one Cloudflare-proxied hostname. Voice/video media reaches the server directly on its advertised public IP.**

LiveKit has two different connections:

| Connection | Default destination | Standard Cloudflare proxy? |
| --- | --- | --- |
| HTTPS/WebSocket signalling | `https://chat.example.com/livekit` | Yes, with WebSockets enabled and no blocking challenges |
| Audio/video media | Advertised server IP, TCP 7881 / UDP 7882 | No; open/forward these ports directly |

Cloudflare [supports proxied WebSockets](https://developers.cloudflare.com/network/websockets/). LiveKit advertises ICE candidates using its public IP, independently of the signalling hostname. The orange-cloud DNS answer for the web hostname does not require media to pass through Cloudflare. However, calls will fail if the advertised public IP is wrong or those ports cannot be reached.

## Configuration

Keep the default hostname configuration:

```yaml
fluxer_enabled: true
fluxer_hostname: chat.example.com
fluxer_livekit_node_ip: "203.0.113.10"  # Replace with the actual reachable public IP
```

`chat.example.com` can be orange-cloud/proxied. Traefik handles HTTPS at the origin; both the app and `/livekit/` signalling pass through Cloudflare. Audio/video bypasses it and connects to the advertised public IP on 7881/TCP and 7882/UDP. You may omit `fluxer_livekit_node_ip` if STUN reliably discovers the correct address.

**No second DNS record or additional Traefik LiveKit router is needed.** Docker publishes the media ports directly; do not configure Traefik TCP/UDP routers for them. The main Traefik HTTPS router handles signalling along with the web app/API.

## Cloudflare settings and limitations

Follow [Fluxer's Cloudflare guidance](https://docs.fluxer.com/operator/reverse-proxy/#cloudflare):

- Use **Full (strict)** SSL/TLS mode, not Flexible, and a valid certificate on the web origin.
- Enable WebSockets. Do not challenge `/api/`, `/gateway`, or `/livekit/`; desktop/mobile clients cannot solve browser challenges. Disable Bot Fight Mode where it interferes with these routes.
- Disable Rocket Loader; upstream notes that it breaks the web app.
- Configure Traefik's trusted forwarded-header handling for Cloudflare's published proxy IP ranges if you need accurate visitor addresses. Do not blindly trust client-supplied forwarding headers; this is reverse-proxy configuration, not a change to LiveKit's advertised media IP. See [Protecting Fluxer with CrowdSec](crowdsec.md) for a ready-to-copy MASH Traefik snippet and CrowdSec integration behind Cloudflare.
- Do not cache HTML or API/authentication responses with broad "cache everything" rules. Cloudflare caching can also retain deleted media; upstream documents cache purging.
- Account for your Cloudflare plan's request/upload limits, connection timeouts and WebSocket reconnects. An orange-cloud proxy is not the same thing as Cloudflare Tunnel, but neither standard option transports these direct LiveKit media ports.

If the server cannot accept incoming media connections at all, you need a suitable publicly reachable voice server and/or TURN arrangement; see [Fluxer's voice and tunnel guidance](https://docs.fluxer.com/operator/reverse-proxy/#calls-behind-a-tunnel). The role does not deploy TURN or an external voice server.

**Origin privacy:** call participants receive the media server's public IP in ICE candidates. Do not rely on Cloudflare to hide this server's IP; use a separate media server/relay and an appropriate network design if hiding the web origin is a requirement.
