# Should newsreel be on PyPI?

**Short answer: not yet.** The name `newsreel` is free on PyPI today (checked 2026-12-08), and the package already builds as a normal wheel, but a `pip install newsreel` on its own would not give a working tool. Revisit after the items below.

## What PyPI would and would not give

| | With PyPI | Today (clone + installer) |
|---|---|---|
| Python package and CLI | `pip install newsreel` | `pip install -e .` from the clone |
| Render engine (HyperFrames, Node 22.19+, Chrome) | **not included**: needs `engine/package.json` and `npm ci` | `install/install.*` does it |
| Voice model (VoxCPM2, ~4 GB, separate venv) | not included | installer downloads it |
| Claude Code skill (`.claude/skills/newsreel`) | not included: the agent reads it from the project folder | in the clone |
| Examples and demo media | would bloat the wheel (CC BY-NC media) | in the clone |

newsreel is a project the agent operates inside a folder, not a library someone imports. The clone (or the Docker image) is the honest distribution today.

## What would need to change first

1. **Engine outside the package:** `newsreel` looks for `engine/` next to the repository. It would need a `newsreel setup-engine` command that copies `package.json` / `package-lock.json` (shipped as package data) to a user folder and runs `npm ci` there.
2. **Skill as a template:** `newsreel init-project <folder>` copying `.claude/skills/newsreel`, `config/channel.example.json` and `AGENTS.md` into a new channel folder.
3. **Demo media downloaded on demand** (from a GitHub release asset) instead of shipped.
4. **Trusted publishing:** a `release.yml` workflow that builds the sdist and wheel on a tag and publishes with PyPI's trusted publisher (OIDC), so no PyPI token is ever stored.
5. **Version from the tag** (`setuptools-scm`) so the wheel and the Git tag cannot disagree.

## If you decide to publish

- Reserve the name only with a working release; an empty placeholder package is against PyPI's policy.
- Publish first to TestPyPI and install from there in a clean venv.
- Keep `pyproject.toml` metadata as it is: description, keywords, classifiers, URLs and `package-data` for the locale files are already set.

Tracked in the [roadmap](roadmap.md).
