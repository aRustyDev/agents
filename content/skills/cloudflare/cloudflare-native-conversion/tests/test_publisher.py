"""Exercise publication through the CLI with a local fake GitHub CLI."""

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PUBLISHER = Path(__file__).resolve().parents[1] / "scripts" / "publish_issues.py"
FAKE_GH = r"""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

state_path = Path(os.environ["CF_NATIVE_FAKE_GH_STATE"])
state = json.loads(state_path.read_text())
args = sys.argv[1:]


FIELD_IDS = {"Priority": 30, "Uncertainty": 31, "Complexity": 32}
FIELD_OPTIONS = {
    name: {"Low": field_id * 10 + 1, "Medium": field_id * 10 + 2, "High": field_id * 10 + 3}
    for name, field_id in FIELD_IDS.items()
}


def save():
    state_path.write_text(json.dumps(state))


def reply(value):
    print(json.dumps(value))


if args[:2] == ["issue", "create"]:
    assert args[2:4] == ["--repo", "example/receipt-runner"]
    body = Path(args[5].split("=", 1)[1]).read_text()
    work_id = re.search(r"cloudflare-native:receipt-runner:(W-\d+)", body)[1]
    state["create_requests"].append(work_id)
    save()
    if state["failure"] == "reject_create":
        sys.exit("The fake create did not reach GitHub.")
    number = max([issue["number"] for issue in state["issues"]], default=0) + 1
    url = f"https://github.com/example/receipt-runner/issues/{number}"
    state["issues"].append({
        "number": number, "id": 100 + number, "html_url": url,
        "body": body, "title": args[4].split("=", 1)[1], "state": "open",
    })
    save()
    if state["failure"] == "lose_response":
        sys.exit("The fake create committed but its response was lost.")
    print(url)
    sys.exit(0)

assert args[0] == "api" and "--hostname" not in args, args
endpoint = args[1]
if endpoint == "repos/example/receipt-runner/issue-types":
    assert args[2:] == ["--header", "X-GitHub-Api-Version: 2026-03-10"]
    reply([
        {"name": "Feature", "is_enabled": True}, {"name": "Task", "is_enabled": True},
        {"name": "Bug", "is_enabled": False},
    ])
    sys.exit(0)
if endpoint == "graphql":
    assert args[2:6] == ["--method", "POST", "--paginate", "--slurp"]
    assert args[-4:] == ["-f", "owner=example", "-f", "repo=receipt-runner"]
    query = args[7]
    assert "repository(owner: $owner, name: $repo)" in query
    assert "after: $endCursor" in query and "fullDatabaseId" in query
    if state["failure"] == "deny_field_discovery":
        sys.exit("Resource not accessible to this collaborator")
    rows = [
        {"name": name, "fullDatabaseId": str(field_id),
         "options": [{"fullDatabaseId": str(option_id), "name": option} for option, option_id in FIELD_OPTIONS[name].items()]}
        for name, field_id in FIELD_IDS.items() if name != state["failure"]
    ]
    reply([{"data": {"repository": {"issueFields": {"nodes": page}}}} for page in ([{}, rows[0]], rows[1:])])
    sys.exit(0)
assert endpoint.startswith("repos/example/receipt-runner"), endpoint
path = endpoint.removeprefix("repos/example/receipt-runner")
if not path:
    if "TEST_CHECKOUT_MANIFEST" in os.environ:
        Path(os.environ["TEST_CHECKOUT_MANIFEST"]).write_bytes(Path(os.environ["TEST_PUSHED_MANIFEST"]).read_bytes())
    reply({
        "full_name": "Example/Receipt-Runner", "archived": False, "has_issues": True,
        "html_url": "https://github.com/Example/Receipt-Runner",
        "owner": {"type": state["owner_kind"]},
    })
elif path == "/labels?per_page=100":
    assert args[2:] == ["--paginate", "--slurp"]
    reply([[{"name": label} for label in ("enhancement", "documentation", "question")]])
elif path.startswith("/git/ref/heads/"):
    assert args[2:] == []
    ref = unquote(path.removeprefix("/git/ref/"))
    commit = state.get("refs", {}).get(ref)
    if not commit:
        sys.exit("gh: Git reference not found (HTTP 404)")
    reply({"ref": f"refs/{ref}", "object": {"type": "commit", "sha": commit}})
elif path == "/issues?state=all&per_page=100":
    assert args[2:] == ["--paginate", "--slurp"]
    reply([[issue] for issue in state["issues"]])
elif path == "/milestones?state=all&per_page=100":
    assert args[2:] == ["--paginate", "--slurp"]
    reply([[milestone] for milestone in state["milestones"]])
elif path == "/milestones":
    assert args[2:] == ["--method", "POST", "--input", "-"]
    payload = json.load(sys.stdin)
    assert payload["description"].strip()
    number = max([item["number"] for item in state["milestones"]], default=0) + 1
    item = {
        "number": number, "due_on": None, **payload, "state": "open",
        "html_url": f"https://github.com/example/receipt-runner/milestone/{number}",
    }
    if state["failure"] == "ignore_milestone_metadata":
        item.update(description=None, due_on=None)
    state["milestones"].append(item)
    state["milestone_requests"].append(payload)
    save()
    reply(item)
elif re.fullmatch(r"/milestones/\d+", path):
    number = int(path.rsplit("/", 1)[1])
    reply(next(milestone for milestone in state["milestones"] if milestone["number"] == number))
elif re.fullmatch(r"/issues/\d+", path):
    number = int(path.split("/")[2])
    issue = next(issue for issue in state["issues"] if issue["number"] == number)
    if "--method" in args:
        assert args[2:] == ["--method", "PATCH", "--input", "-"]
        changed = json.load(sys.stdin)
        state["edit_requests"].append([number, changed])
        for field in ("title", "body"):
            if field in changed and not (field == "body" and state["failure"] == "ignore_body"):
                issue[field] = changed[field]
        if "type" in changed:
            issue["type"] = {"name": changed["type"]}
        if "milestone" in changed and state["failure"] != "ignore_assignment":
            issue["milestone"] = next(
                (item for item in state["milestones"] if item["number"] == changed["milestone"]), None,
            )
        save()
    if args[2:] == ["--header", "Accept: application/vnd.github.full+json"]:
        urls = re.findall(r"^- \[`[^`]+`\]\((https://[^)]+)\)$", issue["body"], re.M)
        if state["failure"] == "omit_rendered_link":
            urls = []
        html = state.get("rendered_body", "".join(f'<a href="{url}"><code>phase</code></a>' for url in urls))
        issue = {**issue, "body_html": html}
    reply(issue)
elif re.fullmatch(r"/issues/\d+/labels", path):
    number = int(path.split("/")[2])
    issue = next(issue for issue in state["issues"] if issue["number"] == number)
    assert args[2:] == ["--method", "POST", "--input", "-"]
    names = json.load(sys.stdin)["labels"]
    state["label_requests"].append([number, names])
    issue.setdefault("labels", []).extend({"name": name} for name in names)
    save()
    reply(issue["labels"])
elif re.fullmatch(r"/issues/\d+/issue-field-values", path):
    number = path.split("/")[2]
    values = state["native_fields"].setdefault(number, {})
    if "--method" in args:
        assert args[2:] == ["--method", "POST", "--header", "X-GitHub-Api-Version: 2026-03-10", "--input", "-"]
        requested = json.load(sys.stdin)["issue_field_values"]
        state["field_requests"].append([int(number), requested])
        for item in requested:
            field_id, value = item["field_id"], item["value"]
            name = next(name for name, known_id in FIELD_IDS.items() if known_id == field_id)
            if state["failure"] != "ignore_field":
                values[str(field_id)] = {
                    "issue_field_id": field_id, "issue_field_name": name, "data_type": "single_select",
                    "value": FIELD_OPTIONS[name][value], "single_select_option": {"name": value},
                }
        save()
    else:
        assert args[2:] == ["--header", "X-GitHub-Api-Version: 2026-03-10"]
    reply(list(values.values()))
else:
    match = re.fullmatch(r"/issues/(\d+)/dependencies/blocked_by(?:\?per_page=100|/(\d+))?", path)
    assert match, args
    number = match[1]
    blockers = state["blockers"].setdefault(number, [])
    if "--paginate" in args:
        reply([[{"id": blocker} for blocker in blockers]])
    elif match[2]:
        assert args[2:] == ["--method", "DELETE"]
        blocker = int(match[2])
        state["dependency_removals"].append([int(number), blocker])
        save()
        if state["failure"] == "reject_removal":
            sys.exit("The fake repository denied native dependency removal.")
        blockers.remove(blocker)
        save()
    else:
        assert args[2:5] == ["--method", "POST", "--field"]
        blocker = int(args[5].split("=", 1)[1])
        state["dependency_requests"].append([int(number), blocker])
        save()
        if state["failure"] == "reject_dependency":
            sys.exit("The fake repository denied native dependency writes.")
        blockers.append(blocker)
        save()
        reply({"id": blocker})
"""


