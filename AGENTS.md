# AGENTS.md — fdroid-repo

Signed maturity-gated dual-channel (`/repo` & `/dev/repo`) F-Droid repository builder for FOSSRevive apps.

## Host Guards (MANDATORY)
- **GitHub API:** Use Python `urllib` + `git credential fill` (or `GITHUB_TOKEN` env) **ONLY**. NEVER invoke `gh.exe`.
- **Channel Isolation:** `nightly-*` tags are strictly Obtainium-only and MUST NEVER enter `/repo` or `/dev/repo`.
- **Android / Gradle:** NEVER run local Android Gradle builds on JDK 27.
- **Secrets:** NEVER commit, print, or log keystores (`.p12`/`.jks`), passwords, API keys, or tokens.
- **Permanent Logs:** NEVER touch permanent `agy/logs/weekly/` or Gemini 9+1 logs.
- **Auth Safety:** NEVER automate Google OAuth login or account cycling.
- **RAM / Colibri:** Keep `colibri` off.

## Testing & Dispatch
- Run unit tests: `python -m unittest discover -s tests`
- Dispatch `update-repo.yml` via GitHub REST API (`urllib` + `git credential fill`) after pushing `origin main`.
