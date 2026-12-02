# Security Policy

## Supported versions

Only the latest release on the `main` branch receives fixes.

## Reporting a vulnerability

Please open a private security advisory on GitHub
(**Security → Advisories → Report a vulnerability**) instead of a public issue.
Include steps to reproduce and the affected version. You can expect an initial
response within a week.

## Hardening notes

The project is designed so that nothing it reads from disk or the browser can
execute code:

- **No `pickle`, `eval` or `exec`.** Save data and level files are plain JSON
  and are validated field by field when loaded. Malformed or oversized data is
  ignored and replaced with defaults.
- **Bounded input.** Level files and save blobs are size-limited before parsing,
  and every numeric value is clamped to a sane range.
- **No network access.** The games never open sockets or fetch remote content.
- **Sandboxed paths.** User levels are addressed by a validated slot name, never
  by a free-form path, so a crafted name cannot escape the save directory.
- **Least-privilege CI.** Workflows get a read-only token by default, never
  persist checkout credentials, pin the web build tool to an exact version,
  and CodeQL scans every change to `main`. Dependabot keeps actions and
  Python dependencies current.
- **Isolated web bundle.** The browser build stages only the `arcadium`
  package and its entry script, so nothing else in the repository is published.
