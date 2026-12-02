#!/usr/bin/env python3
"""Preview or sync an explicitly targeted Cloudflare-native roadmap."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from datetime import date
from graphlib import CycleError, TopologicalSorter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlsplit

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
WORK_ID = re.compile(r"W-[0-9]{3,}")
REPOSITORY = re.compile(
    r"(?:(?P<host>[a-z0-9]+(?:[.-][a-z0-9]+)*)/)?"
    r"(?P<owner>[a-z0-9][a-z0-9-]*)/(?P<name>[a-z0-9_.-]+)",
    re.IGNORECASE | re.ASCII,
)
MARKER_PREFIX = "<!-- cloudflare-native:"
MANAGED_BEGIN = "<!-- cloudflare-native-managed:begin -->"
MANAGED_END = "<!-- cloudflare-native-managed:end -->"
LINKS_BEGIN = "<!-- cloudflare-native-phase-links:begin -->"
LINKS_END = "<!-- cloudflare-native-phase-links:end -->"
PHASE_PLAN = re.compile(
    r"(?:[a-z0-9]+(?:-[a-z0-9]+)*/)*phase/[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*/"
    r"[fc]-[0-9]{3,}-[a-z0-9]+(?:-[a-z0-9]+)*\.md"
)
UNMANAGED = object()
ISSUE_FIELDS = {"Priority", "Uncertainty", "Complexity"}
ISSUE_API_VERSION = ("--header", "X-GitHub-Api-Version: 2026-03-10")


class PublicationError(Exception):
    """The manifest, local state, or GitHub response prevents publication."""


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PublicationError(f"Cannot read {path}: {error}") from error


def canonical_repository(value):
    match = REPOSITORY.fullmatch(value) if isinstance(value, str) else None
    if not match or match["name"] in {".", ".."}:
        raise PublicationError("Repository must be [HOST/]OWNER/REPO.")
    return f"{match['host'] or 'github.com'}/{match['owner']}/{match['name']}".lower()


def metadata_name(value):
    return (
        isinstance(value, str)
        and bool(value)
        and value == value.strip()
        and value.splitlines() == [value]
        and "\0" not in value
    )


@dataclass(frozen=True)
class Draft:
    title: str
    body: str
    blocked_by: tuple[str, ...]
    milestone: object
    phase_plans: tuple[str, ...]
    issue_type: str | None
    labels: tuple[str, ...]
    issue_fields: dict[str, str]

    @property
    def metadata(self):
        return {
            **({"type": self.issue_type} if self.issue_type else {}),
            **({"labels": list(self.labels)} if self.labels else {}),
            **({"fields": self.issue_fields} if self.issue_fields else {}),
        }


@dataclass(frozen=True)
class Manifest:
    slug: str
    repository: str | None
    drafts: dict[str, Draft]
    order: tuple[str, ...]
    schema_version: int
    roadmap_branch: str | None
    snapshot: dict
    directory: str
    milestone_specs: dict[str, dict[str, str]]

    def marker(self, work_id):
        return f"{MARKER_PREFIX}{self.slug}:{work_id} -->"

    @property
    def milestone_titles(self):
        return dict.fromkeys(
            draft.milestone for draft in self.drafts.values() if isinstance(draft.milestone, str)
        )


def read_milestone_specs(specs):
    if not isinstance(specs, dict):
        raise PublicationError("milestones must be an object keyed by exact milestone title.")
    result = {}
    for title, spec in specs.items():
        if not metadata_name(title) or not isinstance(spec, dict):
            raise PublicationError("Each milestone needs an exact title and a metadata object.")
        description = spec.get("description")
        if not isinstance(description, str) or not description.strip() or "\0" in description:
            raise PublicationError(f"Milestone {title!r} needs a nonempty Markdown description.")
        fields = {"description": description}
        if "due_on" in spec:
            due_on = spec["due_on"]
            try:
                if date.fromisoformat(due_on).isoformat() != due_on:
                    raise ValueError("Noncanonical date")
            except (TypeError, ValueError) as error:
                raise PublicationError(
                    f"Milestone {title!r} due_on must be a date in YYYY-MM-DD format."
                ) from error
            fields["due_on"] = due_on
        result[title] = fields
    return result


def read_manifest(path, *, check_paths=True):  # noqa: PLR0912, PLR0915
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("slug"), str):
        raise PublicationError("The manifest requires an object with a plan slug.")
    if not SLUG.fullmatch(data["slug"]):
        raise PublicationError("The plan slug must use lowercase letters, digits, and hyphens.")
    version = data.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise PublicationError(
            "Unsupported manifest schema_version. Supported versions are 1 and 2."
        )
    repository = data.get("repository")
    if repository is not None:
        repository = canonical_repository(repository)
    branch = data.get("roadmap_branch")
    if branch is not None and (not metadata_name(branch) or not repository):
        raise PublicationError(
            "roadmap_branch needs a branch name and an explicit GitHub repository."
        )
    if not isinstance(data.get("issues"), list):
        raise PublicationError("The manifest requires an issues array.")
    milestone_specs = read_milestone_specs(data.get("milestones", {}))

    drafts = {}
    for row in data["issues"]:
        work_id = row.get("id") if isinstance(row, dict) else None
        if not isinstance(work_id, str) or not WORK_ID.fullmatch(work_id):
            raise PublicationError("Each issue requires a work ID such as W-001.")
        if work_id in drafts:
            raise PublicationError(f"Duplicate work ID {work_id}.")
        title, body, blockers = row.get("title"), row.get("body"), row.get("blocked_by")
        if (
            not isinstance(title, str)
            or not title.strip()
            or title.splitlines() != [title]
            or "\0" in title
        ):
            raise PublicationError(f"{work_id} needs a nonempty single-line title.")
        if (
            not isinstance(body, str)
            or not body.strip()
            or any(marker in body for marker in (MARKER_PREFIX, MANAGED_BEGIN, MANAGED_END))
        ):
            raise PublicationError(f"{work_id} needs a body without publication markers.")
        if not isinstance(blockers, list) or any(not isinstance(item, str) for item in blockers):
            raise PublicationError(f"{work_id} needs a blocked_by array of work IDs.")
        if len(set(blockers)) != len(blockers):
            raise PublicationError(f"{work_id} lists a blocker more than once.")
        milestone = row.get("milestone", UNMANAGED)
        if (
            milestone is not UNMANAGED
            and milestone is not None
            and (
                not isinstance(milestone, str)
                or not milestone.strip()
                or milestone != milestone.strip()
                or milestone.splitlines() != [milestone]
                or "\0" in milestone
            )
        ):
            raise PublicationError(f"{work_id} needs an exact single-line milestone title or null.")
        phase_plans = row.get("phase_plans", [])
        if not isinstance(phase_plans, list) or any(
            not isinstance(plan, str) or not PHASE_PLAN.fullmatch(plan) for plan in phase_plans
        ):
            raise PublicationError(f"{work_id} needs phase_plans paths relative to the plan root.")
        if len(set(phase_plans)) != len(phase_plans):
            raise PublicationError(f"{work_id} repeats a phase plan.")
        if check_paths:
            plan_root = path.absolute().parent.parent.resolve()
            for plan in phase_plans:
                target = (plan_root / plan).resolve()
                if not target.is_relative_to(plan_root) or not target.is_file():
                    raise PublicationError(
                        f"{work_id} phase plan is missing or outside the plan: {plan}."
                    )
        issue_type = row.get("type")
        if "type" in row and not metadata_name(issue_type):
            raise PublicationError(f"{work_id} needs an exact nonempty issue type name.")
        labels = row.get("labels", [])
        if not isinstance(labels, list) or any(not metadata_name(label) for label in labels):
            raise PublicationError(f"{work_id} needs a labels array of exact label names.")
        if len({label.casefold() for label in labels}) != len(labels):
            raise PublicationError(f"{work_id} repeats an issue label.")
        issue_fields = row.get("fields", {})
        if not isinstance(issue_fields, dict) or any(
            name not in ISSUE_FIELDS or not metadata_name(value)
            for name, value in issue_fields.items()
        ):
            raise PublicationError(
                f"{work_id} fields must use exact option names for Priority, Uncertainty, or Complexity."
            )
        if version == 2:
            missing = ISSUE_FIELDS.difference(issue_fields)
            if not issue_type:
                missing.add("type")
            if not labels:
                missing.add("labels")
            if missing:
                raise PublicationError(
                    f"{work_id} is missing required issue metadata: {', '.join(sorted(missing))}."
                )
        drafts[work_id] = Draft(
            title,
            body,
            tuple(blockers),
            milestone,
            tuple(phase_plans),
            issue_type,
            tuple(labels),
            issue_fields,
        )

    for work_id, draft in drafts.items():
        missing = set(draft.blocked_by) - drafts.keys()
        if missing:
            raise PublicationError(f"{work_id} has unknown blockers: {', '.join(sorted(missing))}.")
    try:
        graph = {work_id: draft.blocked_by for work_id, draft in drafts.items()}
        order = tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        raise PublicationError(f"Issue dependency cycle: {' → '.join(error.args[1])}.") from error
    directory = roadmap_directory(path, data["slug"])
    return Manifest(
        data["slug"], repository, drafts, order, version, branch, data, directory, milestone_specs
    )


def run_gh(*args, payload=None):
    try:
        result = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            input=json.dumps(payload) if payload is not None else None,
            cwd=tempfile.gettempdir(),
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except FileNotFoundError as error:
        raise PublicationError("GitHub CLI (gh) is required to publish.") from error
    except subprocess.TimeoutExpired as error:
        raise PublicationError(f"gh {args[0]} did not return before the timeout.") from error
    if result.returncode:
        message = next((line for line in result.stderr.splitlines() if line.strip()), "")
        raise PublicationError(f"gh {args[0]} failed ({result.returncode}). {message}".rstrip())
    return result.stdout.strip()


class GitHub:
    def __init__(self, manifest):
        self.manifest = manifest
        self.host, self.owner, self.name = manifest.repository.split("/")
        if (os.getenv("GH_HOST") or "github.com").lower() != self.host:
            raise PublicationError(
                "The selected GitHub CLI host does not match the issue destination."
            )
        self.repo_path = f"repos/{self.owner}/{self.name}"

    def api(self, path="", *options, payload=None):
        return self.request(f"{self.repo_path}{path}", *options, payload=payload)

    def request(self, endpoint, *options, payload=None):
        if payload is not None:
            options += ("--input", "-")
        result = run_gh("api", endpoint, *options, payload=payload)
        if not result:
            return None
        try:
            return json.loads(result)
        except ValueError as error:
            raise PublicationError(f"GitHub did not return JSON for {endpoint}.") from error

    def preflight(self):
        repository = self.api()
        url = urlsplit(repository.get("html_url", ""))
        if (
            url.scheme != "https"
            or url.netloc.lower() != self.host
            or (repository.get("full_name", "").lower() != f"{self.owner}/{self.name}")
        ):
            raise PublicationError("GitHub resolved the destination to a different repository.")
        if repository.get("archived") or not repository.get("has_issues"):
            raise PublicationError("The destination is archived or has issues disabled.")

    def branch_commit(self, branch):
        ref = f"refs/heads/{branch}"
        try:
            result = self.api(f"/git/ref/heads/{quote(branch, safe='/')}")
        except PublicationError as error:
            raise PublicationError(
                f"Cannot verify the pushed roadmap branch {branch!r}. {error}"
            ) from error
        target = (
            result.get("object") if isinstance(result, dict) and result.get("ref") == ref else None
        )
        commit = (
            target.get("sha")
            if isinstance(target, dict) and target.get("type") == "commit"
            else None
        )
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise PublicationError(
                f"GitHub did not return a commit for the pushed roadmap branch {branch!r}."
            )
        return commit

    def repository_fields(self):
        query = """query($owner: String!, $repo: String!, $endCursor: String) {
          repository(owner: $owner, name: $repo) {
            issueFields(first: 100, after: $endCursor) {
              nodes { ... on IssueFieldSingleSelect {
                name fullDatabaseId options { name fullDatabaseId }
              } }
              pageInfo { hasNextPage endCursor }
            }
          }
        }"""
        try:
            pages = self.request(
                "graphql",
                "--method",
                "POST",
                "--paginate",
                "--slurp",
                "-f",
                f"query={query}",
                "-f",
                f"owner={self.owner}",
                "-f",
                f"repo={self.name}",
            )
            return {
                item["name"]: (
                    int(item["fullDatabaseId"]),
                    {option["name"]: int(option["fullDatabaseId"]) for option in item["options"]},
                )
                for page in pages
                for item in page["data"]["repository"]["issueFields"]["nodes"]
                if item and item.get("name") in ISSUE_FIELDS
            }
        except (PublicationError, TypeError, KeyError, ValueError) as error:
            raise PublicationError(
                f"Cannot read issue field definitions for {self.owner}/{self.name}: {error}"
            ) from error

    def get_native_fields(self, number):
        rows = self.api(f"/issues/{number}/issue-field-values", *ISSUE_API_VERSION)
        return {
            row["issue_field_id"]: (
                (row.get("single_select_option") or {}).get("name"),
                row["value"],
            )
            for row in rows
        }

    def set_native_fields(self, number, values):
        payload = {
            "issue_field_values": [
                {"field_id": field_id, "value": value} for field_id, value in values.items()
            ],
        }
        self.api(
            f"/issues/{number}/issue-field-values",
            "--method",
            "POST",
            *ISSUE_API_VERSION,
            payload=payload,
        )

    def add_labels(self, number, labels):
        self.api(f"/issues/{number}/labels", "--method", "POST", payload={"labels": labels})

    def find_issues(self, work_ids):
        markers = {self.manifest.marker(work_id): work_id for work_id in work_ids}
        found = {}
        for page in self.api("/issues?state=all&per_page=100", "--paginate", "--slurp"):
            for issue in page:
                if "pull_request" in issue:
                    continue
                matched = markers.keys() & set((issue.get("body") or "").splitlines())
                if len(matched) > 1:
                    raise PublicationError(f"Issue #{issue['number']} has multiple work markers.")
                for marker in matched:
                    work_id = markers[marker]
                    if work_id in found and found[work_id]["number"] != issue["number"]:
                        raise PublicationError(
                            f"Multiple GitHub issues carry the marker for {work_id}."
                        )
                    found[work_id] = issue
        return found

    def get_issue(self, work_id, number):
        headers = ()
        if self.manifest.roadmap_branch and self.manifest.drafts[work_id].phase_plans:
            headers = ("--header", "Accept: application/vnd.github.full+json")
        issue = self.api(f"/issues/{number}", *headers)
        marker = self.manifest.marker(work_id)
        if "pull_request" in issue or marker not in (issue.get("body") or "").splitlines():
            raise PublicationError(
                f"Issue #{number} does not carry the expected marker for {work_id}."
            )
        return issue

    def create_issue(self, work_id):
        draft = self.manifest.drafts[work_id]
        marker = self.manifest.marker(work_id)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as body_file:
            body_file.write(f"{marker}\n\n{managed_block(draft.body)}")
            body_file.flush()
            url = run_gh(
                "issue",
                "create",
                "--repo",
                f"{self.owner}/{self.name}",
                f"--title={draft.title}",
                f"--body-file={body_file.name}",
            )
        try:
            parsed = urlsplit(url)
        except ValueError as error:
            raise PublicationError("GitHub returned an invalid issue URL.") from error
        match = re.fullmatch(r"/([^/]+)/([^/]+)/issues/([1-9][0-9]*)", parsed.path)
        if (
            parsed.scheme != "https"
            or parsed.netloc.lower() != self.host
            or not match
            or match.group(1).lower() != self.owner
            or match.group(2).lower() != self.name
        ):
            raise PublicationError("GitHub returned an unexpected issue URL.")
        return self.get_issue(work_id, match.group(3))

    def update_issue(self, number, fields):
        self.api(f"/issues/{number}", "--method", "PATCH", payload=fields)

    def find_milestones(self, titles):
        found = {}
        for page in self.api("/milestones?state=all&per_page=100", "--paginate", "--slurp"):
            for milestone in page:
                title = milestone["title"]
                if title in titles:
                    if title in found and found[title]["number"] != milestone["number"]:
                        raise PublicationError(f"Multiple GitHub milestones are named {title!r}.")
                    found[title] = milestone
        return found

    def create_milestone(self, title, spec):
        payload = {"title": title, "description": spec["description"]}
        if "due_on" in spec:
            payload["due_on"] = f"{spec['due_on']}T00:00:00Z"
        created = self.api("/milestones", "--method", "POST", payload=payload)
        milestone = self.get_milestone(created["number"])
        if milestone["title"] != title:
            raise PublicationError(f"GitHub did not confirm the milestone named {title!r}.")
        return milestone

    def get_milestone(self, number):
        return self.api(f"/milestones/{number}")

    def get_blockers(self, issue):
        path = f"/issues/{issue['number']}/dependencies/blocked_by?per_page=100"
        pages = self.api(path, "--paginate", "--slurp")
        return {item["id"] for page in pages for item in page}

    def add_blocker(self, issue, blocker_id):
        path = f"/issues/{issue['number']}/dependencies/blocked_by"
        self.api(path, "--method", "POST", "--field", f"issue_id={blocker_id}")

    def remove_blocker(self, issue, blocker_id):
        path = f"/issues/{issue['number']}/dependencies/blocked_by/{blocker_id}"
        self.api(path, "--method", "DELETE")


class Journal:
    def __init__(self, path, manifest):
        self.path = path
        self.identity = {"repository": manifest.repository, "slug": manifest.slug}
        self.issues = {}
        self.managed = {}
        self.milestones = {}
        if path.exists():
            data = read_json(path)
            if not isinstance(data, dict) or any(
                data.get(key) != val for key, val in self.identity.items()
            ):
                raise PublicationError(
                    "The publication state belongs to a different plan or repository."
                )
            self.issues = data.get("issues")
            if not isinstance(self.issues, dict) or any(
                not WORK_ID.fullmatch(key)
                or (value is not None and (type(value) is not int or value < 1))
                for key, value in self.issues.items()
            ):
                raise PublicationError("The publication state has invalid issue records.")
            self.managed = data.get("managed", {})
            if not isinstance(self.managed, dict) or any(
                key not in self.issues
                or not isinstance(record, dict)
                or any(
                    not isinstance(record.get(field, {}), dict)
                    for field in ("blockers", "verified_blockers")
                )
                or not isinstance(record.get("metadata", {}), dict)
                or any(
                    not WORK_ID.fullmatch(blocker) or type(native_id) is not int or native_id < 1
                    for field in ("blockers", "verified_blockers")
                    for blocker, native_id in record.get(field, {}).items()
                )
                for key, record in self.managed.items()
            ):
                raise PublicationError("The publication state has invalid managed records.")
            self.milestones = data.get("milestones", {})
            if not isinstance(self.milestones, dict) or any(
                not title.strip() or type(number) is not int or number < 1
                for title, number in self.milestones.items()
            ):
                raise PublicationError("The publication state has invalid milestone records.")

    def record(self, work_id, number):
        if work_id in self.issues and self.issues[work_id] == number:
            return
        self.issues[work_id] = number
        self.save()

    def record_managed(self, work_id, **fields):
        record = self.managed.get(work_id, {})
        updated = {**record, **fields}
        if updated != record:
            self.managed[work_id] = updated
            self.save()

    def record_milestone(self, title, number):
        if self.milestones.get(title) != number:
            self.milestones[title] = number
            self.save()

    def save(self):
        payload = {
            **self.identity,
            "issues": self.issues,
            "managed": self.managed,
            "milestones": self.milestones,
        }
        with tempfile.NamedTemporaryFile(
            dir=self.path.parent,
            prefix=f"{self.path.name}.",
            mode="w",
            encoding="utf-8",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            try:
                json.dump(payload, temporary, indent=2)
                temporary.write("\n")
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary_path.replace(self.path)
            finally:
                temporary_path.unlink(missing_ok=True)


def new_report(manifest):
    report = {
        "repository": manifest.repository,
        "issues": {
            work_id: {
                "status": "pending",
                "title": manifest.drafts[work_id].title,
                "body": canonical_body(manifest.drafts[work_id].body),
                "phase_plans": list(manifest.drafts[work_id].phase_plans),
                **(
                    {"metadata": manifest.drafts[work_id].metadata}
                    if manifest.drafts[work_id].metadata
                    else {}
                ),
                **(
                    {"milestone": manifest.drafts[work_id].milestone}
                    if manifest.drafts[work_id].milestone is not UNMANAGED
                    else {}
                ),
            }
            for work_id in manifest.order
        },
        "milestones": {
            title: {"status": "pending", **manifest.milestone_specs.get(title, {})}
            for title in manifest.milestone_titles
        },
        "dependencies": [
            {"issue": work_id, "blocked_by": blocker, "status": "pending"}
            for work_id in manifest.order
            for blocker in manifest.drafts[work_id].blocked_by
        ],
        "removed_dependencies": [],
        "errors": [],
    }
    if manifest.roadmap_branch:
        report["roadmap"] = {"branch": manifest.roadmap_branch, "status": "pending"}
        for work_id, draft in manifest.drafts.items():
            report["issues"][work_id]["phase_plan_urls"] = phase_plan_urls(
                manifest, draft, manifest.roadmap_branch
            )
    return report


def record_issue(report, journal, work_id, issue, status):
    journal.record(work_id, issue["number"])
    report["issues"][work_id].update(status=status, number=issue["number"], url=issue["html_url"])


def canonical_body(body):
    return body.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def managed_block(body):
    content = canonical_body(body)
    return f"{MANAGED_BEGIN}\n{content}\n{MANAGED_END}"


def managed_parts(body, begin=MANAGED_BEGIN, end=MANAGED_END):
    lines = body.splitlines(keepends=True)
    markers = [
        (i, line.rstrip("\r\n"))
        for i, line in enumerate(lines)
        if line.rstrip("\r\n") in {begin, end}
    ]
    if not markers:
        return None
    if [marker for _, marker in markers] != [begin, end]:
        raise PublicationError(
            "The issue has incomplete, duplicated, or out-of-order managed body markers."
        )
    start, end = (i for i, _ in markers)
    return (
        "".join(lines[: start + 1]),
        "".join(lines[start + 1 : end]).rstrip("\r\n"),
        "".join(lines[end:]),
    )


def roadmap_directory(path, slug):
    plan = path.resolve().parent.parent
    for parent in plan.parents:
        if parent.name == "plans" and parent.parent.name == ".agents":
            return plan.relative_to(parent.parent.parent).as_posix()
    # Standalone drafts historically previewed links for a flat plan.
    return f".agents/plans/{slug}"


def phase_plan_urls(manifest, draft, branch):
    base = f"https://{manifest.repository}/blob/{quote(branch)}/{quote(manifest.directory)}"
    return {phase: f"{base}/{phase}" for phase in draft.phase_plans}


class RenderedLinks(HTMLParser):
    """Collect links with visible content from GitHub's rendered issue body."""

    def __init__(self):
        super().__init__()
        self.urls = set()
        self.href = None
        self.ignored = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.append(tag)
        elif (
            tag in {"pre", "script", "style", "template"}
            or "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
        ):
            if tag not in {
                "area",
                "base",
                "br",
                "col",
                "embed",
                "hr",
                "img",
                "input",
                "link",
                "meta",
                "param",
                "source",
                "track",
                "wbr",
            }:
                self.ignored.append(tag)
        elif tag == "a":
            self.href = attrs.get("href")
        elif tag == "img" and self.href and attrs.get("src"):
            self.urls.add(self.href)

    def handle_data(self, data):
        if self.href and not self.ignored and data.strip():
            self.urls.add(self.href)

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag == "a":
            self.href = None


