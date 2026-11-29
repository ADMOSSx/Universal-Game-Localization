# Security Policy

## Reporting a vulnerability

Please report security vulnerabilities **privately** — do not open a public issue for them.

- Open a **private security advisory** via the GitHub repository **Security** tab
  (Security → Report a vulnerability), or
- Use GitHub’s private vulnerability reporting flow for this repository.

The maintainer will acknowledge the report and work on a fix before any public disclosure. Please allow reasonable time for a fix and coordinated disclosure.

## What NOT to include in a report

- **No game files** — do not attach or link to game files, installers, or archives.
- **No extracted copyrighted text** — do not include large excerpts of a game’s text, dialogue, or assets.
- **No credentials** — never include passwords, API keys, tokens, or other secrets. If you accidentally include one, rotate/revoke it immediately and say so in the report.
- Only include the minimum reproduction details needed to understand the issue (affected script/version, steps, and a short sanitized example).

## Supported versions

| Version | Supported |
| ------- | --------- |
| v1.4.0  | ✅ Fully supported |
| Older versions | Best-effort fixes only; please upgrade to v1.4.0 first and confirm the issue still reproduces. |

## Notes

- This project **never asks for credentials** — not your game accounts, store accounts, API keys, or passwords. Any message asking for them is not from this project.
- The localization scripts are read-only with respect to the game folder and never require credentials to run.
