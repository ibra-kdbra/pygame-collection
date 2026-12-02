# Roadmap

Arcadium is delivered in phases. Each phase ends with automated headless tests,
a screenshot review of every screen it touched, fixes, and then a commit.

| Phase | Scope | Status |
|---|---|---|
| 0 | Audit, license, security policy, project metadata | Done |
| 1 | Engine (scenes, input, tweening, audio synth, storage, rendering helpers, UI kit, mini 3D renderer) and the launcher hub | Planned |
| 2 | Rewrites of the arcade / hypercasual games | Planned |
| 3 | Rewrites of the classic, board and puzzle games | Planned |
| 4 | Rewrites of the platformers and action games, built-in level editor | Planned |
| 5 | New original games in genres popular from 2000 to 2020 | Planned |
| 6 | 3D and pseudo-3D games | Planned |
| 7 | Web build (WebAssembly), CI, security hardening | Planned |
| 8 | Legacy removal, documentation, full QA pass | Planned |

## Principles

1. **UI/UX first.** One design system, one set of controls, keyboard, mouse,
   touch and gamepad everywhere, pause on focus loss, readable at any window
   size, accessible motion settings.
2. **Performance second.** Frame-rate independent simulation, cached text and
   shapes, pooled particles, GPU-scaled presentation, no per-frame allocations
   in hot paths.
3. **Original work only.** No third-party code or assets. Everything visual is
   drawn in code, every sound is synthesized, names are our own.
4. **Secure by default.** JSON only, validated and size-limited, no dynamic
   code execution, no network access.

## Ideas for later

- Online leaderboards (opt-in, behind a separate service)
- Daily challenge seeds shared across all games
- Controller remapping UI
- More 3D titles once a GPU renderer is available on the web build