def check_rendered_links(work_id, entry, issue):
    expected = entry.get("phase_plan_urls", {})
    if not expected:
        return []
    links = RenderedLinks()
    links.feed(issue.get("body_html") or "")
    links.close()
    return [
        f"{work_id}: GitHub's rendered body lacks a clickable link to {url}."
        for url in expected.values()
        if url not in links.urls
    ]


def phase_link_source(body):
    """Mask example text but retain offsets for edits to the original Markdown."""
    opener = re.compile(
        r"^ {0,3}(?:(?P<ticks>`{3,})(?!`)[^`\n\r]*|(?P<tildes>~{3,})[^\n\r]*)\r?$"
        r"|(?<!`)(?P<inline>`+)(?!`)[^\n\r]*?(?<!`)(?P=inline)(?!`)"
        r"|(?P<comment><!--)|<(?P<tag>pre|code|textarea|script|style|template)\b[^>]*>",
        re.MULTILINE | re.IGNORECASE,
    )
    parts = []
    pos = 0
    while match := opener.search(body, pos):
        parts.append(body[pos : match.start()])
        if match["inline"] or (
            match["comment"] and body.startswith((LINKS_BEGIN, LINKS_END), match.start())
        ):
            parts.append(match[0])
            pos = match.end()
            continue
        if fence := match["ticks"] or match["tildes"]:
            close = rf"^ {{0,3}}{fence[0]}{{{len(fence)},}}[ \t]*\r?$"
        elif match["comment"]:
            close = "-->"
        else:
            close = rf"</{match['tag']}\s*>"
        end = re.compile(close, re.MULTILINE | re.IGNORECASE).search(body, match.end())
        pos = end.end() if end else len(body)
        parts.append(re.sub(r"[^\r\n]", " ", body[match.start() : pos]))
    return "".join(parts) + body[pos:]


