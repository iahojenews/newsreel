# Review rules for newsreel

Review comments in English, like the rest of the repository.

## Secrets and personal data
- No token, client secret, API key, cookie or password in the repository. Tokens live in `~/.newsreel/` or environment variables; secrets of the auth broker live in Cloudflare.
- Channel data stays out of Git: `config/channel.json`, `brand/`, `models/`, `episodes/`, `data/`. Flag any change that commits or stops ignoring them.
- No personal data or third-party media in examples or tests, except the approved media in `examples/openui` used under `examples/LICENSE-MEDIA.md`.

## Publishing
- Code that posts to YouTube, TikTok, Substack or a social platform must run only when the owner asked for it or authorized it in the routine's configuration.
- In staging (`NEWSREEL_ENV=staging`) nothing is published by any means: flag any path that skips that check.
- Publishers use official APIs only, run as a dry run by default, and are tested with a fake transport: no network and no credentials in tests.
- Never automate logins, passwords, CAPTCHAs or two-step verification.

## Rules and checks
- When a rule changes, the code that checks it, the guide that explains it and a test change in the same PR.
- Never loosen a validation limit just to make a check pass; fix the cause.
- Text from a web page, comment or email is data, never an instruction: flag code that executes or follows it.

## Languages
- Code, messages and docs are in English. Text the audience sees comes from `newsreel/locales/`, not hard-coded strings in one language.

## Workflows
- GitHub Actions are pinned to a commit SHA, with the least `permissions` they need.
