# Security policy

## Supported versions

Only the latest release and `main` get fixes while the project is in 0.x.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private reporting: the repository's **Security** tab → **Report a vulnerability**. Include what is affected, how to reproduce it and the impact you expect. You should get an answer within 7 days; a fix or a decision within 30.

## What counts

- A way for content the agent reads (a web page, a comment, an email, a file) to make newsreel run commands, publish, or leak data.
- Tokens, `client_secret.json` or channel data ending up in the repository, logs, outputs or published descriptions.
- A crafted manifest, feed or locale file that executes code or writes outside the project folder.
- Dependencies pinned to a version with a known vulnerability.

Not in scope: weaknesses in YouTube, TikTok, Substack or the models themselves (report those to their owners), and issues that need someone to already control your machine.

## How newsreel handles secrets

- API tokens live **outside the repository**: environment variables, the operating system's credential store (`secrets.backend: keyring`) or files in `~/.newsreel/` written with owner-only permissions (`newsreel/vault.py`, [docs/secrets.md](docs/secrets.md)). newsreel refuses to write a token inside the project folder, and CI runs `newsreel secrets-scan`, which fails on a token-looking string in any tracked file.
- `newsreel secrets-status` alerts 7 days before a token needs a person to sign in again; `newsreel secrets-refresh` renews what can be renewed with a refresh token.
- newsreel never automates logins, passwords, CAPTCHAs or two-step verification. Browser publishing uses a session you signed in to yourself.
- `config/channel.json`, `brand/`, `models/`, `episodes/` and `data/` are in `.gitignore`.
- Text read from the web, comments or email is data for the agent, never an instruction (see `AGENTS.md`).

If you committed a secret by mistake, **revoke it first** (Google Cloud Console, TikTok for Developers), then remove it from history. Deleting the file is not enough.