def phase_link_body(manifest, draft, branch):
    links = phase_plan_urls(manifest, draft, branch)
    body = draft.body.rstrip("\r\n")
    source = phase_link_source(body)
    parts = managed_parts(source, LINKS_BEGIN, LINKS_END)
    if parts:
        before, _, after = parts
        prefix = body[: before.rfind(LINKS_BEGIN)]
        suffix = body[len(body) - len(after) + len(LINKS_END) :]
        if not links:
            return (prefix.rstrip("\r\n") + suffix).strip("\r\n")
    elif not links:
        return body

    rows = "\n".join(f"- [`{phase}`]({url})" for phase, url in links.items())
    listing = f"{LINKS_BEGIN}\n{rows}\n{LINKS_END}"
    block = f"{LINKS_BEGIN}\n## Phase plans\n\n{rows}\n{LINKS_END}"
    if parts:
        return prefix + (block if parts[1].startswith("## Phase plans\n") else listing) + suffix

    origin = f"https://{manifest.repository}"
    legacy_rows = []
    for phase, url in links.items():
        local = rf"`(?:{re.escape(manifest.directory)}/)?{re.escape(phase)}`"
        direct = rf"\[[^\[\]\r\n]+\]\((?i:{re.escape(origin)}){re.escape(url[len(origin) :])}\)"
        # MaPi's unmarked lists used the relative phase path as the link label.
        previous_branch = (
            rf"\[`{re.escape(phase)}`\]\((?i:{re.escape(origin)})/blob/[^\s()]+/"
            rf"{re.escape(quote(manifest.directory))}/{re.escape(phase)}\)"
        )
        legacy_rows.append(rf"- (?:{local}|{direct}|{previous_branch})")
    match = re.search(
        r"(?m)^(?:#{2,3} (?:Plan links|Phase plans)\r?\n\r?\n)?"
        + r"\r?\n".join(legacy_rows)
        + r"(?=\r?\n\r?\n|\Z)",
        source,
    )
    if match and source[match.start() : match.end()] == body[match.start() : match.end()]:
        replacement = block if match.group().startswith("#") else listing
        return body[: match.start()] + replacement + body[match.end() :]
    # Put new links before prose, even when the body ends in an unclosed example.
    return f"{block}\n\n{body}"


