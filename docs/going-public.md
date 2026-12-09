# Going public: the checklist

What was checked before this repository was made public, and the exact steps. Run it again before any later change of visibility, or after importing history from another project.

## 1. Scan (results of 2026-12-08)

| Check | How | Result |
|---|---|---|
| Secret patterns in the current tree | `grep` for AWS/Google/GitHub/OpenAI/Slack key formats, `-----BEGIN`, `client_secret`, `access_token` values | none |
| The same patterns in **all history** | `git log -p --all` | none |
| Personal paths and names | user folders (`C:\Users\...`, `/Users/...`), personal and company names | none |
| Channel data | `config/channel.json`, `brand/`, `models/`, `episodes/`, `data/` ignored (`git check-ignore -v`) and never committed | ignored; never committed |
| Media metadata | `ffprobe` and a byte search for text chunks on `docs/demo.gif`, `docs/img/*.png`, the example audio | no names, paths or locations |
| Example data | only `examples/openui` (published Short, CC BY-NC 4.0) and the fictional `examples/demo` | ok |
| Commit authors | `git log --format='%an <%ae>' \| sort -u` | one identity, with a personal email: **accepted, see below** |

**Commit email — decided 2026-12-08: accepted.** Every commit carries the author's personal email, and it is public with the repository. The owner chose to keep it, so history was not rewritten (issue #10). The alternative, for reference: switch to the GitHub `noreply` address (Settings → Emails → "Keep my email addresses private"), rewrite the authors (`git filter-repo --mailmap`), force-push and re-create the tags; it only helps before anyone clones or forks, so after 2026-12-08 it is no longer an option worth taking.

Commands to repeat the scan:
```bash
git ls-files | xargs grep -nIiE 'AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|ghp_[0-9A-Za-z]{36}|sk-[A-Za-z0-9]{20,}|xox[bp]-|-----BEGIN'
git log -p --all | grep -iE 'AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|ghp_|-----BEGIN'
git check-ignore -v config/channel.json brand/x models/x episodes/x data/x
git log --format='%an <%ae>' | sort -u
```
Stop if anything matches. A secret that was ever committed must be **revoked**, not just deleted: history is public forever once pushed.

## 2. Before switching

Status on 2026-12-08, when the repository went public:

- [x] CI green on `main`.
- [x] README renders: badges, demo GIF, frame, links (checked logged out).
- [x] `LICENSE`, `examples/LICENSE-MEDIA.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md` present.
- [x] Description and topics set (`ai-news`, `video-automation`, `youtube-shorts`, `tts`, `ffmpeg`, `claude-code`); Website set (issue #12).
- [x] The commit-email decision above is made (accepted).

## 3. Switch, on GitHub

Done on 2026-12-08 except step 4, which has no API: it is uploaded by hand.

1. [x] Repository → **Settings → General → Danger Zone → Change repository visibility → Make public**. Type the repository name to confirm.
2. [x] **Settings → Code security**: enable *Private vulnerability reporting*, *Dependabot alerts*, *Secret scanning* and *Push protection*.
3. [x] **Settings → Branches**: add a rule for `main` requiring the CI checks to pass and blocking force-pushes and deletion.
4. [ ] **Settings → General → Social preview**: upload `docs/img/social-preview.png` (1280x640, made from the demo frame).
5. [x] **Releases → Draft a new release**: choose tag `v0.1.0`, paste the 0.1.0 notes from `CHANGELOG.md`, publish.

## 4. After

- [x] Open the repository logged out (or in a private window) and check the README, the release and that `config/`, `brand/` and `episodes/` hold nothing private.
- [x] Watch the first Dependabot, secret-scanning and code-scanning results: the three CodeQL alerts were fixed or dismissed with a reason (PRs #9 and #15).
