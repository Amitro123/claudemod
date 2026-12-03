# Auditor changelog

## Unreleased

## 0.1.3 (2026-12-03)

A quoted `curl -u` credential with an escaped quote inside is masked whole.

- Fixed: in `decide.py`'s `mask_secrets()` (the copy of inspector's), a quoted `curl -u` credential ended at an escaped quote of its own kind, so `curl -u "alice:pa\"ss" url` showed `ss"` (the json.dumps form too). A backslash inside a quoted credential now escapes the next character; the plain quoted branches stay as the fallback (a sibling of the argument-list fix, found by the inspector run of 2026-12-03).

## 0.1.2 (2026-12-03)

Masking: an argument-list curl credential holding the other quote character is hidden whole.

- Fixed: in `decide.py`'s `mask_secrets()` (the copy of inspector's), the argument-list form of `curl -u` (`["curl", "-u", "alice:pw"]`) ended the value at the first quote of either kind, so `["curl", "-u", "alice:pa'ssw0rd"]` showed `'ssw0rd`, and a user holding the other quote was not masked at all (open-items 13). The value now ends only at the quote kind that opened it, an escaped quote of that kind inside it included (JSON text, and text dumped twice).

## 0.1.1 (2026-12-02)

The table refuses a row holding a compound key name (`SECRET_KEY=`, `SESSION_KEY=`, `ENCRYPTION_KEY=`, `SIGNING_KEY=`) instead of printing its value.

- Fixed: the table took a row holding `SECRET_KEY=<value>`, `SESSION_KEY=`, `ENCRYPTION_KEY=` or `SIGNING_KEY=` and printed the value: the masker it shares with the inspector (`scripts/decide.py`, a byte copy) didn't know those names. It refuses such a row now.

## 0.1.0 (2026-12-01)

- Added: the audit, moved out of the inspector plugin (inspector 0.9.0's `/inspector:audit`) into a plugin of its own.
  The skill, its scripts (`context.py`, `scan.py`, `board.py`, `table.py`) and its two agents are unchanged apart from
  their names: `/auditor:audit`, `auditor:auditor`, `auditor:audit-verifier`. Install it with
  `/plugin install auditor@claudemod`.
- Changed: `table.py` loads the secret masker from `scripts/decide.py` next to it, a byte-identical copy of the
  inspector's `skills/inspect/scripts/decide.py` (an installed plugin cannot read another plugin's files).
  `tests/test_copies.py` fails when the two differ, as retro's test does for `board.py`.
- Includes the inspector's 2026-12-01 review fixes to the audit scripts (findings 3, 4 and 11: the email allowlist on
  a DNS-label boundary, board records checked against their schema, remote URLs split with `urlsplit`).