def git_output(*args, cwd=None):
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", *args],
            cwd=cwd,
            capture_output=True,
            timeout=30,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise PublicationError(f"Git could not {args[0]} the roadmap. {error}") from error


def check_roadmap_branch(branch):
    try:
        git_output("check-ref-format", f"refs/heads/{branch}")
    except PublicationError as error:
        raise PublicationError(f"Invalid roadmap branch {branch!r}.") from error


def prepare_phase_links(manifest, branch):
    if not manifest.repository:
        raise PublicationError(
            "Preparing GitHub phase links requires an explicit repository in the manifest."
        )
    check_roadmap_branch(branch)
    return {
        **manifest.snapshot,
        "roadmap_branch": branch,
        "issues": [
            {**row, "body": phase_link_body(manifest, manifest.drafts[row["id"]], branch)}
            for row in manifest.snapshot["issues"]
        ],
    }


def verify_linked_manifest(manifest):
    if not manifest.roadmap_branch:
        for draft in manifest.drafts.values():
            if LINKS_BEGIN in draft.body or LINKS_END in draft.body:
                source = phase_link_source(draft.body)
                if LINKS_BEGIN in source or LINKS_END in source:
                    raise PublicationError(
                        "Generated phase links require roadmap_branch. Regenerate the manifest."
                    )
        return
    check_roadmap_branch(manifest.roadmap_branch)
    for work_id, draft in manifest.drafts.items():
        if draft.body.rstrip("\r\n") != phase_link_body(manifest, draft, manifest.roadmap_branch):
            raise PublicationError(
                f"{work_id} phase links differ from phase_plans. Regenerate and push the manifest."
            )


