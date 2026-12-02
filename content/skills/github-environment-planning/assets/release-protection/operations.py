"""GitHub-backed release operation verification for the protection policy.

The evidence provider is a separately trusted integration. It must verify signed
issuance, observer and stage evidence rather than returning requester claims.
"""
from dataclasses import dataclass
import re
from typing import Optional
from urllib.parse import quote
from graph_evidence import JobListing


class OperationDenied(Exception):
    """Required release evidence is missing, stale, or ambiguous."""


def _require(value, message):
    if not value:
        raise OperationDenied(message)


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def _positive(value):
    return type(value) is int and value > 0


@dataclass(frozen=True)
class OperationConfig:
    owner: str
    repo: str
    repository_id: int
    default_branch: str
    release_bot_id: int
    release_app_id: int
    release_installation_id: int
    release_head_ref: str
    observer_workflow_id: int
    observer_workflow_path: str
    stage_workflow_id: int
    stage_max_jobs: int
    squash_stage_workflow_id: Optional[int] = None


class OperationVerifier:
    """Authorize operation only when GitHub facts and trusted evidence agree.

    The caller must supply a qualified evidence provider with documented
    methods. It must authenticate each receipt independently; it is not an
    interface for workflow dispatch inputs or unsigned request JSON.
    """

    def __init__(self, config, evidence):
        self.config = config
        self.evidence = evidence
        self.prefix = f"/repos/{quote(config.owner, safe='')}/{quote(config.repo, safe='')}"

    def __call__(self, snapshot, github):
        try:
            self.verify(snapshot, github)
            return True
        except (OperationDenied, KeyError, TypeError, AttributeError, ValueError):
            return False

    def _run(self, github, run_id, attempt):
        _require(_positive(run_id) and _positive(attempt), "Invalid run identity")
        return github.get(f"{self.prefix}/actions/runs/{run_id}/attempts/{attempt}")

    def _check_success(self, run, run_id, attempt, workflow_id):
        _require(type(run.get("id")) is int and run["id"] == run_id
                 and type(run.get("run_attempt")) is int and run["run_attempt"] == attempt
                 and type(run.get("workflow_id")) is int and run["workflow_id"] == workflow_id
                 and run.get("status") == "completed" and run.get("conclusion") == "success"
                 and type(run.get("repository", {}).get("id")) is int
                 and run["repository"]["id"] == self.config.repository_id,
                 "Run attempt does not identify a successful trusted workflow")

    def _compare(self, github, ancestor, descendant):
        _require(_sha(ancestor) and _sha(descendant), "Invalid comparison SHA")
        comparison = github.get(f"{self.prefix}/compare/{ancestor}...{descendant}")
        _require(comparison.get("status") in ("ahead", "identical"), "Required ancestry not verified")

    def _pull(self, github, number, state):
        _require(_positive(number), "Invalid release PR number")
        pr = github.get(f"{self.prefix}/pulls/{number}")
        _require(type(pr.get("number")) is int and pr["number"] == number and pr.get("state") == state
                 and type(pr.get("user", {}).get("id")) is int
                 and pr["user"]["id"] == self.config.release_bot_id
                 and type(pr.get("base", {}).get("repo", {}).get("id")) is int
                 and pr["base"]["repo"]["id"] == self.config.repository_id
                 and pr["base"].get("ref") == self.config.default_branch
                 and type(pr.get("head", {}).get("repo", {}).get("id")) is int
                 and pr["head"]["repo"]["id"] == self.config.repository_id
                 and pr["head"].get("ref") == self.config.release_head_ref
                 and _sha(pr["head"].get("sha")), "Release PR identity, origin, or refs do not match")
        return pr

    def _signed_head(self, github, snapshot, pr, head):
        _require(pr["head"]["sha"] == head, "Release PR head has changed")
        commit = github.get(f"{self.prefix}/commits/{head}")
        _require(commit.get("sha") == head and commit.get("commit", {}).get("verification", {}).get("verified") is True,
                 "Release commit is not verified")
        _require(self.evidence.verify_issuance(snapshot, pr, commit, github) is True,
                 "Authenticated App issuance is not verified")

    def _stage(self, github, snapshot, receipt, kind, source, assets_digest):
        _require(kind in ('candidate', 'squash'), "Invalid stage evidence kind")
        workflow_id = (self.config.squash_stage_workflow_id
                       if kind == 'squash' and self.config.squash_stage_workflow_id is not None
                       else self.config.stage_workflow_id)
        _require(_positive(workflow_id), "Invalid configured stage workflow")
        _require(isinstance(receipt, dict) and receipt.get("kind") == kind
                 and receipt.get("source_sha") == source
                 and receipt.get("result") == "success"
                 and _positive(receipt.get("run_id")) and _positive(receipt.get("run_attempt"))
                 and _positive(receipt.get("job_id")) and _positive(receipt.get("check_run_id"))
                 and type(receipt.get("workflow_id")) is int
                 and receipt["workflow_id"] == workflow_id,
                 "Stage receipt identity does not match")
        if assets_digest is not None:
            _require(receipt.get("assets_digest") == assets_digest, "Stable asset inventory differs from stage")
        run = self._run(github, receipt["run_id"], receipt["run_attempt"])
        self._check_success(run, receipt["run_id"], receipt["run_attempt"], workflow_id)
        _require(type(run.get("head_repository", {}).get("id")) is int
                 and run["head_repository"]["id"] == self.config.repository_id
                 and run.get("head_branch") == self.config.default_branch and _sha(run.get("head_sha")),
                 "Stage workflow did not run from the trusted default branch")
        try:
            listing = github.list_attempt_jobs(self.config.owner, self.config.repo, self.config.repository_id,
                                              receipt["run_id"], receipt["run_attempt"],
                                              max_jobs=self.config.stage_max_jobs)
        except Exception as error:
            raise OperationDenied("Stage job listing is unavailable") from error
        _require(isinstance(listing, JobListing) and listing.complete is True
                 and type(listing.run_id) is int and listing.run_id == receipt["run_id"]
                 and type(listing.attempt) is int and listing.attempt == receipt["run_attempt"]
                 and isinstance(listing.jobs, tuple) and type(listing.total_count) is int
                 and 0 < listing.total_count == len(listing.jobs) <= self.config.stage_max_jobs,
                 "Stage job listing is incomplete")
        ids = set()
        check_urls = set()
        check_prefix = f"{github.origin}{self.prefix}/check-runs/"
        matched = []
        for job in listing.jobs:
            _require(isinstance(job, dict) and _positive(job.get("id")) and job["id"] not in ids
                     and type(job.get("run_id")) is int and job["run_id"] == receipt["run_id"]
                     and type(job.get("run_attempt")) is int and job["run_attempt"] == receipt["run_attempt"]
                     and job.get("head_sha") == run["head_sha"], "Stage job listing is inconsistent")
            url = job.get("check_run_url")
            _require(isinstance(url, str)
                     and re.fullmatch(re.escape(check_prefix) + r"[1-9][0-9]{0,19}", url)
                     and url not in check_urls,
                     "Stage check-run listing is ambiguous or invalid")
            ids.add(job["id"])
            check_urls.add(url)
            if job["id"] == receipt["job_id"]:
                matched.append(job)
        check_url = f"{check_prefix}{receipt['check_run_id']}"
        _require(len(matched) == 1 and matched[0].get("check_run_url") == check_url
                 and matched[0].get("status") == "completed" and matched[0].get("conclusion") == "success",
                 "Stage job or check-run identity is not successful")
        _require(self.evidence.verify_stage_receipt(snapshot, receipt, run, github) is True,
                 "Stage receipt signature, job, or provenance is not verified")

    def verify(self, snapshot, github):
        cfg = self.config
        _require(all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", value)
                     for value in (cfg.owner, cfg.repo)), "Invalid repository")
        _require(all(_positive(value) for value in (cfg.repository_id, cfg.release_bot_id, cfg.release_app_id,
                                                    cfg.release_installation_id, cfg.observer_workflow_id,
                                                    cfg.stage_workflow_id, cfg.stage_max_jobs))
                 and cfg.stage_max_jobs <= 10000
                 and (cfg.squash_stage_workflow_id is None or _positive(cfg.squash_stage_workflow_id)),
                 "Missing configured identities or invalid stage job limit")
        _require(isinstance(cfg.default_branch, str) and cfg.default_branch and isinstance(cfg.release_head_ref, str)
                 and cfg.release_head_ref and cfg.observer_workflow_path.startswith(".github/workflows/"),
                 "Missing protected refs or observer workflow")
        _require(isinstance(snapshot, dict) and type(snapshot.get("repository_id")) is int
                 and snapshot["repository_id"] == cfg.repository_id and _sha(snapshot.get("sha"))
                 and snapshot.get("ref") == f"refs/heads/{cfg.default_branch}", "Wrong repository or ref")
        webhook_ref = snapshot.get("webhook_ref")
        _require(webhook_ref in (cfg.default_branch, snapshot["ref"]), "Wrong signed webhook ref")
        if webhook_ref == cfg.default_branch:
            _require(self.evidence.verify_source_ref(snapshot, github) is True,
                     "Bare webhook ref is not independently bound to the default branch")
        _require(_positive(snapshot.get("installation_id"))
                 and snapshot["installation_id"] != cfg.release_installation_id,
                 "The policy installation must be separate from the release App")
        _require(self.evidence.verify_protections(snapshot, github) is True,
                 "Independent environment and branch protections are unverified")
        _require(self.evidence.verify_release_app(snapshot, cfg.release_app_id, cfg.release_installation_id, github) is True,
                 "Release App or installation is unverified")
        branch = github.get(f"{self.prefix}/branches/{quote(cfg.default_branch, safe='')}")
        current = branch.get("commit", {}).get("sha")
        self._compare(github, snapshot["sha"], current)
        operation = snapshot.get("operation")
        if operation == "bootstrap":
            _require(snapshot.get("event") == "push", "Bootstrap requires a protected push")
            _require(self.evidence.verify_bootstrap(snapshot, github) is True,
                     "Bootstrap baseline, writer, or prior PR is unverified")
            return
        if operation == "rc_update":
            _require(snapshot.get("event") == "workflow_run", "RC update requires a trusted observer")
            observed = self.evidence.resolve_observer(snapshot, github)
            _require(isinstance(observed, dict) and _positive(observed.get("run_id"))
                     and _positive(observed.get("attempt")) and _positive(observed.get("pr_number"))
                     and _sha(observed.get("head_sha")), "Observer linkage is unavailable")
            run = self._run(github, observed["run_id"], observed["attempt"])
            self._check_success(run, observed["run_id"], observed["attempt"], cfg.observer_workflow_id)
            _require(run.get("event") == "pull_request" and run.get("path", "").split("@", 1)[0] == cfg.observer_workflow_path
                     and type(run.get("head_repository", {}).get("id")) is int
                     and run["head_repository"]["id"] == cfg.repository_id,
                     "Observer run or origin does not match")
            associations = run.get("pull_requests")
            _require(isinstance(associations, list) and len(associations) == 1
                     and associations[0].get("number") == observed["pr_number"]
                     and associations[0].get("head", {}).get("sha") == observed["head_sha"],
                     "Observer run does not identify exactly one PR head")
            pr = self._pull(github, observed["pr_number"], "open")
            self._signed_head(github, snapshot, pr, observed["head_sha"])
            return
        if operation == "stable_publish":
            _require(snapshot.get("event") == "push", "Stable publish requires a protected push")
            release = self.evidence.resolve_stable(snapshot, github)
            _require(isinstance(release, dict) and _positive(release.get("pr_number"))
                     and _sha(release.get("final_head")) and _sha(release.get("squash_sha"))
                     and isinstance(release.get("assets_digest"), str)
                     and re.fullmatch(r"sha256:[0-9a-f]{64}", release["assets_digest"]),
                     "Stable identity or asset inventory is unavailable")
            pr = self._pull(github, release["pr_number"], "closed")
            _require(pr.get("merged") is True and pr.get("merge_commit_sha") == release["squash_sha"],
                     "Exact reviewed squash merge does not match")
            self._signed_head(github, snapshot, pr, release["final_head"])
            self._compare(github, release["squash_sha"], snapshot["sha"])
            squash = github.get(f"{self.prefix}/commits/{release['squash_sha']}")
            _require(squash.get("sha") == release["squash_sha"]
                     and squash.get("commit", {}).get("verification", {}).get("verified") is True,
                     "Squash commit signature is unverified")
            _require(self.evidence.verify_merge(snapshot, pr, squash, github) is True,
                     "Final-head review, squash policy, or protected push inclusion is unverified")
            self._stage(github, snapshot, release.get("candidate_stage"), "candidate", release["final_head"], None)
            self._stage(github, snapshot, release.get("squash_stage"), "squash", release["squash_sha"], release["assets_digest"])
            _require(self.evidence.verify_publication(snapshot, release, github) is True,
                     "Stable tag, immutability, or publication policy is unverified")
            return
        raise OperationDenied("Unknown release operation")
