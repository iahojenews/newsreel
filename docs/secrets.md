# Tokens and secrets

newsreel publishes and reads metrics through official APIs, which need OAuth tokens. They never go into the repository (`newsreel/vault.py`).

## Where a token lives

In this order of precedence:

1. **Environment variable**: `NEWSREEL_TIKTOK_TOKEN` (TikTok access token), `NEWSREEL_TIKTOK_CLIENT_KEY` + `NEWSREEL_TIKTOK_CLIENT_SECRET` (TikTok app), `NEWSREEL_YOUTUBE_TOKEN_FILE`, `NEWSREEL_YOUTUBE_ANALYTICS_TOKEN_FILE`, `NEWSREEL_GOOGLE_CLIENT_SECRETS` (paths to the files).
2. **Operating system credential store**, with `"secrets": {"backend": "keyring"}` in `config/channel.json` and `pip install -e ".[vault]"`: Windows Credential Manager, macOS Keychain or Secret Service, under the service name `newsreel`.
3. **A file outside the repository** (default `~/.newsreel/`, `~/.newsreel-staging/` in staging), written with owner-only permissions. newsreel refuses to write a token inside the project folder.

| Secret | Default file | Renewal |
|---|---|---|
| `youtube` (upload) | `~/.newsreel/youtube-token.json` | automatic with its refresh token |
| `youtube_analytics` (metrics) | `~/.newsreel/youtube-analytics-token.json` | automatic with its refresh token |
| `google_client` | `~/.newsreel/client_secret.json` | none (the OAuth client of your Google Cloud project) |
| `tiktok` | `~/.newsreel/tiktok-token.json` | access token (24 h) renewed automatically; refresh token (365 days) needs a new authorization |
| `tiktok_app` | `~/.newsreel/tiktok-app.json` (`client_key`, `client_secret`) | none |

## Expiry and alerts

- `newsreel secrets-status` lists each secret, where it was found and when its parts expire, and **fails 7 days before** (`secrets.alert_days`) something needs a person to sign in again. The daily routine runs it in Step 0 and reports the alert.
- `newsreel secrets-refresh [tiktok|youtube|youtube_analytics]` renews now what can be renewed without a person.
- A Google Cloud OAuth app in **Testing** status issues refresh tokens that expire after 7 days. Publish the app (or set `platforms.youtube.api.app_in_testing: true` so `secrets-status` counts the 7 days from the sign-in).
- Signing in again is always done by the person, in the browser; newsreel never automates logins.

## Keeping them out of Git

- `newsreel secrets-scan` fails if a tracked file has a string that looks like a Google or TikTok token, a client secret or a private key. CI runs it on every PR.
- If a token was committed, **revoke it first** (Google Cloud Console, TikTok for Developers), then remove it from the history ([SECURITY.md](../SECURITY.md)).

## Social platforms

Threads, Instagram, Facebook, Bluesky, X and LinkedIn tokens (`newsreel/social/`) live the same way: `NEWSREEL_<PLATFORM>_TOKEN` (JSON or just the access token), the keyring, or `~/.newsreel/<platform>-token.json`. The setup wizard's **Connect** button saves only the platform's known fields and never shows them again. They are renewed by connecting the account again (most last 60 days; give the expiry in days when connecting so `secrets-status` warns in time). Bluesky takes an app password, never the account password. Details per platform in [distribution.md](distribution.md).