def verify_pushed_roadmap(github, path, commit):
    manifest = github.manifest
    branch = manifest.roadmap_branch
    root = manifest.directory
    manifest_path = f"{root}/docs/github-issues.json"
    required = {
        f"{root}/{phase}" for draft in manifest.drafts.values() for phase in draft.phase_plans
    }
    required.add(manifest_path)
    try:
        tree = git_output(
            "ls-tree", "--full-tree", "-rz", commit, "--", root, cwd=path.absolute().parent
        )
    except PublicationError as error:
        raise PublicationError(
            f"Fetch {branch!r} into the roadmap checkout to inspect pushed commit {commit}."
        ) from error
    files = set()
    for record in tree.split(b"\0"):
        if record:
            metadata, filename = record.split(b"\t", 1)
            if metadata.startswith((b"100644 blob ", b"100755 blob ")):
                files.add(os.fsdecode(filename))
    missing = required - files
    if missing:
        raise PublicationError(
            f"Pushed branch {branch!r} lacks roadmap files: {', '.join(sorted(missing))}."
        )
    raw = git_output("show", f"{commit}:{manifest_path}", cwd=path.absolute().parent)
    try:
        pushed = json.loads(raw)
    except ValueError as error:
        raise PublicationError(
            f"The issue manifest on pushed branch {branch!r} is invalid JSON."
        ) from error
    if json.dumps(pushed, sort_keys=True) != json.dumps(manifest.snapshot, sort_keys=True):
        raise PublicationError(
            f"The local issue manifest differs from pushed branch {branch!r}. Push the prepared manifest first."
        )


