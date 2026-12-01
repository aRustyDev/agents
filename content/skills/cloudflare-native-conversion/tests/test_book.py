"""Build a small roadmap and check links in the rendered mdBook."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CHECKER = Path(__file__).resolve().parents[1] / "scripts" / "check_book.py"
PHASE = "phase/01-prototype/f-005-event-and-attempt-history.md"
INVENTORY = f'# Features\n\n| ID | Plans |\n| --- | --- |\n| <a id="f-005"></a>F-005 | [Prototype]({PHASE}#acceptance-evidence) |\n'
PROMISE_HEADER = (
    "| Promise | Tracked issue | Acceptance case | Setup | Action | Expected result |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
)
PROMISE = (
    "| List zero-match events | [W-010](github-issues.md#w-010) | List recent events | Seed a zero-match event "
    "| List the application's events | The zero-match event ID is present |\n"
)
ACCEPTANCE = (
    "### Acceptance criteria\n\n"
    "- **List recent events.** Seed a zero-match event. List the application's events. "
    "Expected result. The zero-match event ID is present"
)
CHAPTERS = {
    "ROADMAP.md": "# Roadmap\n\n[Milestone](milestone/01-prototype.md#exit-gate)\n",
    "PLAN.md": "# Engineering plan\n",
    "FEATURES.md": INVENTORY,
    "CAPABILITIES.md": "# Capabilities\n",
    "docs/assessment.md": "# Assessment\n",
    "docs/conversion-map.md": "# Conversion map\n",
    "docs/source-spec.md": "# Source specification\n",
    "docs/telemetry.md": "# Telemetry\n",
    "docs/github-issues.md": '# Issues\n\n<a id="w-010"></a> W-010\n',
    "milestone/01-prototype.md": f"# Prototype\n\n## Exit gate\n\n[History](../{PHASE})\n",
    PHASE: (
        "# Event and attempt history\n\n## Acceptance evidence\n\n"
        "Compare the exact 100 latest own IDs, including the zero-match event.\n\n"
        "[F-005](../../FEATURES.md#f-005) · [W-010](../../docs/github-issues.md#w-010)\n"
    ),
}


@unittest.skipUnless(shutil.which("mdbook"), "mdBook is required for rendered integration tests")
class BookTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.plan = Path(root.name) / "plan"
        self.book = Path(root.name) / "book"
        self.write("book.toml", '[book]\nsrc = "."\n[build]\ncreate-missing = false\n')
        for name, content in CHAPTERS.items():
            self.write(name, content)

    def write(self, name, content):
        path = self.plan / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def build_and_check(self, chapters):
        rows = [f"- [Chapter {i}]({path})\n" for i, path in enumerate(chapters, 1)]
        self.write("SUMMARY.md", "# Summary\n\n" + "".join(rows))
        subprocess.run(
            ["mdbook", "build", "--dest-dir", str(self.book), str(self.plan)],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        return subprocess.run(
            [sys.executable, str(CHECKER), str(self.plan), str(self.book)],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )

    def test_checks_links_and_anchors_in_the_complete_rendered_book(self):
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def version_two_manifest(self, body=ACCEPTANCE):
        self.write(
            "docs/github-issues.json",
            json.dumps(
                {
                    "schema_version": 2,
                    "slug": "chook0f",
                    "repository": "example/cHook0f",
                    "issues": [
                        {
                            "id": "W-010",
                            "title": "Cover history",
                            "body": body,
                            "blocked_by": [],
                            "phase_plans": [PHASE],
                            "type": "Task",
                            "labels": ["enhancement"],
                            "fields": {
                                "Priority": "High",
                                "Uncertainty": "Low",
                                "Complexity": "Low",
                            },
                        }
                    ],
                }
            ),
        )

    def test_wrong_inventory_row_and_missing_hub_link_fail_with_summary_intact(self):
        self.write("FEATURES.md", INVENTORY.replace("[Prototype]", " |\n| F-006 | [Prototype]"))
        self.write("milestone/01-prototype.md", "# Prototype\n\n## Exit gate\n")
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("F-005 row needs a direct link", result.stdout)
        self.assertIn("milestone/01-prototype.md: missing direct link", result.stdout)

    def test_phase_requires_its_assigned_issue_even_if_another_link_resolves(self):
        self.version_two_manifest()
        self.write("docs/source-spec.md", "# Source specification\n\n" + PROMISE_HEADER + PROMISE)
        self.write(
            "docs/github-issues.md",
            CHAPTERS["docs/github-issues.md"] + '\n<a id="w-011"></a> W-011\n',
        )
        self.write(PHASE, CHAPTERS[PHASE].replace("w-010", "w-011"))
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("missing link to tracked work W-010", result.stdout)

    def test_published_issue_url_can_identify_tracked_work(self):
        self.version_two_manifest()
        self.write(
            ".github-issue-publication.json",
            json.dumps(
                {
                    "repository": "github.com/example/chook0f",
                    "slug": "chook0f",
                    "issues": {"W-010": 19},
                }
            ),
        )
        issue = "https://github.com/Example/cHook0f/issues/19"
        self.write(
            "docs/source-spec.md",
            "# Spec\n\n" + PROMISE_HEADER + PROMISE.replace("github-issues.md#w-010", issue),
        )
        self.write(PHASE, CHAPTERS[PHASE].replace("../../docs/github-issues.md#w-010", issue))
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.write(PHASE, CHAPTERS[PHASE].replace("../../docs/github-issues.md#w-010", issue + "0"))
        self.assertIn("missing link to tracked work W-010", self.build_and_check(CHAPTERS).stdout)

    def test_promise_requires_tracking_issue_and_named_observable_test(self):
        self.version_two_manifest()
        self.write("docs/source-spec.md", "# Source specification\n\n" + PROMISE_HEADER + PROMISE)
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 0, result.stdout)
        for row, expected in (
            (
                PROMISE.replace("[W-010](github-issues.md#w-010)", f"[Phase](../{PHASE})"),
                "tracked issue link",
            ),
            (PROMISE.replace("List recent events", ""), "lacks acceptance case"),
            (PROMISE.replace("The zero-match event ID is present", ""), "lacks expected result"),
        ):
            with self.subTest(expected=expected):
                self.write(
                    "docs/source-spec.md", "# Source specification\n\n" + PROMISE_HEADER + row
                )
                result = self.build_and_check(CHAPTERS)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(expected, result.stdout)
        self.write("docs/source-spec.md", "# Source specification\n")
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing compatibility promise table", result.stdout)

    def test_case_id_name_and_result_must_share_an_acceptance_item_in_the_tracked_issue(self):
        header = PROMISE_HEADER.replace("| Promise |", "| Case ID | Promise |").replace(
            "| --- |", "| --- | --- |", 1
        )
        row = PROMISE.replace("| List zero-match", "| AC-010 | List zero-match")
        self.write("docs/source-spec.md", "# Spec\n\n" + header + row)
        valid = ACCEPTANCE.replace("List recent events.", "AC-010 — List recent events.")
        for body in (
            valid.replace("AC-010", "AC-011"),
            valid.replace("List recent events", "Read event detail"),
            valid.replace("The zero-match event ID is present", "The payload is present"),
            valid.replace("Expected result.", "\n- **Read event detail.** Expected result."),
            valid.replace("### Acceptance criteria", "### Scope"),
        ):
            with self.subTest(body=body):
                self.version_two_manifest(body)
                result = self.build_and_check(CHAPTERS)
                self.assertEqual(result.returncode, 1)
                self.assertIn("W-010 acceptance criteria need case 'AC-010", result.stdout)
        self.version_two_manifest(valid)
        self.assertEqual(self.build_and_check(CHAPTERS).returncode, 0)

    def test_legacy_v2_case_name_still_requires_the_list_assertion_in_its_issue(self):
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        self.version_two_manifest(
            "### Acceptance criteria\n\n- **Read event detail.** Expected result. The payload is present"
        )
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1)
        self.assertIn("W-010 acceptance criteria need case 'List recent events'", result.stdout)

    def test_setup_and_list_action_must_belong_to_the_same_acceptance_item(self):
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        setup = "Seed a zero-match event."
        action = "List the application's events."
        for body in (
            ACCEPTANCE.replace(action, "Fetch a single event by ID."),
            ACCEPTANCE.replace(setup, "Seed an event with a delivery attempt."),
            ACCEPTANCE.replace(setup + " " + action, ""),
            ACCEPTANCE.replace(action, "") + "\n- **Another case.** " + action,
            ACCEPTANCE.replace(setup + " " + action, action + " " + setup),
        ):
            with self.subTest(body=body):
                self.version_two_manifest(body)
                result = self.build_and_check(CHAPTERS)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("W-010 acceptance criteria need case", result.stdout)

    def test_hidden_or_example_markdown_cannot_supply_an_acceptance_item(self):
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        self.write("local-example.md", ACCEPTANCE)
        for template in (
            "<!--\n{}\n\n-->",
            "````markdown\n{}\n\n````",
            "### Acceptance criteria\n\n<!--\n{}\n\n-->",
            "### Acceptance criteria\n\n<template>\n\n{}\n\n</template>",
            "### Acceptance criteria\n\n<div hidden>\n\n{}\n\n</div>",
            "{{{{#include " + str(self.plan / "local-example.md") + "}}}}",
        ):
            with self.subTest(template=template):
                self.version_two_manifest(template.format(ACCEPTANCE))
                result = self.build_and_check(CHAPTERS)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("W-010 acceptance criteria need case", result.stdout)

    def test_acceptance_and_table_compare_the_visible_markdown(self):
        def formatted(text):
            return (
                text.replace("recent events", "*recent* events")
                .replace("Seed a zero-match", "Seed a `zero-match`")
                .replace(
                    "application's events", "application's [events](https://example.org/events/)"
                )
                .replace("zero-match event ID", "**zero-match event ID**")
            )

        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + formatted(PROMISE))
        self.version_two_manifest(
            formatted(ACCEPTANCE.replace("**List recent events.**", "List recent events.")).replace(
                "Expected result.", "<!-- working note -->\n  Expected result."
            )
        )
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_annotated_allocations_in_legacy_v2_inventory_need_their_phase(self):
        self.version_two_manifest()
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        hub = "milestone/02-mvp.md"
        self.write(hub, "# 02 · MVP\n")
        chapters = [*CHAPTERS, hub]
        inventory = (
            INVENTORY.replace("ID | Plans", "ID | Milestone phase plans")
            .rstrip()
            .removesuffix(" |")
        )
        for note in ("MVP (feasibility study only)", "02-mvp (boundary study only)"):
            self.write("FEATURES.md", inventory + ", " + note + " |\n")
            result = self.build_and_check(chapters)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("F-005 missing phase plan for 02-mvp", result.stdout)
        parity = "milestone/03-parity.md"
        self.write(parity, "# 03 · Compatibility and Ory adoption\n")
        self.write("FEATURES.md", inventory + " (compare with MVP, then Production) |\n")
        self.assertEqual(self.build_and_check([*chapters, parity]).returncode, 0)
        self.write("FEATURES.md", inventory + ", Compatibility and Ory adoption (study) |\n")
        self.assertIn(
            "missing phase plan for 03-parity", self.build_and_check([*chapters, parity]).stdout
        )

        phase = PHASE.replace("01-prototype", "02-mvp")
        self.write(phase, CHAPTERS[PHASE])
        self.write(hub, f"# 02 · MVP\n\n[History](../{phase})\n")
        self.write("FEATURES.md", inventory + f", [MVP]({phase}) (feasibility study only) |\n")
        result = self.build_and_check([*chapters, parity, phase])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_inline_literal_whitespace_is_significant_in_the_action_and_result(self):
        action = "Send `GET  /events`"
        assertion = 'Response body equals `{"name":"A  B"}`'
        original_action = "List the application's events"
        original_result = "The zero-match event ID is present"
        promise = PROMISE.replace(original_action, action).replace(original_result, assertion)
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + promise)
        correct = ACCEPTANCE.replace(original_action, action).replace(original_result, assertion)
        for body, expected in (
            (correct.replace("Seed a", "Seed\n  a"), 0),
            (correct.replace("A  B", "A B"), 1),
            (correct.replace("GET  /events", "GET /events"), 1),
        ):
            with self.subTest(body=body):
                self.version_two_manifest(body)
                result = self.build_and_check(CHAPTERS)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("W-010 acceptance criteria need case", result.stdout)

    def test_issue_criteria_use_the_roadmaps_smart_punctuation_setting(self):
        self.write("plan.css", "main { color: black; }\n")
        self.write(
            "book.toml",
            '[book]\nsrc = "."\n[output.html]\nsmart-punctuation = false\nadditional-css = ["plan.css"]\n',
        )
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        self.version_two_manifest()
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.version_two_manifest(ACCEPTANCE.replace("application's", "application\u2019s"))
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("W-010 acceptance criteria need case", result.stdout)

        with patch.dict(os.environ, {"MDBOOK_OUTPUT__HTML__SMART_PUNCTUATION": "true"}):
            result = self.build_and_check(CHAPTERS)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_legacy_phase_link_disambiguates_duplicate_milestone_titles(self):
        self.version_two_manifest()
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        hub = "milestone/02-client-prototype.md"
        self.write(hub, "# Prototype\n")
        chapters = [*CHAPTERS, hub]
        result = self.build_and_check(chapters)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for allocation, error in (
            ("02-client-prototype (study)", "missing phase plan for 02-client-prototype"),
            ("Prototype (study)", "ambiguous milestone"),
        ):
            with self.subTest(allocation=allocation):
                self.write(
                    "FEATURES.md", INVENTORY.rstrip().removesuffix(" |") + f", {allocation} |\n"
                )
                result = self.build_and_check(chapters)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(error, result.stdout)

    def test_active_and_deferred_inventory_allocations_are_checked_in_both_directions(self):
        self.version_two_manifest()
        self.write("docs/source-spec.md", "# Spec\n\n" + PROMISE_HEADER + PROMISE)
        inventory = (
            "# Capabilities\n\n| ID | Milestones | Plans |\n| --- | --- | --- |\n"
            "| C-006 | 01-prototype | Prototype implementation |\n"
        )
        self.write("CAPABILITIES.md", inventory)
        result = self.build_and_check(CHAPTERS)
        self.assertEqual(result.returncode, 1)
        self.assertIn("C-006 active item needs a direct link", result.stdout)
        self.write(
            "CAPABILITIES.md",
            inventory.replace("01-prototype | Prototype implementation", "Deferred | Deferred"),
        )
        self.write(
            "FEATURES.md",
            INVENTORY.replace("ID | Plans", "ID | Milestones | Plans")
            .replace("| --- | --- |", "| --- | --- | --- |")
            .replace("F-005 |", "F-005 | 01-prototype, 02-mvp |"),
        )
        self.assertIn("02-mvp", self.build_and_check(CHAPTERS).stdout)
        self.write("FEATURES.md", INVENTORY)
        self.assertEqual(self.build_and_check(CHAPTERS).returncode, 0)

    def test_unversioned_and_v1_books_retain_legacy_inventory_and_issue_body_support(self):
        self.write("FEATURES.md", INVENTORY + "| F-006 | Future work |\n")
        for header in ({}, {"schema_version": 1}):
            self.write(
                "docs/github-issues.json",
                json.dumps(
                    {
                        **header,
                        "slug": "old",
                        "issues": [
                            {
                                "id": "W-010",
                                "title": "History",
                                "body": "Legacy scope",
                                "blocked_by": [],
                            }
                        ],
                    }
                ),
            )
            self.assertEqual(self.build_and_check(CHAPTERS).returncode, 0)

    def test_reports_missing_required_chapter_and_broken_rendered_anchor(self):
        self.write("ROADMAP.md", "# Roadmap\n\n[Milestone](milestone/01-prototype.md#missing)\n")
        result = self.build_and_check(path for path in CHAPTERS if path != PHASE)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"Chapter {PHASE} is missing", result.stdout)
        self.assertIn("#missing has a missing rendered anchor", result.stdout)


if __name__ == "__main__":
    unittest.main()
