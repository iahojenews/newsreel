# Publishing Newsreel to PyPI

**Stopped since 0.3.0 (decision of 2026-12-17):** the desktop app is the product, so a `v*` tag publishes only the app's installers on the GitHub release (`.github/workflows/release.yml`). The versions already on PyPI stay there, the last being 0.2.1. The rest of this page records how publishing worked, in case it comes back.

**Published:** https://pypi.org/project/newsreel/ — first release 0.2.1 on 2026-12-08, uploaded by `release.yml` through the trusted publisher and checked with `pip install newsreel==0.2.1` in a clean venv (#8). Every `v*` tag now publishes the same way.

## What PyPI gives, and what it does not

| | With PyPI | Today (clone + installer) |
|---|---|---|
| Python package and CLI | `pip install newsreel` | `pip install -e .` from the clone |
| Render engine (HyperFrames, Node 22.19+, Chrome) | `newsreel setup-engine` copies the engine files shipped in the wheel and runs `npm ci` | `install/install.*` does it |
| Voice model (VoxCPM2, ~4 GB, separate venv) | not included; installer downloads it | |
| Claude Code skill (`.claude/skills/newsreel`) | `newsreel init-project <folder>` copies the skill, the channel example and `AGENTS.md` | in the clone |
| Examples and demo media | `newsreel demo-media` downloads them from the GitHub release | in the clone |

Newsreel is a project the agent operates inside a folder, not a library someone imports. The clone (or the Docker image) is the honest distribution today; PyPI makes the Python part installable anywhere.

## How the pieces fit together

1. **Engine outside the package:** `newsreel setup-engine [folder]` copies `package.json` / `package-lock.json` (shipped as package data in `newsreel/engine`) to a user folder and runs `npm ci` there (`--no-install` copies only). Without a lockfile it falls back to `npm install`.
2. **Skill as a template:** `newsreel init-project <folder>` copies `.claude/skills/newsreel`, `config/channel.example.json` (as `config/channel.json`) and `AGENTS.md` into a new channel folder. It refuses to overwrite an existing `config/channel.json`.
3. **Demo media downloaded on demand:** `newsreel demo-media` downloads `demo-media.zip` (the real Short in `examples/openui`, CC BY-NC 4.0) from the latest GitHub release and extracts it where `newsreel demo` reads it; the wheel does not ship the media. The release workflow attaches the zip to every tagged release.
4. **Trusted publishing:** `.github/workflows/release.yml` builds the sdist and wheel on a `v*` tag and publishes with PyPI's trusted publisher (OIDC), so no PyPI token is ever stored. It runs the tests and `locales --check` first, syncs the packaged engine and template files, and attaches the sdist, the wheel and `demo-media.zip` to the GitHub release.
5. **Version from the tag:** `setuptools-scm` reads the version from the Git tag (`dynamic = ["version"]` in `pyproject.toml`, `fallback_version = "0.1.0"` when no tag is around), and `newsreel.__version__` reads it back from the installed metadata.

The engine files and the project template live at the repository root, where they are edited. `scripts/sync_package_data.py` copies them into `newsreel/engine` and `newsreel/templates` so they ship inside the wheel. After changing any of them, run `python scripts/sync_package_data.py` and commit the copies with the change: the tests fail while a copy differs, and the release workflow syncs again before building.

## Before the first release

1. On PyPI, add a trusted publisher for this repository: owner `iahojenews`, repository `newsreel`, workflow `release.yml`, environment `pypi`. No token is stored anywhere.
   In **Settings → Environments → `pypi` → Deployment branches and tags**, allow the **tag** pattern `v*` (a *branch* rule named `v*` does not match a tag, and the publish job is refused).
   Then set the repository variable **`PYPI_PUBLISH` = `true`** (Settings → Secrets and variables → Actions → Variables). Until it is set, the release workflow builds and attaches the wheel to the GitHub release but skips the PyPI upload.
2. Reserve the name only with a working release; an empty placeholder package is against PyPI's policy.
3. Publish first to TestPyPI and install from there in a clean venv. For a trial run, point the publish step at `https://test.pypi.org/legacy/` and configure a trusted publisher on TestPyPI for the same workflow; the default target is PyPI.
4. Keep `pyproject.toml` metadata as it is: description, keywords, classifiers, URLs and `package-data` for the locale, engine and template files are already set.

## Releasing

```bash
git tag v0.1.0
git push origin v0.1.0
```

The tag triggers both `release.yml` (PyPI) and `docker.yml` (GHCR). Never publish from a local machine with a token.

Tracked in the [roadmap](roadmap.md).