def draft(work_id, blockers=(), **fields):
    return {
        "id": work_id,
        "title": f"Verify {work_id}",
        "body": "Scope\n\nPreserve `POST /jobs` and literal $fixture text.\n",
        "blocked_by": list(blockers),
        **fields,
    }


def remote_issue(number, work_id, state="open"):
    return {
        "number": number,
        "id": 100 + number,
        "html_url": f"https://github.com/example/receipt-runner/issues/{number}",
        "body": f"<!-- cloudflare-native:receipt-runner:{work_id} -->\n\nExisting body",
        "title": "Existing title",
        "state": state,
    }


def issue_body(work_id, body):
    return (
        f"<!-- cloudflare-native:receipt-runner:{work_id} -->\n\n"
        "<!-- cloudflare-native-managed:begin -->\n"
        + body.rstrip("\n")
        + "\n<!-- cloudflare-native-managed:end -->"
    )


def remote_milestone(title, number=1):
    return {
        "title": title,
        "number": number,
        "state": "closed",
        "html_url": f"https://github.com/example/receipt-runner/milestone/{number}",
    }


def milestone_specs(*titles):
    return {
        title: {"description": f"## Objective\n\nDeliver {title}.\n\n- **Exit gate** Pass smoke tests."}
        for title in titles
    }


class PublisherTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="conversion publisher ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest_path = self.root / "docs" / "github-issues.json"
        self.manifest_path.parent.mkdir()
        self.journal_path = self.root / ".github-issue-publication.json"
        self.state_path = self.root / "fake-gh.json"
        self.state = {
            "issues": [],
            "blockers": {},
            "create_requests": [],
            "dependency_requests": [],
            "failure": None,
            "milestones": [],
            "milestone_requests": [],
            "edit_requests": [],
            "dependency_removals": [],
            "owner_kind": "User",
            "field_requests": [],
            "label_requests": [],
            "native_fields": {},
        }
        self.save_remote()
        fake_gh = self.root / "gh"
        fake_gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        fake_gh.chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "CF_NATIVE_FAKE_GH_STATE": str(self.state_path),
            "GH_HOST": "github.com",
        }

    def save_remote(self):
        self.state_path.write_text(json.dumps(self.state), encoding="utf-8")

    def remote(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def manifest(self, *issues, repository="Example/Receipt-Runner", **header):
        self.manifest_path.write_text(
            json.dumps(
                {"slug": "receipt-runner", "repository": repository, "issues": issues, **header}
            ),
            encoding="utf-8",
        )

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(PUBLISHER), str(self.manifest_path), *args],
            env=self.env,
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )

    def apply(self, *args, status=0):
        result = self.cli("--apply", "--repo", "github.com/Example/Receipt-Runner", *args)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_local_dry_run_has_no_state_or_remote_writes(self):
        self.manifest(draft("W-002", ["W-001"]), draft("W-001"), repository=None)
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(list(report["issues"]), ["W-001", "W-002"])
        self.assertEqual(
            report["dependencies"], [{"issue": "W-002", "blocked_by": "W-001", "status": "pending"}]
        )
        self.assertEqual(self.remote(), self.state)
        self.assertFalse(self.journal_path.exists())

    def test_current_schema_requires_complete_metadata_before_any_write(self):
        metadata = {
            "type": "Task",
            "labels": ["enhancement"],
            "fields": {"Priority": "High", "Uncertainty": "Medium", "Complexity": "High"},
        }
        for key in ("type", "labels", *metadata["fields"]):
            with self.subTest(key=key):
                row = draft("W-001", **metadata)
                row["fields"] = dict(metadata["fields"])
                if key == "labels":
                    row[key] = []
                elif key == "type":
                    del row[key]
                else:
                    del row["fields"][key]
                self.manifest(row, schema_version=2)
                for args in ((), ("--apply", "--repo", "Example/Receipt-Runner")):
                    result = self.cli(*args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(key, result.stderr)
        self.assertEqual(self.remote(), self.state)
        self.assertFalse(self.journal_path.exists())
        self.manifest(draft("W-001", **metadata), schema_version=2)
        self.assertEqual(self.apply()["issues"]["W-001"]["status"], "published")

    def test_personal_repository_collaborator_can_sync_v2_fields_without_owner_login(self):
        self.manifest(
            draft(
                "W-001",
                type="Task",
                labels=["enhancement"],
                fields={
                    "Priority": "High",
                    "Complexity": "Medium",
                    "Uncertainty": "Low",
                },
            ),
            schema_version=2,
        )
        verified = self.apply()["issues"]["W-001"]["metadata_verification"]
        self.assertTrue(all(item["status"] == "verified" for item in verified.values()))
        remote = self.remote()
        self.apply()
        self.assertEqual(self.remote(), remote)

    def test_field_discovery_reports_inaccessible_or_hidden_fields_before_publishing(self):
        self.manifest(draft("W-001", fields={"Priority": "High"}))
        for failure, expected in (
            ("deny_field_discovery", "Resource not accessible"),
            ("Priority", "'Priority' is unavailable"),
        ):
            self.state["failure"] = failure
            self.save_remote()
            self.assertIn(expected, self.apply(status=1)["errors"][0])
            self.assertEqual(self.remote()["create_requests"], [])
        self.state["failure"] = "deny_field_discovery"
        self.save_remote()
        self.manifest(draft("W-001", type="Task"))
        self.assertEqual(
            self.apply()["issues"]["W-001"]["metadata_verification"]["type"]["status"], "verified"
        )

    def test_preview_shows_a_body_only_revision_without_touching_remote_or_journal(self):
        reports = []
        for body in ("Original acceptance", "Revised acceptance\n\n- Assert `GET /events/`."):
            self.manifest(draft("W-001", body=body))
            result = self.cli()
            self.assertEqual(result.returncode, 0)
            reports.append(json.loads(result.stdout)["issues"]["W-001"])
            self.assertEqual(reports[-1]["body"], body)
        self.assertEqual(reports[0]["title"], reports[1]["title"])
        self.assertEqual(self.remote(), self.state)
        self.assertFalse(self.journal_path.exists())

    def test_restoring_a_removed_managed_blocker_preserves_plan_ownership(self):
        self.manifest(draft("W-001"), draft("W-002", ["W-001"]))
        self.apply()
        self.state = self.remote()
        self.state["blockers"]["2"] = [999]
        self.save_remote()
        self.assertEqual(self.apply(status=1)["dependencies"][0]["status"], "preserved")
        self.state = self.remote()
        self.state["blockers"]["2"].append(101)
        self.save_remote()
        self.assertEqual(self.apply()["dependencies"][0]["status"], "verified")
        self.manifest(draft("W-001"), draft("W-002"))
        self.assertEqual(self.apply()["removed_dependencies"][0]["status"], "verified")
        remote = self.remote()
        self.assertEqual(remote["blockers"]["2"], [999])
        self.apply()
        self.assertEqual(self.remote(), remote)

    def test_crlf_notes_are_preserved_and_old_body_hashes_can_be_upgraded(self):
        original = "First line\nSecond line"
        self.manifest(draft("W-001", body=original))
        self.apply()
        self.state = self.remote()
        issue = self.state["issues"][0]
        prefix = "Human introduction.\r\n"
        suffix = "\r\n\r\nHuman note.\r\n"
        issue["body"] = prefix + issue["body"].replace("\n", "\r\n") + suffix
        self.save_remote()
        self.apply()
        self.assertEqual(self.remote(), self.state)
        # A prior publisher stored the digest before normalizing line endings.
        journal = json.loads(self.journal_path.read_text())
        journal["managed"]["W-001"]["body"] = hashlib.sha256(
            original.replace("\n", "\r\n").encode()
        ).hexdigest()
        self.journal_path.write_text(json.dumps(journal))
        revised = "New first line\nSecond line"
        self.manifest(draft("W-001", body=revised))
        self.assertEqual(self.apply()["issues"]["W-001"]["fields"]["body"], "verified")
        remote = self.remote()
        self.assertEqual(
            remote["issues"][0]["body"],
            prefix + issue_body("W-001", revised).replace("\n", "\r\n") + suffix,
        )
        self.apply()
        self.assertEqual(self.remote(), remote)

    def test_removed_verified_blocker_is_preserved_across_retries(self):
        self.manifest(draft("W-001"), draft("W-002", ["W-001"]))
        self.apply()
        self.state = self.remote()
        self.state["blockers"]["2"] = []
        self.save_remote()
        # A journal written before verified_blockers existed must also protect the removal.
        journal = json.loads(self.journal_path.read_text())
        del journal["managed"]["W-002"]["verified_blockers"]
        self.journal_path.write_text(json.dumps(journal))
        for _ in range(2):
            report = self.apply(status=1)
            self.assertEqual(report["dependencies"][0]["status"], "preserved")
            self.assertIn("W-002 blocked by W-001", report["errors"][0])
            self.assertEqual(self.remote(), self.state)
        self.manifest(draft("W-001"), draft("W-002"))
        self.apply()
        self.manifest(draft("W-001"), draft("W-002", ["W-001"]))
        self.assertEqual(self.apply()["dependencies"][0]["status"], "verified")

    def test_interrupted_blocker_intent_can_be_retried(self):
        self.manifest(draft("W-001"), draft("W-002"))
        self.apply()
        journal = json.loads(self.journal_path.read_text())
        journal["managed"]["W-002"].update(blockers={"W-001": 101}, verified_blockers={})
        self.journal_path.write_text(json.dumps(journal))
        self.manifest(draft("W-001"), draft("W-002", ["W-001"]))
        self.assertEqual(self.apply()["dependencies"][0]["status"], "verified")

    def test_issue_metadata_preview_publish_and_repeat(self):
        metadata = {
            "type": "Feature",
            "labels": ["enhancement", "documentation"],
            "fields": {"Priority": "High", "Uncertainty": "Medium", "Complexity": "Low"},
        }
        self.manifest(draft("W-001", **metadata))
        preview = self.cli()
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["issues"]["W-001"]["metadata"], metadata)
        self.assertEqual(self.remote(), self.state)
        self.assertFalse(self.journal_path.exists())

        result = self.apply()["issues"]["W-001"]
        self.assertEqual(result["number"], 1)
        self.assertEqual(
            set(result["metadata_verification"]),
            {
                "type",
                "label:enhancement",
                "label:documentation",
                "Priority",
                "Uncertainty",
                "Complexity",
            },
        )
        self.assertTrue(
            all(item["status"] == "verified" for item in result["metadata_verification"].values())
        )
        remote = self.remote()
        self.assertEqual(remote["label_requests"], [[1, ["enhancement", "documentation"]]])
        self.assertEqual(len(remote["field_requests"]), 1)
        self.assertEqual(self.apply()["issues"]["W-001"]["status"], "reused")
        self.assertEqual(self.remote(), remote)

    def test_issue_metadata_sync_preserves_human_changes(self):
        self.state["owner_kind"] = "Organization"
        self.save_remote()
        self.manifest(
            draft(
                "W-001",
                type="Feature",
                labels=["enhancement"],
                fields={"Priority": "Low", "Uncertainty": "Medium", "Complexity": "Medium"},
            )
        )
        self.apply()

        self.state = self.remote()
        issue = self.state["issues"][0]
        issue["type"] = {"name": "Bug"}
        issue["labels"] = [{"name": "question"}]
        fields = self.state["native_fields"]["1"]
        fields["31"].update(value=313, single_select_option={"name": "High"})
        del fields["32"]
        fields["91"] = {"issue_field_id": 91, "value": 8}
        self.save_remote()

        self.manifest(
            draft(
                "W-001",
                type="Task",
                labels=["enhancement", "documentation"],
                fields={"Priority": "High", "Uncertainty": "Low", "Complexity": "High"},
            )
        )
        result = self.apply(status=1)["issues"]["W-001"]
        statuses = {key: item["status"] for key, item in result["metadata_verification"].items()}
        self.assertEqual(
            statuses,
            {
                "type": "preserved",
                "label:enhancement": "preserved",
                "label:documentation": "verified",
                "Priority": "verified",
                "Uncertainty": "preserved",
                "Complexity": "preserved",
            },
        )
        remote = self.remote()
        self.assertEqual(remote["issues"][0]["type"], {"name": "Bug"})
        self.assertEqual(
            remote["issues"][0]["labels"], [{"name": "question"}, {"name": "documentation"}]
        )
        self.assertEqual(remote["field_requests"][-1], [1, [{"field_id": 30, "value": "High"}]])
        self.assertEqual(remote["native_fields"]["1"]["91"]["value"], 8)
        self.assertEqual(remote["native_fields"]["1"]["31"]["value"], 313)
        self.assertNotIn("32", remote["native_fields"]["1"])
        self.apply(status=1)
        self.assertEqual(self.remote(), remote)

    def test_issue_metadata_invalid_definitions_fail_before_creating(self):
        self.manifest(draft("W-001", type="Bug", labels=["missing"], fields={"Priority": "Urgent"}))
        errors = self.apply(status=1)["errors"]
        self.assertTrue(any("type 'Bug' is unavailable" in error for error in errors))
        self.assertTrue(any("label 'missing' is missing" in error for error in errors))
        self.assertTrue(any("option 'Urgent' is unavailable" in error for error in errors))
        self.assertEqual(self.remote(), self.state)
        self.assertFalse(self.journal_path.exists())

    def test_issue_metadata_readback_detects_failed_writes(self):
        self.state["failure"] = "ignore_field"
        self.save_remote()
        self.manifest(draft("W-001", fields={"Priority": "High"}))
        report = self.apply(status=1)
        self.assertIn("expected 'High', observed None", report["errors"][0])
        self.assertEqual(
            report["issues"]["W-001"]["metadata_verification"]["Priority"]["status"], "unverified"
        )

    def test_issue_metadata_manifest_validation(self):
        for invalid, message in (
            ({"type": None}, "issue type"),
            ({"labels": ["question", "Question"]}, "repeats an issue label"),
            ({"fields": {"Priority": ""}}, "exact option names"),
            ({"fields": {"Effort": "Low"}}, "exact option names"),
        ):
            with self.subTest(invalid=invalid):
                self.manifest(draft("W-001", **invalid))
                self.assertIn(message, self.cli().stderr)
        self.assertEqual(self.remote(), self.state)

    def test_wrong_repository_and_invalid_graph_fail_before_writing(self):
        self.manifest(draft("W-001"))
        self.assertIn("must match", self.cli("--apply", "--repo", "other/repo").stderr)
        self.manifest(draft("W-001", ["W-002"]), draft("W-002", ["W-001"]))
        self.assertIn("cycle", self.cli().stderr)
        self.manifest(draft("W-001", ["W-002"]))
        self.assertIn("unknown blockers", self.cli().stderr)
        self.assertEqual(self.remote(), self.state)

    def test_publish_in_dependency_order_and_verify_without_duplication(self):
        self.manifest(draft("W-002", ["W-001"]), draft("W-001"))
        report = self.apply()
        self.assertEqual(report["issues"]["W-001"]["status"], "published")
        self.assertEqual(report["dependencies"][0]["status"], "verified")
        remote = self.remote()
        self.assertEqual(remote["create_requests"], ["W-001", "W-002"])
        self.assertEqual(remote["dependency_requests"], [[2, 101]])
        self.assertEqual(
            remote["issues"][0]["body"],
            issue_body("W-001", draft("W-001")["body"]),
        )
        self.assertEqual(self.apply()["issues"]["W-001"]["status"], "reused")
        self.assertEqual(self.remote(), remote)

    def test_reuse_closed_issue_from_paginated_inventory(self):
        closed = remote_issue(2, "W-001", "closed")
        wanted = draft("W-001")
        closed.update(title=wanted["title"], body=issue_body("W-001", wanted["body"]))
        self.state["issues"] = [remote_issue(1, "W-009"), closed]
        self.save_remote()
        self.manifest(draft("W-001"))
        report = self.apply()
        self.assertEqual(report["issues"]["W-001"]["number"], 2)
        self.assertEqual(report["issues"]["W-001"]["status"], "reused")
        self.assertEqual(self.remote(), self.state)

    def history_phase(self):
        path = "phase/01-prototype/f-005-event-and-attempt-history.md"
        plan = self.manifest_path.parent.parent / path
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# F-005 · Event history\n", encoding="utf-8")
        return path

    def init_roadmap_checkout(self):
        self.manifest_path = self.root / ".agents/plans/receipt-runner/docs/github-issues.json"
        self.manifest_path.parent.mkdir(parents=True)
        self.journal_path = self.manifest_path.parent.parent / ".github-issue-publication.json"
        phase = self.history_phase()
        body = f"Acceptance for event history.\n\n## Plan links\n\n- `.agents/plans/receipt-runner/{phase}`\n\n## Notes\n\nKeep this."
        self.manifest(
            draft("W-010", body=body, phase_plans=[phase], milestone="Prototype"),
            milestones=milestone_specs("Prototype"),
        )
        self.git("init", "--quiet", "--initial-branch=main")
        return phase

    def git(self, *args):
        result = subprocess.run(
            [
                "git",
                "-c",
                "user.name=Roadmap Test",
                "-c",
                "user.email=roadmap@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=/dev/null",
                *args,
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def record_pushed_commit(self, branch="main"):
        self.git("commit", "--quiet", "-m", "Record roadmap fixture")
        commit = self.git("rev-parse", "HEAD")
        self.state = self.remote()
        self.state["refs"] = {f"heads/{branch}": commit}
        self.save_remote()
        return commit

    def prepare_phase_links(self, branch="main"):
        result = self.cli("--prepare-phase-links", branch)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.manifest_path.write_text(result.stdout, encoding="utf-8")
        return json.loads(result.stdout)

    def test_pushed_phase_links_update_existing_work_and_verify_readback(self):
        phase = self.init_roadmap_checkout()
        first = self.apply()
        self.state = self.remote()
        human_note = "\n\nMaintainer notes stay in the issue."
        self.state["issues"][0]["body"] += human_note
        self.save_remote()
        branch = "roadmaps/prototype"
        expected = f"https://github.com/example/receipt-runner/blob/{branch}/.agents/plans/receipt-runner/{phase}"
        prepared = self.prepare_phase_links(branch)
        body = prepared["issues"][0]["body"]
        self.assertEqual(prepared, self.prepare_phase_links(branch))
        self.assertEqual(prepared["roadmap_branch"], branch)
        self.assertIn(f"[`{phase}`]({expected})", body)
        self.assertNotIn(f"- `.agents/plans/receipt-runner/{phase}`", body)
        self.assertIn("## Notes\n\nKeep this.", body)
        self.git("add", ".agents")
        commit = self.record_pushed_commit(branch)
        before = self.remote()
        self.assertEqual(json.loads(self.cli().stdout)["roadmap"]["status"], "pending")
        self.assertEqual(self.remote(), before)
        report = self.apply()
        self.assertEqual(
            report["roadmap"], {"branch": branch, "commit": commit, "status": "verified"}
        )
        entry = report["issues"]["W-010"]
        self.assertEqual(entry["number"], first["issues"]["W-010"]["number"])
        self.assertEqual(entry["phase_plan_urls"], {phase: expected})
        self.assertEqual(entry["fields"]["body"], "verified")
        after = self.remote()
        self.assertEqual(after["issues"][0]["body"], issue_body("W-010", body) + human_note)
        self.assertEqual(after["create_requests"], before["create_requests"])
        self.assertEqual(
            after["edit_requests"][len(before["edit_requests"]) :],
            [[entry["number"], {"body": issue_body("W-010", body) + human_note}]],
        )
        self.assertEqual(self.apply()["roadmap"]["status"], "verified")
        self.assertEqual(self.remote(), after)

    def test_prepared_manifest_requires_the_pushed_manifest_and_files_before_writes(self):
        phase = self.init_roadmap_checkout()
        self.git("add", self.manifest_path.relative_to(self.root).as_posix())
        self.record_pushed_commit()
        self.prepare_phase_links()
        before = self.remote()
        report = self.apply(status=1)
        self.assertIn(f".agents/plans/receipt-runner/{phase}", report["errors"][0])
        self.assertEqual(self.remote(), before)
        self.assertFalse(self.journal_path.exists())

        phase_path = (self.manifest_path.parent.parent / phase).relative_to(self.root)
        self.git("add", phase_path.as_posix())
        self.record_pushed_commit()
        before = self.remote()
        report = self.apply(status=1)
        self.assertIn("Push the prepared manifest first", report["errors"][0])
        self.assertEqual(self.remote(), before)
        self.assertFalse(self.journal_path.exists())

    def test_unpushed_roadmap_branch_cannot_publish_issues(self):
        self.init_roadmap_checkout()
        self.prepare_phase_links("not-yet-pushed")
        before = self.remote()
        report = self.apply(status=1)
        self.assertIn(
            "Cannot verify the pushed roadmap branch 'not-yet-pushed'", report["errors"][0]
        )
        self.assertEqual(self.remote(), before)
        self.assertFalse(self.journal_path.exists())

    def test_preparation_adopts_an_existing_direct_link_without_repeating_it(self):
        phase = self.init_roadmap_checkout()
        url = f"https://github.com/Example/Receipt-Runner/blob/main/.agents/plans/receipt-runner/{phase}"
        self.manifest(
            draft("W-010", phase_plans=[phase], body=f"## Plan links\n\n- [Event history]({url})")
        )
        prepared = self.prepare_phase_links()
        body = prepared["issues"][0]["body"]
        self.assertEqual(body.lower().count(url.lower()), 1)
        self.assertEqual(body.count("## Phase plans"), 1)

    def test_concurrent_checkout_cannot_publish_a_different_manifest_snapshot(self):
        self.init_roadmap_checkout()
        pushed = self.prepare_phase_links()
        self.git("add", ".agents")
        self.record_pushed_commit()
        saved = self.root / "pushed.json"
        saved.write_bytes(self.manifest_path.read_bytes())
        pushed["issues"][0]["title"] = "Only in the earlier local checkout"
        self.manifest_path.write_text(json.dumps(pushed))
        self.env.update(
            TEST_CHECKOUT_MANIFEST=str(self.manifest_path), TEST_PUSHED_MANIFEST=str(saved)
        )
        before = self.remote()
        report = self.apply(status=1)
        self.assertIn("Push the prepared manifest first", report["errors"][0])
        self.assertEqual(self.remote(), before)
        self.assertFalse(self.journal_path.exists())

    def test_preparation_keeps_other_links_and_text_on_a_legacy_phase_bullet(self):
        phase = self.init_roadmap_checkout()
        url = f"https://github.com/example/receipt-runner/blob/main/.agents/plans/receipt-runner/{phase}"
        bullet = f"- [Design rationale](https://example.org/design) and [phase plan]({url})"
        self.manifest(draft("W-010", phase_plans=[phase], body=f"## Plan links\n\n{bullet}"))
        prepared = self.prepare_phase_links()
        self.assertIn(bullet, prepared["issues"][0]["body"])
        self.assertEqual(self.prepare_phase_links(), prepared)

    def test_fenced_example_is_preserved_and_rendered_phase_links_are_required(self):
        phase = self.init_roadmap_checkout()
        example = f"````markdown\n## Plan links\n\n- `.agents/plans/receipt-runner/{phase}`\n\n````"
        self.manifest(draft("W-010", phase_plans=[phase], body="Example:\n\n" + example))
        prepared = self.prepare_phase_links()
        body = prepared["issues"][0]["body"]
        self.assertIn(example, body)
        self.assertIn("## Phase plans", body.replace(example, ""))
        self.assertEqual(self.prepare_phase_links(), prepared)
        self.git("add", ".agents")
        self.record_pushed_commit()
        url = f"https://github.com/example/receipt-runner/blob/main/.agents/plans/receipt-runner/{phase}"
        self.state["rendered_body"] = (
            f'<pre><code>{url}</code></pre><!-- <a href="{url}">plan</a> -->'
        )
        self.save_remote()
        report = self.apply(status=1)
        self.assertIn(url, " ".join(report["errors"]))
        self.assertNotEqual(report["roadmap"]["status"], "verified")
        self.state = self.remote()
        self.state["rendered_body"] = f'<a href="{url}"><code>{phase}</code></a>'
        self.save_remote()
        self.assertEqual(self.apply()["roadmap"]["status"], "verified")

    def test_empty_prepared_manifest_requires_a_verified_pushed_branch(self):
        self.init_roadmap_checkout()
        self.manifest()
        self.prepare_phase_links()
        report = self.apply(status=1)
        self.assertIn("Cannot verify the pushed roadmap branch", report["errors"][0])
        self.git("add", ".agents")
        commit = self.record_pushed_commit()
        before = self.remote()
        self.assertEqual(
            self.apply()["roadmap"], {"branch": "main", "commit": commit, "status": "verified"}
        )
        self.assertEqual(self.remote(), before)
        self.assertFalse(self.journal_path.exists())

    def mapi_frontend(self):
        self.git("init", "--quiet", "--initial-branch=main")
        directory = ".agents/plans/mapi/zitadel"
        plan = self.root / directory
        self.manifest_path = plan / "docs/github-issues.json"
        self.manifest_path.parent.mkdir(parents=True)
        self.journal_path = plan / ".github-issue-publication.json"
        phase = "phase/00-baseline/c-002-identity-adapter.md"
        (plan / phase).parent.mkdir(parents=True)
        (plan / phase).write_text("# Browser adapter contract\n")
        url = f"https://github.com/example/receipt-runner/blob/main/{directory}/{phase}"
        # The published MaPi component issues already had direct links under free-form prose.
        body = (
            f"Compare browser origins.\n\nPhase plans under `{directory}/`.\n\n- [`{phase}`]({url})"
        )
        rows = [draft("W-001"), draft("W-002", ["W-001"], phase_plans=[phase], body=body)]
        self.manifest(*rows, slug="mapi-zitadel")
        for number, row in zip((215, 217), rows):
            issue = remote_issue(number, row["id"], state="closed")
            issue.update(
                title=row["title"],
                body=issue_body(row["id"], row["body"]).replace(
                    "cloudflare-native:receipt-runner:", "cloudflare-native:mapi-zitadel:"
                ),
            )
            self.state["issues"].append(issue)
        for number, slug, work_id in ((187, "mapi", "W-002"), (216, "mapi-kratos", "W-004")):
            issue = remote_issue(number, work_id)
            issue["body"] = issue["body"].replace("receipt-runner:", slug + ":")
            self.state["issues"].append(issue)
        self.state["blockers"]["217"] = [315, 316]  # Native IDs for ZITADEL #215 and Kratos #216.
        self.save_remote()
        self.apply()
        return phase, url

    def test_mapi_nested_links_reuse_issues_and_preserve_cross_workstream_edges(self):
        phase, url = self.mapi_frontend()
        prepared = self.prepare_phase_links()
        self.assertEqual(prepared, self.prepare_phase_links())
        self.assertEqual(prepared["slug"], "mapi-zitadel")
        self.assertEqual(prepared["issues"][1]["body"].count(url), 1)
        self.git("add", ".agents/plans/mapi")
        commit = self.record_pushed_commit()
        self.state = self.remote()
        issue = self.state["issues"][1]
        issue["body"] += "\n\nHuman handoff notes."
        issue["title"] = "Maintainer title"
        self.save_remote()
        before = self.remote()
        report = self.apply("--links-only")
        entry = report["issues"]["W-002"]
        self.assertEqual(entry["number"], 217)
        self.assertEqual(entry["phase_plan_urls"], {phase: url})
        self.assertEqual(entry["preserved_blockers"], [316])
        self.assertEqual(report["dependencies"][0]["status"], "verified")
        self.assertEqual(report["roadmap"]["commit"], commit)
        self.assertEqual(report["roadmap"]["status"], "verified")
        after = self.remote()
        expected = before["issues"][1].copy()
        expected["body"] = expected["body"].replace(
            "- [`" + phase + "`](" + url + ")",
            "<!-- cloudflare-native-phase-links:begin -->\n- [`"
            + phase
            + "`]("
            + url
            + ")\n<!-- cloudflare-native-phase-links:end -->",
        )
        before["issues"][1] = expected
        before["edit_requests"].append([217, {"body": expected["body"]}])
        self.assertEqual(after, before)
        self.apply("--links-only")
        self.assertEqual(self.remote(), after)

    def test_links_only_checks_all_identities_before_writes_and_preserves_managed_edits(self):
        self.mapi_frontend()
        prepared = self.prepare_phase_links()
        extra = draft("W-003")
        self.manifest(*prepared["issues"], extra, slug="mapi-zitadel", roadmap_branch="main")
        self.git("add", ".agents")
        self.record_pushed_commit()
        before = self.remote()
        result = self.apply("--links-only", status=1)
        self.assertIn("no existing issue", " ".join(result["errors"]))
        self.assertEqual(self.remote(), before)
        self.manifest_path.write_text(json.dumps(prepared))
        self.git("add", ".agents")
        self.record_pushed_commit()
        self.state["issues"][1]["body"] = self.state["issues"][1]["body"].replace(
            "Compare browser origins.", "Keep the maintainer's additional acceptance case."
        )
        self.save_remote()
        before = self.remote()
        result = self.apply("--links-only", status=1)
        self.assertIn("differs beyond phase links", " ".join(result["errors"]))
        self.assertEqual(self.remote(), before)

    def test_mapi_links_migrate_branch_and_require_a_rendered_anchor(self):
        phase, original_url = self.mapi_frontend()
        branch = "review/mapi"
        prepared = self.prepare_phase_links(branch)
        expected = original_url.replace("/blob/main/", "/blob/review/mapi/")
        body = prepared["issues"][1]["body"]
        self.assertNotIn(original_url, body)
        self.assertEqual(body.count(expected), 1)
        self.git("add", ".agents")
        self.record_pushed_commit(branch)
        self.state["failure"] = "omit_rendered_link"
        self.save_remote()
        failed = self.apply("--links-only", status=1)
        self.assertEqual(failed["roadmap"]["status"], "pushed")
        self.assertIn(expected, " ".join(failed["errors"]))
        self.state = self.remote()
        self.state["failure"] = None
        self.save_remote()
        before = self.remote()
        done = self.apply("--links-only")
        self.assertEqual(done["issues"]["W-002"]["phase_plan_urls"], {phase: expected})
        self.assertEqual(self.remote(), before)

    def test_application_phase_link_requires_the_nested_blob_on_the_pushed_branch(self):
        phase, _ = self.mapi_frontend()
        self.manifest_path = self.root / ".agents/plans/mapi/docs/github-issues.json"
        self.manifest_path.parent.mkdir()
        self.manifest(draft("W-001", phase_plans=["zitadel/" + phase]), slug="mapi")
        prepared = self.prepare_phase_links()
        self.assertIn("/.agents/plans/mapi/zitadel/" + phase, prepared["issues"][0]["body"])
        # A similarly named root plan cannot satisfy the missing component file.
        root_file = self.manifest_path.parent.parent / phase
        root_file.parent.mkdir(parents=True)
        root_file.write_text("# Application plan\n")
        self.git("add", str(root_file), str(self.manifest_path))
        self.record_pushed_commit()
        before = self.remote()
        result = self.apply("--links-only", status=1)
        self.assertIn(".agents/plans/mapi/zitadel/" + phase, result["errors"][0])
        self.assertEqual(self.remote(), before)
        self.manifest(draft("W-001", phase_plans=["../zitadel/" + phase]), slug="mapi")
        self.assertNotEqual(self.cli().returncode, 0)

    def test_ignored_link_update_does_not_verify_the_roadmap(self):
        self.init_roadmap_checkout()
        self.apply()
        self.prepare_phase_links()
        self.git("add", ".agents")
        self.record_pushed_commit()
        self.state["failure"] = "ignore_body"
        self.save_remote()
        report = self.apply(status=1)
        self.assertEqual(report["roadmap"]["status"], "pushed")
        self.assertEqual(report["issues"]["W-010"]["fields"]["body"], "pending")
        self.assertIn("body: GitHub readback differs", report["errors"][0])

    def test_new_manifest_previews_phase_plan_and_second_sync_is_a_no_op(self):
        phase = self.history_phase()
        acceptance = (
            "GET /api/v1/events/ returns the latest 100 own events, including a zero-match event. "
            "A newer foreign event is absent. Check detail and attempt cursors separately."
        )
        specs = milestone_specs("Prototype")
        specs["Prototype"]["due_on"] = "2027-01-15"
        self.manifest(
            draft("W-010", milestone="Prototype", phase_plans=[phase], body=acceptance),
            milestones=specs,
        )
        preview = json.loads(self.cli().stdout)
        self.assertEqual(preview["issues"]["W-010"]["phase_plans"], [phase])
        self.assertEqual(preview["milestones"], {"Prototype": {"status": "pending", **specs["Prototype"]}})
        self.assertEqual(self.remote(), self.state)
        first = self.apply()
        self.assertEqual(
            first["issues"]["W-010"]["fields"],
            {
                "title": "verified",
                "body": "verified",
                "milestone": "verified",
            },
        )
        self.assertEqual(first["milestones"]["Prototype"]["status"], "created")
        self.assertEqual(first["milestones"]["Prototype"]["description"], specs["Prototype"]["description"])
        self.assertEqual(first["milestones"]["Prototype"]["due_on"], "2027-01-15")
        state = self.remote()
        self.assertEqual(state["milestone_requests"], [{
            "title": "Prototype",
            "description": specs["Prototype"]["description"],
            "due_on": "2027-01-15T00:00:00Z",
        }])
        self.assertEqual(state["issues"][0]["milestone"]["title"], "Prototype")
        self.assertIn(acceptance, state["issues"][0]["body"])
        second = self.apply()
        self.assertEqual(second["milestones"]["Prototype"]["status"], "reused")
        self.assertEqual(second["issues"]["W-010"]["number"], first["issues"]["W-010"]["number"])
        self.assertEqual(self.remote(), state)

    def test_new_milestone_without_description_stops_before_remote_writes(self):
        self.manifest(
            draft("W-001", milestone="PoC"), draft("W-010", milestone="Prototype"),
            milestones=milestone_specs("PoC"),
        )
        report = self.apply(status=1)
        self.assertIn("New GitHub milestones require Markdown descriptions: 'Prototype'", report["errors"][0])
        self.assertEqual(self.remote(), self.state)

    def test_invalid_milestone_metadata_fails_preview(self):
        for spec, expected in (
            ({"description": " \n"}, "needs a nonempty Markdown description"),
            ({"description": "A description", "due_on": "2027-02-29"}, "due_on must be a date"),
        ):
            with self.subTest(spec=spec):
                self.manifest(draft("W-001", milestone="PoC"), milestones={"PoC": spec})
                self.assertIn(expected, self.cli().stderr)
                self.assertEqual(self.remote(), self.state)

    def test_new_milestone_reports_metadata_readback_discrepancies(self):
        self.state["failure"] = "ignore_milestone_metadata"
        self.save_remote()
        specs = milestone_specs("PoC")
        specs["PoC"]["due_on"] = "2027-01-15"
        self.manifest(draft("W-001", milestone="PoC"), milestones=specs)
        report = self.apply(status=1)
        self.assertIn("Milestone 'PoC' description differs in GitHub readback.", report["errors"])
        self.assertIn("Milestone 'PoC' due date differs in GitHub readback.", report["errors"])

    def test_milestone_reuses_closed_title_and_readback_detects_ignored_assignment(self):
        self.state["milestones"] = [remote_milestone("Prototype")]
        self.state["milestones"][0].update(description="Maintainer notes", due_on="2027-02-15T00:00:00Z")
        self.state["failure"] = "ignore_assignment"
        self.save_remote()
        self.manifest(draft("W-010", milestone="Prototype", phase_plans=[self.history_phase()]))
        report = self.apply(status=1)
        self.assertEqual(report["milestones"]["Prototype"]["status"], "reused")
        self.assertEqual(report["milestones"]["Prototype"]["description"], "Maintainer notes")
        self.assertEqual(report["milestones"]["Prototype"]["due_on"], "2027-02-15")
        self.assertEqual(report["issues"]["W-010"]["fields"]["milestone"], "pending")
        self.assertIn("milestone: GitHub readback differs", report["errors"][0])
        self.assertEqual(self.remote()["milestone_requests"], [])

    def test_sync_keeps_human_title_notes_and_status_while_updating_managed_text(self):
        specs = milestone_specs("PoC")
        self.manifest(draft("W-010", milestone="PoC", body="Original compatibility cases"), milestones=specs)
        self.apply()
        self.state = self.remote()
        self.assertEqual(self.state["milestone_requests"], [{"title": "PoC", **specs["PoC"]}])
        edited = self.state["issues"][0]
        human_note = "\n\n## Maintainer notes\n\nKeep the body cap here."
        edited.update(title="Maintainer triage title", state="closed", labels=[{"name": "triage"}])
        edited["body"] += human_note
        self.save_remote()
        self.manifest(
            draft(
                "W-010", milestone="Prototype", title="Update history cases", body="Add event list."
            ),
            milestones=milestone_specs("Prototype"),
        )
        report = self.apply(status=1)
        self.assertEqual(
            report["issues"]["W-010"]["fields"],
            {
                "title": "preserved",
                "body": "verified",
                "milestone": "verified",
            },
        )
        observed = self.remote()["issues"][0]
        self.assertEqual(observed["title"], edited["title"])
        self.assertEqual(observed["state"], "closed")
        self.assertEqual(observed["labels"], edited["labels"])
        self.assertEqual(observed["body"], issue_body("W-010", "Add event list.") + human_note)
        self.assertEqual(observed["milestone"]["title"], "Prototype")

    def test_sync_preserves_human_changes_inside_the_managed_section_and_assignment(self):
        self.manifest(
            draft("W-010", milestone="Prototype", body="Original."), milestones=milestone_specs("Prototype")
        )
        self.apply()
        self.state = self.remote()
        edited = self.state["issues"][0]
        self.state["milestones"].append(remote_milestone("Maintainer milestone", 20))
        edited["body"] = issue_body("W-010", "Human correction.")
        edited["milestone"] = self.state["milestones"][-1]
        self.save_remote()
        self.manifest(draft("W-010", milestone="Prototype", body="New plan."))
        report = self.apply(status=1)
        self.assertEqual(report["issues"]["W-010"]["fields"]["body"], "preserved")
        self.assertEqual(report["issues"]["W-010"]["fields"]["milestone"], "preserved")
        self.assertEqual(self.remote(), self.state)

    def test_sync_preserves_a_human_renamed_milestone_without_creating_a_replacement(self):
        self.manifest(draft("W-010", milestone="Prototype"), milestones=milestone_specs("Prototype"))
        self.apply()
        self.state = self.remote()
        self.state["milestones"][0]["title"] = "Maintainer rename"
        self.state["issues"][0]["milestone"]["title"] = "Maintainer rename"
        self.save_remote()
        report = self.apply(status=1)
        self.assertEqual(report["milestones"]["Prototype"]["status"], "preserved")
        self.assertEqual(report["milestones"]["Prototype"]["observed_title"], "Maintainer rename")
        self.assertEqual(self.remote(), self.state)

    def test_older_manifest_leaves_assignment_and_explicit_null_clears_managed_assignment(self):
        self.manifest(draft("W-010", milestone="Prototype"), milestones=milestone_specs("Prototype"))
        self.apply()
        before = self.remote()
        self.manifest(draft("W-010"))
        self.apply()
        self.assertEqual(self.remote(), before)
        self.manifest(draft("W-010", milestone=None))
        report = self.apply()
        self.assertEqual(report["issues"]["W-010"]["fields"]["milestone"], "verified")
        self.assertIsNone(self.remote()["issues"][0]["milestone"])

    def test_changed_dependency_removes_only_the_old_managed_link(self):
        predecessors = (draft("W-005"), draft("W-006"))
        self.manifest(*predecessors, draft("W-010", ["W-005"]))
        original = self.apply()
        history_number = original["issues"]["W-010"]["number"]
        self.state = self.remote()
        self.state["blockers"][str(history_number)].append(999)
        self.save_remote()
        self.manifest(*predecessors, draft("W-010", ["W-006"]))
        report = self.apply()
        self.assertEqual(report["issues"]["W-010"]["number"], history_number)
        self.assertEqual(
            report["removed_dependencies"],
            [
                {"issue": "W-010", "blocked_by": "W-005", "status": "verified"},
            ],
        )
        self.assertEqual(
            report["dependencies"],
            [{"issue": "W-010", "blocked_by": "W-006", "status": "verified"}],
        )
        self.assertEqual(report["issues"]["W-010"]["preserved_blockers"], [999])
        self.assertEqual(sorted(self.remote()["blockers"][str(history_number)]), [102, 999])

    def test_previous_verified_manifest_adopts_old_title_body_and_blocker(self):
        drafts = (draft("W-005"), draft("W-010", ["W-005"], body="Old event history scope."))
        self.manifest(*drafts)
        previous = self.root / "previous.json"
        previous.write_text(self.manifest_path.read_text())
        for number, item in enumerate(drafts, 1):
            issue = remote_issue(number, item["id"])
            issue["title"] = item["title"]
            issue["body"] = issue["body"].replace("Existing body", item["body"])
            self.state["issues"].append(issue)
        self.state["blockers"]["2"] = [101]
        self.save_remote()
        self.manifest(
            drafts[0],
            draft("W-010", title="Add list acceptance", body="Assert latest 100 own events."),
        )
        report = self.apply("--previous-manifest", str(previous))
        issue = self.remote()["issues"][1]
        self.assertEqual(issue["number"], 2)
        self.assertEqual(issue["title"], "Add list acceptance")
        self.assertEqual(issue["body"], issue_body("W-010", "Assert latest 100 own events."))
        self.assertEqual(report["removed_dependencies"][0]["status"], "verified")

    def test_edge_reversal_removes_the_old_managed_link_before_adding_the_new_one(self):
        self.manifest(draft("W-005"), draft("W-010", ["W-005"]))
        initial = self.apply()
        self.manifest(draft("W-005", ["W-010"]), draft("W-010"))
        report = self.apply()
        self.assertEqual(report["removed_dependencies"][0]["status"], "verified")
        self.assertEqual(report["dependencies"][0]["status"], "verified")
        new = self.remote()
        old_number = initial["issues"]["W-010"]["number"]
        self.assertEqual(new["blockers"][str(old_number)], [])
        self.assertEqual(new["blockers"]["1"], [100 + old_number])

    def test_dependency_removal_failure_is_reported_and_retried(self):
        self.manifest(draft("W-005"), draft("W-010", ["W-005"]))
        self.apply()
        self.state = self.remote()
        self.state["failure"] = "reject_removal"
        self.save_remote()
        self.manifest(draft("W-005"), draft("W-010"))
        report = self.apply(status=1)
        self.assertIn("could not remove blocker W-005", report["errors"][0])
        self.assertEqual(report["removed_dependencies"][0]["status"], "pending")
        self.state = self.remote()
        self.state["failure"] = None
        self.save_remote()
        self.assertEqual(self.apply()["removed_dependencies"][0]["status"], "verified")
        self.assertEqual(self.remote()["blockers"]["2"], [])

    def test_adoption_preserves_unknown_legacy_body_and_flags_unknown_title(self):
        self.state["issues"] = [remote_issue(1, "W-010")]
        self.save_remote()
        self.manifest(draft("W-010", title="Plan title", body="New acceptance."))
        report = self.apply(status=1)
        self.assertTrue(report["issues"]["W-010"]["preserved_legacy_body"])
        issue = self.remote()["issues"][0]
        self.assertEqual(issue["title"], "Existing title")
        self.assertIn("Existing body", issue["body"])
        self.assertIn("New acceptance.", issue["body"])

    def test_missing_phase_plan_fails_before_sync(self):
        self.manifest(
            draft(
                "W-010",
                milestone="Prototype",
                phase_plans=[
                    "phase/01-prototype/f-005-event-and-attempt-history.md",
                ],
            )
        )
        self.assertIn("phase plan is missing", self.cli().stderr)
        self.assertEqual(self.remote(), self.state)

    def test_duplicate_marker_stops_before_creating_other_issues(self):
        self.state["issues"] = [remote_issue(3, "W-001"), remote_issue(5, "W-001")]
        self.save_remote()
        self.manifest(draft("W-002"), draft("W-001"))
        self.assertIn("Multiple GitHub issues", self.apply(status=1)["errors"][0])
        self.assertEqual(self.remote(), self.state)

    def test_recover_lost_create_response_without_duplicating_issue(self):
        self.state["failure"] = "lose_response"
        self.save_remote()
        self.manifest(draft("W-001"))
        self.assertEqual(self.apply()["issues"]["W-001"]["status"], "published")
        self.assertEqual(self.apply()["issues"]["W-001"]["status"], "reused")
        self.assertEqual(self.remote()["create_requests"], ["W-001"])

    def test_unresolved_create_requires_explicit_retry_when_still_absent(self):
        self.state["failure"] = "reject_create"
        self.save_remote()
        self.manifest(draft("W-001"), draft("W-002"))
        self.assertIn("unresolved", self.apply(status=1)["errors"][0])
        self.assertEqual(json.loads(self.journal_path.read_text())["issues"], {"W-001": None})
        self.state = self.remote()
        self.state["failure"] = None
        self.save_remote()
        self.assertIn("unresolved previous creation", self.apply(status=1)["errors"][0])
        self.assertEqual(self.remote()["create_requests"], ["W-001"])
        self.apply("--retry-missing", "W-001")
        self.assertEqual(self.remote()["create_requests"], ["W-001", "W-001", "W-002"])

    def test_resume_after_process_stops_with_a_pending_journal(self):
        self.journal_path.write_text(
            json.dumps(
                {
                    "repository": "github.com/example/receipt-runner",
                    "slug": "receipt-runner",
                    "issues": {"W-001": None},
                }
            )
        )
        committed = remote_issue(2, "W-001")
        wanted = draft("W-001")
        committed.update(title=wanted["title"], body=issue_body("W-001", wanted["body"]))
        self.state["issues"] = [committed]
        self.save_remote()
        self.manifest(draft("W-001"), draft("W-002"))
        self.assertEqual(self.apply()["issues"]["W-001"]["number"], 2)
        self.assertEqual(self.remote()["create_requests"], ["W-002"])

    def test_dependency_write_failure_keeps_created_issues_and_resumes(self):
        self.state["failure"] = "reject_dependency"
        self.save_remote()
        self.manifest(draft("W-001"), draft("W-002", ["W-001"]))
        report = self.apply(status=1)
        self.assertEqual(report["issues"]["W-002"]["status"], "published")
        self.assertEqual(report["dependencies"][0]["status"], "pending")
        self.assertIn("W-002 blocked by W-001", report["errors"][0])
        self.state = self.remote()
        self.state["failure"] = None
        self.save_remote()
        self.assertEqual(self.apply()["dependencies"][0]["status"], "verified")
        self.assertEqual(self.remote()["create_requests"], ["W-001", "W-002"])

    def test_a_recorded_issue_without_its_marker_is_not_recreated(self):
        self.manifest(draft("W-001"))
        self.apply()
        self.state = self.remote()
        self.state["issues"][0]["body"] = "Someone removed the marker."
        self.save_remote()
        self.assertIn("no longer matches", self.apply(status=1)["errors"][0])
        self.assertEqual(self.remote(), self.state)

    def test_second_publisher_cannot_acquire_same_plan_lock(self):
        self.manifest(draft("W-001"))
        with (self.root / ".github-issue-publish.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("Another publisher", self.apply(status=1)["errors"][0])
        self.assertEqual(self.remote(), self.state)


if __name__ == "__main__":
    unittest.main()
