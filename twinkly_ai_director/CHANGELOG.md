# Changelog

## 1.1.4 — Daytime brightness

- Accept scene brightness up to 100%; daytime cap 100%, evening cap 23%, overnight cap 10% (Europe/Warsaw).
- Full-brightness local fallback, still subject to daypart caps. Preserve lower explicitly requested scene brightness.
- Log validation rejection reason and requested/effective brightness and existing controller brightness.
- No global brightness writes; manual override and power-state protection unchanged.
- Added regression coverage; hardware and Supervisor build not yet verified.

## 1.1.3 — Continuous Animation

- Continuous local GIF and automatic scene playback, with cached scenes and a local blue ribbon fallback.
- Reject unintended uniform frames at normal and night brightness.
- Keep two-second transitions, photographic mapping, and bounded connection recovery.
- Preserve manual control; do not force RT after a possible manual override.
- Public Supervisor repository metadata and installation documentation.
- 14 local tests passed; Supervisor build and physical 1.1.3 playback remain unverified.