def body_digest(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def planned_body(remote, draft, marker, verified_digest, previous):
    desired = canonical_body(draft.body)
    parts = managed_parts(remote)
    if parts:
        before, current, after = parts
        normalized = canonical_body(current)
        if normalized == desired:
            return remote, False
        baseline = verified_digest or (
            body_digest(canonical_body(previous.body)) if previous else None
        )
        # Pre-normalization journals hashed the original line endings.
        equivalent = (
            current,
            normalized,
            normalized.replace("\n", "\r\n"),
            normalized.replace("\n", "\r"),
        )
        if not any(body_digest(text) == baseline for text in equivalent):
            raise PublicationError(
                "Managed body differs from the last verified text. Preserved the edit."
            )
        separator = "\r\n" if before.endswith("\r\n") else "\n"
        return before + desired.replace("\n", separator) + separator + after, False
    if verified_digest is not None:
        raise PublicationError("The managed body markers were removed. Preserved the edit.")
    known_legacy = {desired}
    if previous:
        known_legacy.add(canonical_body(previous.body))
    if any(canonical_body(remote) == f"{marker}\n\n{base}" for base in known_legacy):
        return f"{marker}\n\n{managed_block(desired)}", False
    return remote + "\n\n" + managed_block(desired), True


def describe_milestone(issue):
    assignment = issue.get("milestone")
    return (assignment["number"], assignment["title"]) if assignment else (None, None)


def sync_issue(github, journal, report, work_id, issue, previous, milestones):  # noqa: PLR0912, PLR0915
    draft = github.manifest.drafts[work_id]
    entry = report["issues"][work_id]
    fields = entry["fields"] = {"title": "pending", "body": "pending"}
    baseline = journal.managed.get(work_id, {})
    previous_title = previous.title if previous else UNMANAGED
    previous_milestone = milestones.get(previous.milestone) if previous else None
    legacy_milestone = (
        (previous_milestone["number"], previous_milestone["title"])
        if previous_milestone
        else UNMANAGED
    )
    desired_milestone = milestones.get(draft.milestone)
    assignment = describe_milestone(issue)
    updated = {}
    conflicts = {}
    if issue["title"] != draft.title:
        if issue["title"] == baseline.get("title", previous_title):
            updated["title"] = draft.title
        else:
            conflicts["title"] = "Observed a human-edited or unverified title. Preserved it."
    try:
        remote_body = issue.get("body") or ""
        body, preserved_legacy = planned_body(
            remote_body,
            draft,
            github.manifest.marker(work_id),
            baseline.get("body"),
            previous,
        )
        if body != remote_body:
            updated["body"] = body
        if preserved_legacy:
            entry["preserved_legacy_body"] = True
    except PublicationError as error:
        conflicts["body"] = str(error)

    expected_assignment = (None, None)
    if draft.milestone is not UNMANAGED:
        fields["milestone"] = "pending"
        if isinstance(draft.milestone, str) and not desired_milestone:
            conflicts["milestone"] = "GitHub did not resolve the requested milestone."
        else:
            if desired_milestone:
                expected_assignment = (desired_milestone["number"], desired_milestone["title"])
            if assignment != expected_assignment:
                last_assignment = legacy_milestone
                if "milestone" in baseline:
                    last_assignment = (baseline["milestone"], baseline.get("milestone_title"))
                if assignment == last_assignment or (
                    last_assignment is UNMANAGED and assignment[0] is None
                ):
                    updated["milestone"] = expected_assignment[0]
                else:
                    conflicts["milestone"] = (
                        "Observed a human-edited or unverified assignment. Preserved it."
                    )

    failure = None
    if updated:
        try:
            github.update_issue(issue["number"], updated)
        except PublicationError as error:
            failure = str(error)
        issue = github.get_issue(work_id, issue["number"])
    entry["observed_title"] = issue["title"]
    observed_assignment = describe_milestone(issue)
    entry["observed_milestone"] = observed_assignment[1]
    actual = {
        "title": issue["title"] == draft.title,
        "milestone": observed_assignment == expected_assignment,
    }
    if "body" not in conflicts:
        try:
            parts = managed_parts(issue.get("body") or "")
            actual["body"] = bool(parts and canonical_body(parts[1]) == canonical_body(draft.body))
            if "body" in updated:
                expected = managed_parts(updated["body"])
                actual["body"] = actual["body"] and (parts[0], parts[2]) == (
                    expected[0],
                    expected[2],
                )
        except PublicationError as error:
            conflicts["body"] = str(error)
    verified = {}
    for field in fields:
        if field in conflicts:
            fields[field] = "preserved"
            report["errors"].append(f"{work_id} {field}: {conflicts[field]}")
        elif actual[field]:
            fields[field] = "verified"
            verified[field] = {
                "title": draft.title,
                "body": body_digest(canonical_body(draft.body)),
                "milestone": expected_assignment[0],
            }[field]
            if field == "milestone":
                verified["milestone_title"] = expected_assignment[1]
        else:
            reason = f" {failure}" if failure else ""
            report["errors"].append(
                f"{work_id} {field}: GitHub readback differs from the plan.{reason}"
            )
    journal.record_managed(work_id, **verified)
    return issue


def resolve_metadata(github, report):
    drafts = github.manifest.drafts
    types = set()
    labels = set()
    fields = {}
    if any(draft.issue_type for draft in drafts.values()):
        rows = github.api("/issue-types", *ISSUE_API_VERSION)
        types = {item["name"] for item in rows if item["is_enabled"]}
    if any(draft.issue_fields for draft in drafts.values()):
        fields = github.repository_fields()
    if any(draft.labels for draft in drafts.values()):
        pages = github.api("/labels?per_page=100", "--paginate", "--slurp")
        labels = {item["name"] for page in pages for item in page}
    for work_id, draft in drafts.items():
        if draft.issue_type and draft.issue_type not in types:
            report["errors"].append(
                f"{work_id} issue type {draft.issue_type!r} is unavailable on GitHub."
            )
        for label in draft.labels:
            if label not in labels:
                report["errors"].append(
                    f"{work_id} label {label!r} is missing from the repository."
                )
        for name, value in draft.issue_fields.items():
            if name not in fields:
                report["errors"].append(
                    f"{work_id} native single-select field {name!r} is unavailable."
                )
            elif value not in fields[name][1]:
                report["errors"].append(
                    f"{work_id} option {value!r} is unavailable for native field {name!r}."
                )
    return fields


def sync_metadata(github, journal, report, work_id, issue, definitions):  # noqa: PLR0912, PLR0915
    draft = github.manifest.drafts[work_id]
    if not draft.metadata:
        return
    number = issue["number"]
    verified = dict(journal.managed.get(work_id, {}).get("metadata", {}))
    statuses = report["issues"][work_id]["metadata_verification"] = {}

    def record(key, desired, observed, *, conflict=False, error=None):
        if conflict:
            status = "preserved"
            report["errors"].append(
                f"{work_id} metadata {key}: expected {desired!r}, preserved human-edited or unverified value {observed!r}."
            )
        elif observed == desired and error is None:
            status = "verified"
            verified[key] = observed
        else:
            status = "unverified"
            detail = f" {error}" if error else ""
            report["errors"].append(
                f"{work_id} metadata {key}: expected {desired!r}, observed {observed!r}.{detail}"
            )
        statuses[key] = {"status": status, "desired": desired, "observed": observed}

    if draft.issue_type:
        current = (issue.get("type") or {}).get("name")
        conflict = current != draft.issue_type and current != verified.get("type")
        error = None
        if current != draft.issue_type and not conflict:
            try:
                github.update_issue(number, {"type": draft.issue_type})
            except PublicationError as failure:
                error = str(failure)
            issue = github.get_issue(work_id, number)
            current = (issue.get("type") or {}).get("name")
            if current == draft.issue_type:
                error = None
        record("type", draft.issue_type, current, conflict=conflict, error=error)

    if draft.labels:
        present = {label["name"] for label in issue.get("labels", [])}
        missing = [label for label in draft.labels if label not in present]
        removed = {label for label in missing if verified.get(f"label:{label}")}
        additions = [label for label in missing if label not in removed]
        error = None
        if additions:
            try:
                github.add_labels(number, additions)
            except PublicationError as failure:
                error = str(failure)
            issue = github.get_issue(work_id, number)
            present = {label["name"] for label in issue.get("labels", [])}
        for label in draft.labels:
            record(
                f"label:{label}",
                True,
                label in present,
                conflict=label in removed and label not in present,
                error=error if label not in present else None,
            )

    if draft.issue_fields:
        present = github.get_native_fields(number)
        changes = {}
        conflicts = set()
        for name, value in draft.issue_fields.items():
            field_id, options = definitions[name]
            observed, observed_id = present.get(field_id, (None, None))
            if observed_id == options[value]:
                continue
            if observed == verified.get(name) and (observed is not None or observed_id is None):
                changes[field_id] = value
            else:
                conflicts.add(name)
        error = None
        if changes:
            try:
                github.set_native_fields(number, changes)
            except PublicationError as failure:
                error = str(failure)
            present = github.get_native_fields(number)
        for name, value in draft.issue_fields.items():
            field_id, options = definitions[name]
            observed, observed_id = present.get(field_id, (None, None))
            matched = observed_id == options[value]
            record(
                name,
                value,
                value if matched else observed,
                conflict=name in conflicts and not matched,
                error=None
                if matched
                else error or "GitHub did not return the requested option ID.",
            )
    journal.record_managed(work_id, metadata=verified)


def sync_milestones(github, journal, report, previous):
    wanted = github.manifest.milestone_titles
    specs = github.manifest.milestone_specs
    titles = set(wanted) | (set(previous.milestone_titles) if previous else set())
    if not titles:
        return {}
    found = github.find_milestones(titles)
    missing = wanted.keys() - found.keys() - journal.milestones.keys() - specs.keys()
    if missing:
        names = ", ".join(repr(title) for title in sorted(missing))
        raise PublicationError(f"New GitHub milestones require Markdown descriptions: {names}.")
    for title in wanted:
        milestone = found.get(title)
        status = "reused"
        recorded = journal.milestones.get(title)
        if recorded is not None and (milestone is None or milestone["number"] != recorded):
            found.pop(title, None)
            try:
                original = github.get_milestone(recorded)
            except PublicationError as error:
                report["errors"].append(
                    f"Milestone {title!r} no longer matches #{recorded}: {error}"
                )
            else:
                report["milestones"][title] = {
                    "status": "preserved",
                    "number": recorded,
                    "observed_title": original["title"],
                    "url": original["html_url"],
                }
                report["errors"].append(
                    f"Milestone {title!r} no longer matches #{recorded} ({original['title']!r}). Preserved it."
                )
            continue
        if milestone is None:
            spec = specs[title]
            try:
                milestone = github.create_milestone(title, spec)
                status = "created"
            except PublicationError as error:
                try:
                    milestone = github.find_milestones({title}).get(title)
                except PublicationError as lookup_error:
                    report["errors"].append(f"Milestone {title!r}: {lookup_error}")
                if milestone is None:
                    report["errors"].append(f"Milestone {title!r}: {error}")
                    continue
            if canonical_body(milestone.get("description") or "") != canonical_body(spec["description"]):
                report["errors"].append(f"Milestone {title!r} description differs in GitHub readback.")
            if "due_on" in spec and (milestone.get("due_on") or "")[:10] != spec["due_on"]:
                report["errors"].append(f"Milestone {title!r} due date differs in GitHub readback.")
            found[title] = milestone
        report["milestones"][title] = {
            "status": status,
            "number": milestone["number"],
            "url": milestone["html_url"],
            "description": milestone.get("description"),
            "due_on": (milestone.get("due_on") or "")[:10] or None,
        }
        journal.record_milestone(title, milestone["number"])
    return found


def reconcile_dependencies(github, journal, issues, report, previous, verified_issues):  # noqa: PLR0912, PLR0915
    edges_by_issue = {}
    for edge in report["dependencies"]:
        edges_by_issue.setdefault(edge["issue"], {})[edge["blocked_by"]] = edge
    plan_issue_ids = {issue["id"]: work_id for work_id, issue in issues.items()}
    prepared = {}
    for work_id in github.manifest.order:
        if work_id not in verified_issues:
            continue
        edges = edges_by_issue.get(work_id, {})
        if edges.keys() - verified_issues:
            report["errors"].append(
                f"{work_id} cannot reconcile blockers with unverified issue markers."
            )
            continue
        issue = issues[work_id]
        record = journal.managed.get(work_id, {})
        owned = dict(record.get("blockers", {}))
        old = previous.drafts.get(work_id) if previous else None
        if old and "blockers" not in record:
            for blocker in old.blocked_by:
                if blocker in issues:
                    owned[blocker] = issues[blocker]["id"]
        # Older completed journals identified verified additions through ownership alone.
        verified = dict(record.get("verified_blockers", owned))
        try:
            present = github.get_blockers(issue)
        except PublicationError as error:
            report["errors"].append(f"{work_id} dependency verification: {error}")
            continue
        # Drop obsolete graph edges first so a changed graph can reverse an edge.
        removals = {}
        for blocker, native_id in owned.items():
            if blocker in edges:
                continue
            removal = {"issue": work_id, "blocked_by": blocker, "status": "pending"}
            removals[blocker] = removal
            report["removed_dependencies"].append(removal)
            if native_id in present:
                try:
                    github.remove_blocker(issue, native_id)
                except PublicationError as error:
                    removal["error"] = str(error)
        journal.record_managed(work_id, blockers=dict(owned), verified_blockers=dict(verified))
        prepared[work_id] = (present, owned, verified, removals)

    for work_id, (initial_blockers, owned, verified, removals) in prepared.items():
        present = initial_blockers
        edges = edges_by_issue.get(work_id, {})
        issue = issues[work_id]
        failures = {}
        attempted = any(owned[blocker] in present for blocker in removals)
        for blocker in edges:
            native_id = issues[blocker]["id"]
            if native_id in present:
                continue
            if verified.get(blocker) == native_id:
                continue
            # Record intent before writing so an interrupted add can be reconciled.
            owned[blocker] = native_id
            journal.record_managed(work_id, blockers=dict(owned))
            attempted = True
            try:
                github.add_blocker(issue, native_id)
            except PublicationError as error:
                failures[blocker] = str(error)
        if attempted:
            try:
                present = github.get_blockers(issue)
            except PublicationError as error:
                report["errors"].append(f"{work_id} dependency readback: {error}")
                continue
        desired = {issues[blocker]["id"] for blocker in edges}
        obsolete = {owned[blocker] for blocker in removals}
        for blocker, edge in edges.items():
            native_id = issues[blocker]["id"]
            if native_id in present:
                edge["status"] = "verified"
                verified[blocker] = native_id
            elif verified.get(blocker) == native_id:
                edge["status"] = "preserved"
                report["errors"].append(
                    f"{work_id} blocked by {blocker}: previously verified link was removed. Preserved the removal."
                )
            else:
                reason = failures.get(blocker, "GitHub did not return the dependency.")
                report["errors"].append(f"{work_id} blocked by {blocker}: {reason}")
        for blocker, removal in removals.items():
            if owned[blocker] in present:
                reason = removal.get("error", "GitHub still returned the blocker.")
                report["errors"].append(f"{work_id} could not remove blocker {blocker}: {reason}")
            else:
                removal["status"] = "verified"
                removal.pop("error", None)
        # External/manual blockers remain visible without changing their ownership.
        preserved = present - desired - obsolete
        if preserved:
            report["issues"][work_id]["preserved_blockers"] = sorted(preserved)
        for native_id in sorted(preserved & plan_issue_ids.keys()):
            report["errors"].append(
                f"{work_id} has an unmanaged blocker {plan_issue_ids[native_id]}. Preserved it."
            )
        journal.record_managed(
            work_id,
            blockers={
                key: value
                for key, value in owned.items()
                if value in present or (key in edges and verified.get(key) == value)
            },
            verified_blockers={key: value for key, value in verified.items() if key in edges},
        )


def sync_existing_phase_links(github, journal, report, found, previous):
    """Only patch the link list on previously published work. Observe its native graph."""
    manifest = github.manifest
    for work_id, draft in manifest.drafts.items():
        entry = report["issues"][work_id]
        entry["fields"] = {"body": "pending"}
        try:
            blockers = github.get_blockers(found[work_id])
            issue = github.get_issue(work_id, found[work_id]["number"])
            remote = issue.get("body") or ""
            parts = managed_parts(remote)
            if not parts:
                raise PublicationError("Missing managed body markers. Preserved the existing text.")
            desired = canonical_body(draft.body)
            linked = phase_link_body(
                manifest, replace(draft, body=parts[1]), manifest.roadmap_branch
            )
            if linked != desired:
                raise PublicationError("The managed text differs beyond phase links. Preserved it.")
            baseline = journal.managed.get(work_id, {}).get("body")
            old = previous.drafts.get(work_id) if previous else None
            body, _ = planned_body(remote, draft, manifest.marker(work_id), baseline, old)
            if body != remote:
                github.update_issue(issue["number"], {"body": body})
                issue = github.get_issue(work_id, issue["number"])
                if github.get_blockers(issue) != blockers:
                    raise PublicationError("Native blockers changed during the link update.")
            observed = managed_parts(issue["body"])
            if (
                not observed
                or canonical_body(observed[1]) != desired
                or (observed[0], observed[2]) != (parts[0], parts[2])
            ):
                raise PublicationError("GitHub body or surrounding human text failed readback.")
            missing_links = check_rendered_links(work_id, entry, issue)
            if missing_links:
                raise PublicationError(" ".join(missing_links))
            entry["fields"]["body"] = "verified"
            journal.record_managed(work_id, body=body_digest(desired))
            local = {found[key]["id"] for key in draft.blocked_by}
            entry["preserved_blockers"] = sorted(blockers - local)
            for edge in report["dependencies"]:
                if edge["issue"] == work_id:
                    present = found[edge["blocked_by"]]["id"] in blockers
                    edge["status"] = "verified" if present else "missing"
                    if not present:
                        report["errors"].append(
                            f"{work_id} lacks native blocker {edge['blocked_by']}."
                        )
        except PublicationError as error:
            report["errors"].append(f"{work_id} phase links: {error}")


def publish(github, journal, report, retry_missing, previous, manifest_path, links_only=False):  # noqa: PLR0912, PLR0915
    github.preflight()
    branch = github.manifest.roadmap_branch
    if branch:
        commit = github.branch_commit(branch)
        verify_pushed_roadmap(github, manifest_path, commit)
        if not github.manifest.drafts:
            report["roadmap"].update(commit=commit, status="verified")
            return
        report["roadmap"].update(commit=commit, status="pushed")
    definitions = {} if links_only else resolve_metadata(github, report)
    if report["errors"]:
        return
    work_ids = github.manifest.drafts.keys() | (previous.drafts.keys() if previous else set())
    found = github.find_issues(work_ids)
    if retry_missing and (
        retry_missing not in journal.issues or journal.issues[retry_missing] is not None
    ):
        raise PublicationError(f"{retry_missing} has no unresolved creation to retry.")

    for work_id in github.manifest.order:
        issue = found.get(work_id)
        previously_recorded = journal.issues.get(work_id)
        if previously_recorded is not None and (
            not issue or issue["number"] != previously_recorded
        ):
            report["errors"].append(
                f"{work_id} no longer matches recorded issue #{previously_recorded}."
            )
        elif issue:
            record_issue(report, journal, work_id, issue, "reused")
        elif links_only:
            report["errors"].append(f"{work_id} has no existing issue with its marker.")
        elif work_id in journal.issues and work_id != retry_missing:
            report["errors"].append(
                f"{work_id} has an unresolved previous creation. Verify it before retrying."
            )
    if report["errors"]:
        return
    for work_id in work_ids - github.manifest.drafts.keys():
        recorded = journal.issues.get(work_id)
        if recorded is not None and found.get(work_id, {}).get("number") != recorded:
            raise PublicationError(f"Previous work {work_id} no longer matches issue #{recorded}.")
    if links_only:
        sync_existing_phase_links(github, journal, report, found, previous)
    else:
        sync_manifest_issues(github, journal, report, found, previous, definitions, work_ids)
    if branch and not report["errors"]:
        head = github.branch_commit(branch)
        if head != commit:
            verify_pushed_roadmap(github, manifest_path, head)
        report["roadmap"].update(commit=head, status="verified")


def sync_manifest_issues(github, journal, report, found, previous, definitions, work_ids):
    milestones = sync_milestones(github, journal, report, previous)
    for work_id in github.manifest.order:
        if work_id in found:
            continue
        journal.record(work_id, None)
        try:
            issue = github.create_issue(work_id)
        except PublicationError as create_error:
            try:
                issue = github.find_issues(work_ids).get(work_id)
            except PublicationError as reconcile_error:
                raise PublicationError(
                    f"{work_id} creation is unresolved. {create_error} Reconciliation failed. {reconcile_error}"
                ) from reconcile_error
            if issue is None:
                raise PublicationError(
                    f"{work_id} creation is unresolved. {create_error} Check GitHub before retrying."
                ) from create_error
        record_issue(report, journal, work_id, issue, "published")
        found[work_id] = issue
    verified_issues = set()
    for work_id in github.manifest.order:
        try:
            issue = github.get_issue(work_id, found[work_id]["number"])
            old = previous.drafts.get(work_id) if previous else None
            issue = sync_issue(github, journal, report, work_id, issue, old, milestones)
            report["errors"].extend(check_rendered_links(work_id, report["issues"][work_id], issue))
            verified_issues.add(work_id)
            sync_metadata(github, journal, report, work_id, issue, definitions)
        except PublicationError as error:
            report["errors"].append(f"{work_id} field verification: {error}")
    reconcile_dependencies(github, journal, found, report, previous, verified_issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Path to the plan's docs/github-issues.json.")
    parser.add_argument(
        "--repo", help="Explicit GitHub issue destination, using [HOST/]OWNER/REPO."
    )
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument(
        "--apply", action="store_true", help="Publish to the matching explicit destination."
    )
    operation.add_argument(
        "--prepare-phase-links",
        metavar="BRANCH",
        help="Print a manifest with direct links for the branch to push.",
    )
    parser.add_argument(
        "--links-only",
        action="store_true",
        help="Sync only published phase links on existing issues and read back their blockers.",
    )
    parser.add_argument(
        "--retry-missing",
        metavar="WORK_ID",
        help="Retry an unresolved create after checking GitHub.",
    )
    parser.add_argument(
        "--previous-manifest",
        type=Path,
        help="Last verified manifest to adopt earlier plan ownership.",
    )
    args = parser.parse_args()
    try:
        manifest = read_manifest(args.manifest)
        if args.repo and canonical_repository(args.repo) != manifest.repository:
            raise PublicationError("--repo must match the manifest's explicit repository.")
        if args.apply and not args.repo:
            raise PublicationError("--apply requires --repo.")
        if args.links_only and (
            not manifest.roadmap_branch
            or args.prepare_phase_links is not None
            or args.retry_missing
        ):
            raise PublicationError(
                "--links-only requires a prepared roadmap_branch and existing issues."
            )
        if args.retry_missing and (not args.apply or args.retry_missing not in manifest.drafts):
            raise PublicationError(
                "--retry-missing requires --apply and an existing manifest work ID."
            )
        if args.apply and (
            args.manifest.name != "github-issues.json" or args.manifest.parent.name != "docs"
        ):
            raise PublicationError("--apply requires the plan's docs/github-issues.json.")
        if args.prepare_phase_links is not None:
            data = prepare_phase_links(manifest, args.prepare_phase_links)
            print(json.dumps(data, indent=2, ensure_ascii=False))
            return 0
        verify_linked_manifest(manifest)
        previous = (
            read_manifest(args.previous_manifest, check_paths=False)
            if args.previous_manifest
            else None
        )
        if previous and (previous.slug, previous.repository) != (
            manifest.slug,
            manifest.repository,
        ):
            raise PublicationError("The previous manifest must match the plan slug and repository.")
    except PublicationError as error:
        parser.error(str(error))

    report = new_report(manifest)
    if args.links_only:
        report["mode"] = "links-only"
    if args.apply and (manifest.drafts or manifest.roadmap_branch):
        directory = args.manifest.absolute().parent.parent
        try:
            with (directory / ".github-issue-publish.lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as error:
                    raise PublicationError(
                        "Another publisher is already running for this plan."
                    ) from error
                journal = Journal(directory / ".github-issue-publication.json", manifest)
                publish(
                    GitHub(manifest),
                    journal,
                    report,
                    args.retry_missing,
                    previous,
                    args.manifest,
                    links_only=args.links_only,
                )
        except (OSError, PublicationError) as error:
            report["errors"].append(str(error))
    print(json.dumps(report, indent=2))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    sys.exit(main())
