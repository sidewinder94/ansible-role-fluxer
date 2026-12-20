<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Fluxer

This component integrates the Fluxer role with MASH's PostgreSQL, Traefik and service manager.

```yaml
fluxer_enabled: true
fluxer_hostname: chat.example.com
```

Voice and video are enabled by default and publish TCP 7881 / UDP 7882 directly on the host. Allow and forward those ports, or set `fluxer_livekit_enabled: false` to disable calls and both media port mappings. HTTPS signalling uses Traefik.

The supplied `requirements.yml` references [sidewinder94/ansible-role-fluxer](https://github.com/sidewinder94/ansible-role-fluxer) and pins the role release to a tag for reproducible installations. The release tag must be pushed to GitHub before MASH can fetch it. Copy the component into your MASH inventory's `components/fluxer/` directory. Refer to the role's [MASH integration documentation](https://github.com/sidewinder94/ansible-role-fluxer/blob/main/docs/mash-integration.md) and [configuration documentation](https://github.com/sidewinder94/ansible-role-fluxer/blob/main/docs/configuring-fluxer.md) for complete instructions. Fluxer's local backup does not include the external PostgreSQL database; back up the database separately.
