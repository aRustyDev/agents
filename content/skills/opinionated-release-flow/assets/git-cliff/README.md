# Git-cliff changelog preview

`cliff.toml` and `managed-section.md` are starter assets. The read-only
`../release/preview.py` accepts a reviewed exact baseline commit, head commit,
proposed stable version, render date, Git-cliff executable and independently
obtained SHA-256. It invokes Git-cliff 2.14.2 offline with external commands
disabled, compares the returned commit inventory and messages against Git, and
renders the supported body bullets, breaking descriptions and `ref:` trailers.
It excludes no commit automatically. The tool binary and configuration are
snapshotted for the invocation; library dependencies and the process owner
remain trusted. A CLI result is not an authorization verdict.

The section adapter creates a changelog if absent or updates the exact version
inside one pair of managed markers. It preserves the byte sequence before and
after those markers and preserves other managed version sections. Existing
unmarked changelogs, duplicate or fenced markers, fenced or commented managed content,
shallow or merge history, unsupported message formats, and unauthenticated
release housekeeping block the preview. It currently supports single-line
category bullets and `#123` or `owner/repo#123` references. Comments, fenced
examples, multiline entries, extra trailers, HTTPS tracker references, and the
full #847 Gitmoji policy require a separately qualified adapter. A blocked
preview is not a successful idempotence check.

Independently establish the last published stable baseline, first-release
boundary, final head and authenticated squash history before invoking this
preview. RC tags never select the baseline: the caller supplies its exact SHA.
To use a generated digest for a stage or publication decision, the owner must
separately authenticate the approved notes and recompute the exact range after
squash. `verify_reviewed_notes` is a comparison helper only; no publisher or
independent admission policy is wired to it. Producer, signer, target, writer
and authorization qualifications remain separate and mandatory.

Real CLI tests in `tests/test_changelog.py` run only when Git-cliff 2.14.2 is
available on `PATH`; otherwise they are skipped. A green default plugin test
without that binary does not qualify the rendering. Run that suite explicitly
with the pinned binary and validate its digest before accepting evidence.
