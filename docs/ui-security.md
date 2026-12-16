# Security of the local UI (`newsreel serve`)

`newsreel serve` (the `ui` extra: `pip install -e ".[ui]"`) is a web page for one person on one computer. It edits `config/channel.json`, shows the editions and runs a short list of local commands. It is not a server for the internet, and nothing in it publishes.

## What it protects against

| Threat | Defense |
| --- | --- |
| Another device on the network opens the page | Binds to `127.0.0.1` by default. Another address only with `--host`, only a private, CGNAT (VPN) or loopback IP, and with a warning. A public IP is refused. |
| Another program or user on the same computer, or a link someone sends you | A random token. On loopback it is kept in `~/.newsreel/serve-token` (mode 600) so a restart does not lock out an open page; delete that file to rotate it. On any other address it is new on every start. The printed URL carries it once; then it lives in an `HttpOnly`, `SameSite=Strict` cookie. Every request without it gets 401. |
| A web page you visit sends requests to `127.0.0.1` (CSRF) | Every change is a `POST` whose `Origin` (or `Referer`) must be this server; otherwise 403. The `SameSite=Strict` cookie is not sent from other sites. |
| DNS rebinding (an evil domain that resolves to `127.0.0.1`) | The `Host` header must be one of the addresses the server was started for; otherwise 421. |
| A link that changes something when opened | `GET` never changes anything. Changes only through the forms (POST). |
| Reading files outside the project, or the configuration through the media route | `/file` serves only known media and text types under `episodes/`, `data/`, `examples/` and `brand/voice/` (the owner's own voice recordings, to play them back). Never `config/`, tokens or paths with `..`. |
| Leaking secrets | Tokens stay in `~/.newsreel/` or environment variables and are never read into a page. The UI shows only where each one lives and when it expires (`secrets-status`). There is no field for an API key. |
| Running arbitrary commands | `/run` takes only names from a fixed allowlist (`ACTIONS` in `newsreel/serve.py`): doctor, checks, demo, previews, a dry run of the queue. A unit must be an `episode.json` or `short.json` of the project. |
| Saving a broken configuration | Every save is validated (`newsreel/config_model.py`). An invalid one is not written. A valid one writes only the delta over the defaults, atomically, after a backup in `config/backups/` (the last 30). |
| Script injection in the page | Content-Security-Policy `script-src 'self'` (no inline scripts), `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `no-store`. Jinja escapes every value. |
| Two voice jobs at once | The voice preview and the routine's voice step share a lock (`data/voice.lock`); the preview never downloads the model. |

## Reaching it from another device (VPN)

To open the UI from your phone or laptop on a private VPN (Tailscale, NordVPN Meshnet, WireGuard), start it on the VPN address of the machine:

```
newsreel serve --host 100.99.33.204 --port 8765
```

Anyone on that VPN who gets the URL with the token can change the configuration, so share the URL only with yourself, and stop the server (Ctrl+C) when you are done. On a VPN or private address the token changes on every start. Windows Firewall may ask to allow Python on that network; allow it only for private networks.

## Docker

Inside a container, the server must listen on every interface (`--host 0.0.0.0`). In that mode it answers only to `127.0.0.1`/`localhost` Host headers, so publish the port on the host's loopback only:

```
docker compose run --rm -p 127.0.0.1:8765:8765 newsreel serve --host 0.0.0.0
```

Never publish it as `8765:8765` (that is every interface of the host). The `ui` service in `docker-compose.yml` already uses `127.0.0.1:8765:8765`.

## Review checklist for changes to the UI

- [ ] New routes that change something are `POST` and go through `config_model.save()` or the `ACTIONS` allowlist.
- [ ] No `GET` route writes a file, runs a command or changes state.
- [ ] No new route reads `config/`, `~/.newsreel/` or an environment variable into a response.
- [ ] No inline `<script>` or `on*=` attributes (the CSP blocks them); JavaScript goes in `newsreel/ui/static/`.
- [ ] Nothing new publishes, uploads or posts. Publishing stays with the routine and the owner's authorization.
- [ ] `/file` keeps its allowlist of folders and types.
- [ ] `tests/test_serve.py` covers the new route (token, Host, Origin, validation).
