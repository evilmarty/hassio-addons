# AGENTS.md

## Wrapping an upstream image

Pin the upstream `FROM` image tag in `Dockerfile` to match the addon's `config.yaml` `version` so Dependabot updates (`.github/workflows/dependabot-update.yml`) keep them in sync.
