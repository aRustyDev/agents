# Experimental required-check inventory

This is an isolated, read-only research component for issue #869. It is **not**
the `github-repo-config` skill, a settings preview, an approval, or a required
check cutover implementation. It always reports `BLOCKED` and exits 1 for a
completed inventory; invalid CLI inputs exit 2. The normal output cannot be
used as proof that a policy write is authorized or safe.

The collector constructs initial `https://api.github.com` URLs and uses the
installed `gh` CLI with `--method GET`. It accepts a named repository, its expected positive numeric
ID, and an exact branch. It reads the repository and branch, classic branch
protection, branch-effective rules, repository and inherited ruleset summaries,
check suites and each suite's check runs, and commit statuses at the branch tip.
The repository identity and branch SHA are read again afterward. It emits only
selected metadata, not tokens, check descriptions, or raw API responses. The
caller should use a trusted `gh` executable, configuration and redirect chain,
and a credential with read access to the complete policy and checks inventory.
The tool does not independently confine or verify redirects followed inside `gh`
and cannot prove that the credential sees every required object.

The adapter requests page numbers explicitly, without `gh --paginate`. It checks
each returned pagination link's HTTPS host, exact endpoint or canonical
numeric-repository endpoint, query and page sequence before requesting the next
page. Headers are discarded rather than emitted. The collector bounds output
while streaming (with one extra byte to detect overflow), uses a 60-second
aggregate deadline, caps total bytes and
requests, caps each endpoint at 50 pages and limits individual reads to 30
seconds. The operating system and subprocess cleanup may add overhead. Object
endpoints with `total_count` must agree across pages and with the number of
returned entries. It enumerates check suites before their
check runs rather than relying on the reference check-runs endpoint's 1,000
suite limit. A terminal 100-row array page without a next link is treated as
ambiguous, even if exactly 100 rows is legitimate. Requests, page boundaries, rules, checks, and identity reads are
not an atomic snapshot. Counts and the final branch/identity recheck can catch
some drift, not all concurrent changes or changes that are subsequently undone.
Transport timeouts, malformed responses, missing sections, unverifiable `404`s,
unsupported values, bounds, collisions, and identity mismatches are blockers.
A `404` is not treated as evidence that a branch has no protection.

Names repeated among check runs or commit statuses, and names shared between
the two, are flagged for review. Repetition may have benign explanations such
as reruns; this component cannot identify unique producers from a name alone.
It records App IDs for check runs and required checks when visible, but it does
not authenticate a job, event, workflow, run attempt, PR, or test command.
Checks on a branch tip do not prove that a replacement was exercised on the
protected PR or merge-queue path. No fixture-provided boolean or green status
can change the hard `BLOCKED` result.

Important gaps include classic-rule precedence and selectors across sibling
and future refs, full ruleset details and bypass actors, hidden or unreadable
organization policy, complete protected-event pass/failure/exclusion evidence,
app-source identity qualification, and the race between observations and a later
write. A settings owner must resolve those independently, approve an exact
repository and diff, and provide a documented server-enforced conditional
write or verified single-writer window with fresh read-back. Existing required
checks and other protections must be preserved through any separately owned
cutover. This prototype does not implement or authorize such a write.

## Incumbent-preservation evidence and blocker

In [fixture PR #10](https://github.com/aRustyDev/issue-868-protection-fixture/pull/10),
the synthetic incumbent `Issue865 incumbent fixture` from GitHub Actions App
15368 remained required while `CI gate` from the same App was added. Both were
still required when a failed-only rerun was blocked and when the full rerun
passed. The fixture used an adapted caller, and the incumbent was not removed;
these observations do not establish a production cutover.

**Blocked:** No production branch with an incumbent has been selected for this
migration. The settings owner must identify the repository, branch, incumbent
and replacement identities, affected sibling and inherited rules, and approve
the exact change. The replacement needs protected-event pass, real-failure,
and legitimate-exclusion evidence, including merge-queue events where used.
Keep the incumbent producer and requirement active while collecting that
evidence. Add the replacement alongside the incumbent, or use a documented
supported atomic update, then verify effective read-back before a separately
authorized retirement. Continue the old producer on any sibling that still
requires it. If visibility, producer identity, evidence, authorization, or a
server-enforced precondition or verified single-writer window is missing, do
not retire the incumbent. [Issue #869](https://github.com/aRustyDev/agents/issues/869)
tracks the settings implementation and cutover.

Example read-only use, after confirming the target ID and permissions:

```sh
python3 experiments/repo-init-required-checks/preview.py \
  --repository OWNER/REPO --repository-id REPOSITORY_ID --branch main
```

Run the offline mock tests without GitHub access:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s experiments/repo-init-required-checks/tests -v
```

References: [GitHub check runs](https://docs.github.com/en/rest/checks/runs),
[branch rules](https://docs.github.com/en/rest/repos/rules),
[branch protection](https://docs.github.com/en/rest/branches/branch-protection),
and the approved [#846 plan](https://github.com/aRustyDev/agents/issues/846#issuecomment-7246932910).
