# 0005. Card data problems are reported for Brandon to fix, not patched silently

## Status

Accepted, 2026-12-12 (Brandon).

## Context

`cards.yaml` is maintained by hand from printed cards, and Brandon knows the
cards. Automated tools (and agents) can find likely problems (missing images,
missing finishes, misplaced fields, odd capitals), but a guess written into
the data looks exactly like a checked fact.

## Decision

- `invoke validate` reports problems and changes nothing. `--only` limits it
  to named checks; `--out FILE` writes Markdown. `invoke validate --help`
  lists the checks.
- Fixes go into `cards.yaml` by Brandon, or by an agent only when Brandon
  explicitly asks for that specific change.
- A deliberate exception is recorded in the check itself (for example the
  name-capital exceptions in `scripts/validate_data.py`), so the report shows
  only real problems.

## Alternatives considered

- **Auto-fix in the build.** Fast, but wrong guesses would ship to the apps
  with nobody having looked.

## Consequences

- A bulk change is fine once Brandon has decided the rule (as with 0006); the
  rule then goes into the check, so new cards are held to it.
- The build's own checks (`validate_cards.py`, `invoke check`) still stop a
  deploy on hard errors such as a duplicate `db_uuid`.

## Related decisions

- 0002: the file these reports are about.
