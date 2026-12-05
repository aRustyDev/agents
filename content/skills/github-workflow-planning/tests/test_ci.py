import json
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "assets" / "repo-init-ci.py"
EXAMPLE = SCRIPT.parent / "example" / ".github"


class WorkflowGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "fixture@example.test")
        self.git("config", "user.name", "Fixture")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", "/dev/null")
        self.write("src/main.txt", "source\n")
        self.write("docs/intro.md", "docs\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.lanes = {
            "version": 1,
            "lanes": [
                {"id": "test", "job": "test", "workflow": ".github/workflows/test.yml",
                 "check": "test", "events": ["pull_request", "push", "workflow_dispatch", "merge_group"],
                 "paths": ["src/**", "Cargo.lock"], "cells": ["linux", "windows"]},
                {"id": "docs", "job": "docs", "workflow": ".github/workflows/docs.yml",
                 "check": "docs", "events": ["pull_request", "push", "workflow_dispatch", "merge_group"],
                 "paths": ["docs/**"], "cells": ["build"]},
            ],
        }
        self.json("lanes.json", self.lanes)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
        return path

    def json(self, name, value):
        return self.write(name, json.dumps(value))

    def run_cli(self, *args):
        return subprocess.run(["python3", str(SCRIPT), *map(str, args)], cwd=self.root,
                              text=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD").strip()

    def merge_commit(self, tree_source, parents):
        tree = self.git("rev-parse", tree_source + "^{tree}").strip()
        commit = ("tree " + tree + "\n" + "".join("parent " + p + "\n" for p in parents)
                  + "author Fixture <fixture@example.test> 1 +0000\n"
                  + "committer Fixture <fixture@example.test> 1 +0000\n\nfixture merge\n")
        return subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"],
                              cwd=self.root, input=commit, text=True, capture_output=True,
                              check=True).stdout.strip()

    def run_select_in_checkout(self, tested, event_name, event, checkout_sha=None):
        self.json("event.json", event)
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory) / "checkout"
            self.git("worktree", "add", "-q", "--detach", str(checkout), checkout_sha or tested)
            try:
                return subprocess.run(["python3", str(SCRIPT), "select", "--lanes", str(self.root / "lanes.json"),
                                       "--event", str(self.root / "event.json"), "--event-name", event_name,
                                       "--tested-sha", tested, "--run-id", "100", "--attempt", "1",
                                       "--output", str(self.root / "plan.json")],
                                      cwd=checkout, text=True, capture_output=True)
            finally:
                self.git("worktree", "remove", "--force", str(checkout))

    def select(self, head, event_name="pull_request", base=None, action=None):
        event = {"pull_request": {"base": {"sha": base or self.base}, "head": {"sha": head}},
                 "before": base or self.base, "after": head, "merge_group": {"head_sha": head}}
        if action is not None:
            event["action"] = action
        tested = self.merge_commit(head, [base or self.base, head]) if event_name == "pull_request" else head
        result = self.run_select_in_checkout(tested, event_name, event)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return json.loads((self.root / "plan.json").read_text())

    def test_docs_only_and_full_run_events(self):
        self.write("docs/intro.md", "updated docs\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head)["decisions"]}
        self.assertEqual(decisions["docs"]["decision"], "expected")
        self.assertEqual(decisions["test"]["decision"], "excluded")
        self.assertTrue(decisions["test"]["reason"])
        for event_name in ("workflow_dispatch", "merge_group"):
            with self.subTest(event=event_name):
                decisions = self.select(head, event_name)["decisions"]
                self.assertTrue(all(d["decision"] == "expected" for d in decisions))

    def test_cross_scope_rename_and_missing_base_are_conservative(self):
        self.git("mv", "src/main.txt", "docs/main.txt")
        head = self.commit()
        decisions = self.select(head)["decisions"]
        self.assertTrue(all(d["decision"] == "expected" for d in decisions))
        unavailable = self.select(head, base="1" * 40)
        self.assertEqual((unavailable["base"], unavailable["head"]), ("1" * 40, head))
        self.assertTrue(all(d["decision"] == "expected" for d in unavailable["decisions"]))

    def test_pr_retarget_recalculates_selection_from_new_base(self):
        self.write("docs/intro.md", "feature docs\n")
        shared = self.commit()
        self.write("src/main.txt", "feature source\n")
        head = self.commit()
        self.git("checkout", "-qb", "alternate-base", shared)
        self.write("base-only.txt", "target branch\n")
        alternate = self.commit()

        before = self.select(head, base=self.base)
        after = self.select(head, base=alternate, action="edited")
        self.assertEqual((before["base"], before["head"]), (self.base, head))
        self.assertEqual((after["base"], after["head"]), (alternate, head))
        before_decisions = {d["id"]: d["decision"] for d in before["decisions"]}
        after_decisions = {d["id"]: d["decision"] for d in after["decisions"]}
        self.assertEqual(before_decisions, {"test": "expected", "docs": "expected"})
        self.assertEqual(after_decisions, {"test": "expected", "docs": "excluded"})

    def test_pr_event_requires_matching_ordered_merge_parents(self):
        self.write("src/main.txt", "feature\n")
        head = self.commit()
        unrelated_base = self.merge_commit(self.base, [self.base])
        event = {"action": "edited", "pull_request": {"base": {"sha": self.base}, "head": {"sha": head}}}
        valid = self.merge_commit(head, [self.base, head])
        accepted = self.run_select_in_checkout(valid, "pull_request", event)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads((self.root / "plan.json").read_text())["tested_sha"], valid)
        for label, tested, payload in (
            ("stale base", self.merge_commit(head, [unrelated_base, head]), event),
            ("wrong head", self.merge_commit(head, [self.base, unrelated_base]), event),
            ("reversed parents", self.merge_commit(head, [head, self.base]), event),
            ("extra parent", self.merge_commit(head, [self.base, head, unrelated_base]), event),
            ("nonmerge", head, event),
            ("missing base", valid, {"pull_request": {"head": {"sha": head}}}),
            ("malformed head", valid, {"pull_request": {"base": {"sha": self.base}, "head": {"sha": "HEAD"}}}),
        ):
            with self.subTest(label=label):
                self.write("plan.json", '{"old":true}')
                result = self.run_select_in_checkout(tested, "pull_request", payload)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("fresh PR event", result.stderr)
                self.assertFalse((self.root / "plan.json").exists())

    def test_checked_out_sha_and_event_sha_must_match(self):
        self.write("src/main.txt", "change\n")
        head = self.commit()
        for label, name, event in (
            ("changed push", "push", {"before": self.base, "after": self.base}),
            ("deleted push", "push", {"before": self.base, "after": "0" * 40}),
            ("missing push", "push", {"before": self.base}),
            ("changed merge group", "merge_group", {"merge_group": {"head_sha": self.base}}),
            ("missing merge group", "merge_group", {}),
        ):
            with self.subTest(event=label):
                self.write("plan.json", '{"old":true}')
                result = self.run_select_in_checkout(head, name, event)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse((self.root / "plan.json").exists())
        self.write("plan.json", '{"old":true}')
        result = self.run_select_in_checkout(head, "workflow_dispatch", {}, checkout_sha=self.base)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.root / "plan.json").exists())

    def test_shallow_history_cannot_exclude_a_lane(self):
        self.write("docs/intro.md", "updated docs\n")
        head = self.commit()
        # Git can still resolve the merge base and produce a diff when the
        # repository is shallow, but ancestry coverage is not established.
        self.write(".git/shallow", self.base + "\n")
        self.assertEqual(self.git("rev-parse", "--is-shallow-repository").strip(), "true")
        self.assertEqual(self.git("merge-base", self.base, head).strip(), self.base)
        plan = self.select(head)
        self.assertEqual((plan["base"], plan["head"]), (self.base, head))
        self.assertTrue(all(d["decision"] == "expected" and d["reason"] == "full diff unavailable"
                            for d in plan["decisions"]))

    def test_multiple_merge_bases_cannot_exclude_a_lane(self):
        tree = self.git("rev-parse", "HEAD^{tree}").strip()
        first = self.git("commit-tree", tree, "-p", self.base, "-m", "first").strip()
        second = self.git("commit-tree", tree, "-p", self.base, "-m", "second").strip()
        left = self.git("commit-tree", tree, "-p", first, "-p", second, "-m", "left").strip()
        right = self.git("commit-tree", tree, "-p", second, "-p", first, "-m", "right").strip()
        self.assertEqual(set(self.git("merge-base", "--all", left, right).split()), {first, second})
        plan = self.select(right, base=left)
        self.assertEqual((plan["base"], plan["head"]), (left, right))
        self.assertTrue(all(d["decision"] == "expected" and d["reason"] == "full diff unavailable"
                            for d in plan["decisions"]))

    def test_leading_recursive_glob_includes_repository_root(self):
        self.lanes["lanes"][0]["paths"] = ["**/*.toml"]
        self.json("lanes.json", self.lanes)
        self.write("project.toml", "version = 1\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head)["decisions"]}
        self.assertEqual(decisions["test"]["decision"], "expected")
        self.assertEqual(decisions["docs"]["decision"], "excluded")
        self.write("nested/project.toml", "version = 2\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head)["decisions"]}
        self.assertEqual(decisions["test"]["decision"], "expected")

    def test_multiple_recursive_globs_select_each_zero_directory_combination(self):
        self.lanes["lanes"][0]["paths"] = ["src/**/tests/**/file.py"]
        self.json("lanes.json", self.lanes)
        previous = self.base
        for path in ("src/pkg/tests/file.py", "src/tests/unit/file.py",
                     "src/tests/file.py", "src/pkg/tests/unit/file.py"):
            with self.subTest(path=path):
                self.write(path, "fixture\n")
                head = self.commit()
                decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
                self.assertEqual(decisions["test"]["decision"], "expected")
                self.assertEqual(decisions["docs"]["decision"], "excluded")
                previous = head
        self.write("docs/other.md", "docs only\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
        self.assertEqual(decisions["test"]["decision"], "excluded")
        self.assertEqual(decisions["docs"]["decision"], "expected")

    def test_github_optional_and_repeated_characters_use_real_changed_paths(self):
        self.lanes["lanes"][0]["paths"] = ["*.jsx?", "src/a[0-9]+.txt"]
        self.json("lanes.json", self.lanes)
        previous = self.base
        for path in ("page.js", "page.jsx", "src/a1.txt", "src/a11.txt"):
            with self.subTest(path=path):
                self.write(path, "fixture\n")
                head = self.commit()
                decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
                self.assertEqual(decisions["test"]["decision"], "expected")
                self.assertEqual(decisions["docs"]["decision"], "excluded")
                previous = head
        self.write("src/a.txt", "not matched\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
        self.assertEqual(decisions["test"]["decision"], "excluded")

    def test_single_star_stays_in_directory_and_escapes_are_literal(self):
        self.lanes["lanes"][0]["paths"] = ["src/*.py", r"src/literal\+\?.txt"]
        self.json("lanes.json", self.lanes)
        previous = self.base
        for path, expected in (("src/direct.py", "expected"), ("src/nested/deep.py", "excluded"),
                               ("src/literal+?.txt", "expected"), ("src/literalX.txt", "excluded")):
            with self.subTest(path=path):
                self.write(path, "fixture\n")
                head = self.commit()
                decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
                self.assertEqual(decisions["test"]["decision"], expected)
                previous = head

    def test_unsupported_path_patterns_fallback_before_short_circuit_or_empty_diff(self):
        self.lanes["lanes"].append({"id": "pr-only", "job": "pr-only", "workflow": ".github/workflows/pr-only.yml",
                                    "check": "pr-only", "events": ["pull_request"], "paths": ["pr/**"],
                                    "cells": ["linux"]})
        previous = self.base
        for index, pattern in enumerate(("!docs/**", "src/{a,b}.py", "src/[!a].py", "src/[z-a].py",
                                         "src/file\\", "src/*?.txt", "src/x??.txt")):
            with self.subTest(pattern=pattern):
                self.lanes["lanes"][0]["paths"] = ["**", pattern]
                self.json("lanes.json", self.lanes)
                self.write(f"input-{index}.txt", "fixture\n")
                head = self.commit()
                for base in (head, previous):
                    decisions = {d["id"]: d for d in self.select(head, "push", base=base)["decisions"]}
                    for lane in ("test", "docs"):
                        self.assertEqual(decisions[lane]["decision"], "expected")
                        self.assertEqual(decisions[lane]["reason"], "unsupported path pattern")
                    self.assertEqual(decisions["pr-only"]["decision"], "excluded")
                    self.assertEqual(decisions["pr-only"]["reason"], "event not applicable")
                previous = head

    def test_oversized_pattern_selects_all_applicable_lanes(self):
        self.lanes["lanes"][0]["paths"] = ["x" * 1025]
        self.json("lanes.json", self.lanes)
        self.write("unrelated.txt", "fixture\n")
        head = self.commit()
        decisions = self.select(head, "push")["decisions"]
        self.assertTrue(all(d["decision"] == "expected" and d["reason"] == "path pattern evaluation limit"
                            for d in decisions))

    def test_aggregate_matching_budget_falls_back_on_real_diff(self):
        # Each path/pattern comparison is cheap; the shared total is bounded.
        self.lanes["lanes"][0]["paths"] = [f"missing-{i}/**" for i in range(30)]
        self.json("lanes.json", self.lanes)
        self.write("unrelated.txt", "fixture\n")
        head = self.commit()
        self.json("event.json", {"before": self.base, "after": head})
        validation_cost = sum(len(pattern) for lane in self.lanes["lanes"] for pattern in lane["paths"])
        bootstrap = (
            "import importlib.util,sys; "
            "spec=importlib.util.spec_from_file_location('ci',sys.argv.pop(1)); "
            "module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); "
            f"module.MAX_SELECTION_WORK={validation_cost + 30}; sys.exit(module.main())"
        )
        result = subprocess.run(["python3", "-c", bootstrap, str(SCRIPT), "select",
            "--lanes", "lanes.json", "--event", "event.json", "--event-name", "push",
            "--tested-sha", head, "--run-id", "100", "--attempt", "1", "--output", "plan.json"],
            cwd=self.root, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        decisions = json.loads((self.root / "plan.json").read_text())["decisions"]
        self.assertTrue(all(d["decision"] == "expected" and d["reason"] == "path pattern evaluation limit"
                            for d in decisions))

    def test_recursive_glob_expansion_limit_selects_all_applicable_lanes(self):
        self.lanes["lanes"][0]["paths"] = ["src" + "".join(f"/**/p{i}" for i in range(10)) + "/file.py"]
        self.lanes["lanes"].append({"id": "pr-only", "job": "pr-only", "workflow": ".github/workflows/pr-only.yml",
                                    "check": "pr-only", "events": ["pull_request"], "paths": ["pr/**"],
                                    "cells": ["linux"]})
        self.json("lanes.json", self.lanes)
        self.write("unrelated.txt", "fixture\n")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head, "push")["decisions"]}
        for lane in ("test", "docs"):
            self.assertEqual(decisions[lane]["decision"], "expected")
            self.assertEqual(decisions[lane]["reason"], "path pattern expansion limit")
        self.assertEqual(decisions["pr-only"]["decision"], "excluded")
        self.assertEqual(decisions["pr-only"]["reason"], "event not applicable")

    def test_adjacent_recursive_globs_include_zero_and_nested_directories(self):
        self.lanes["lanes"][0]["paths"] = ["src/**/**/target.py"]
        self.json("lanes.json", self.lanes)
        previous = self.base
        for path in ("src/target.py", "src/pkg/target.py", "src/pkg/tests/target.py"):
            with self.subTest(path=path):
                self.write(path, "fixture\n")
                head = self.commit()
                decisions = {d["id"]: d for d in self.select(head, "push", base=previous)["decisions"]}
                self.assertEqual(decisions["test"]["decision"], "expected")
                self.assertEqual(decisions["docs"]["decision"], "excluded")
                previous = head

    def test_changed_gitlinks_select_all_even_when_git_config_ignores_submodules(self):
        self.lanes["lanes"][0]["paths"] = ["vendor/module/**"]
        self.json("lanes.json", self.lanes)
        self.git("config", "diff.ignoreSubmodules", "all")
        previous = self.base
        for action in ("add", "update", "delete"):
            if action == "delete":
                self.git("update-index", "--force-remove", "vendor/module")
            else:
                self.git("update-index", "--add", "--cacheinfo", f"160000,{previous},vendor/module")
            self.git("commit", "-qm", action)
            head = self.git("rev-parse", "HEAD").strip()
            plan = self.select(head, base=previous)
            with self.subTest(action=action):
                self.assertEqual((plan["base"], plan["head"]), (previous, head))
                self.assertTrue(all(d["decision"] == "expected" and d["reason"] == "full diff unavailable"
                                    for d in plan["decisions"]))
            previous = head

    def test_deletion_and_shared_input_select_consumers(self):
        self.lanes["lanes"][1]["paths"].append("Cargo.lock")
        self.json("lanes.json", self.lanes)
        self.git("rm", "src/main.txt")
        head = self.commit()
        decisions = {d["id"]: d for d in self.select(head)["decisions"]}
        self.assertEqual(decisions["test"]["decision"], "expected")
        self.assertEqual(decisions["docs"]["decision"], "excluded")
        self.write("Cargo.lock", "shared input\n")
        head = self.commit()
        decisions = self.select(head)["decisions"]
        self.assertTrue(all(d["decision"] == "expected" for d in decisions))

    def test_gate_accepts_exclusion_only_if_job_skipped(self):
        self.write("docs/intro.md", "updated docs\n")
        head = self.commit()
        plan = self.select(head)
        tested = plan["tested_sha"]
        verdict = {"lane": "docs", "tested_sha": tested, "run_id": "100",
                   "attempt": "1", "cells": ["build"], "result": "success"}
        needs = {"selector": {"result": "success", "outputs": {"plan": json.dumps(plan)}},
                 "test": {"result": "skipped", "outputs": {}},
                 "docs": {"result": "success", "outputs": {"verdict": json.dumps(verdict)}}}
        self.json("needs.json", needs)
        args = ("gate", "--lanes", "lanes.json", "--plan", "plan.json", "--needs", "needs.json",
                "--tested-sha", tested, "--run-id", "100", "--attempt", "1")
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        needs["test"]["result"] = "failure"
        self.json("needs.json", needs)
        self.assertNotEqual(self.run_cli(*args).returncode, 0)

    def test_invalid_declaration_fails(self):
        self.lanes["lanes"].append(dict(self.lanes["lanes"][0]))
        self.json("lanes.json", self.lanes)
        self.json("event.json", {})
        result = self.run_cli("select", "--lanes", "lanes.json", "--event", "event.json",
                              "--event-name", "workflow_dispatch", "--tested-sha", self.base,
                              "--run-id", "100", "--attempt", "1", "--output", "plan.json")
        self.assertNotEqual(result.returncode, 0)

    def test_duplicate_declaration_keys_fail_selection_and_clear_old_plan(self):
        self.json("event.json", {})
        args = ("select", "--lanes", "lanes.json", "--event", "event.json",
                "--event-name", "workflow_dispatch", "--tested-sha", self.base,
                "--run-id", "100", "--attempt", "1", "--output", "plan.json")
        declaration = json.dumps(self.lanes)
        variants = (
            declaration.replace('"version": 1', '"version": 2, "version": 1', 1),
            declaration.replace('"cells": ["linux", "windows"]',
                                '"cells": ["linux", "windows"], "cells": ["linux"]', 1),
            declaration.replace('"cells": ["linux", "windows"]',
                                '"cells": ["linux", "windows"], "ce\\u006cls": ["linux"]', 1),
        )
        for malformed in variants:
            with self.subTest(declaration=malformed):
                self.write("lanes.json", malformed)
                self.write("plan.json", "old evidence")
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Duplicate JSON key in lane declaration", result.stderr)
                self.assertFalse((self.root / "plan.json").exists())

    def test_gate_rejects_duplicate_cells_even_if_last_value_matches_plan(self):
        self.lanes["lanes"][0]["cells"] = ["linux"]
        self.json("lanes.json", self.lanes)
        plan = self.select(self.base, "workflow_dispatch")
        verdict = lambda lane: {"lane": lane, "tested_sha": self.base, "run_id": "100",
                                "attempt": "1", "cells": next(x["cells"] for x in self.lanes["lanes"]
                                                               if x["id"] == lane), "result": "success"}
        needs = {"selector": {"result": "success", "outputs": {"plan": json.dumps(plan)}},
                 "test": {"result": "success", "outputs": {"verdict": json.dumps(verdict("test"))}},
                 "docs": {"result": "success", "outputs": {"verdict": json.dumps(verdict("docs"))}}}
        self.json("needs.json", needs)
        args = ("gate", "--lanes", "lanes.json", "--plan", "plan.json", "--needs", "needs.json",
                "--tested-sha", self.base, "--run-id", "100", "--attempt", "1")
        self.assertEqual(self.run_cli(*args).returncode, 0)
        declaration = json.dumps(self.lanes)
        variants = (
            (declaration.replace('"version": 1', '"version": 2, "version": 1', 1), "version"),
            (declaration.replace('"cells": ["linux"]',
                '"cells": ["linux", "windows"], "cells": ["linux"]', 1), "cells"),
        )
        for malformed, key in variants:
            with self.subTest(key=key):
                self.write("lanes.json", malformed)
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Duplicate JSON key in lane declaration: {key}", result.stderr)

    def test_empty_path_declaration_fails(self):
        self.lanes["lanes"][0]["paths"] = []
        self.json("lanes.json", self.lanes)
        result = self.run_cli("index", "--lanes", "lanes.json", "--output", "index.md")
        self.assertNotEqual(result.returncode, 0)

    def test_index_preserves_unmanaged_content_and_is_idempotent(self):
        args = ("index", "--lanes", "lanes.json", "--output", "index.md")
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        index = self.root / "index.md"
        original = index.read_text()
        original = original.replace("# Workflow index\n", "# Workflow index\n\nHandwritten introduction.\n")
        original += "\nStandalone legacy check: quality / clippy.\n"
        index.write_text(original)
        self.assertEqual(self.run_cli(*args).returncode, 0)
        self.assertEqual(index.read_text(), original)
        self.lanes["lanes"][0]["check"] = "new test check"
        self.json("lanes.json", self.lanes)
        self.assertEqual(self.run_cli(*args).returncode, 0)
        changed = index.read_text()
        self.assertIn("Handwritten introduction.\n", changed)
        self.assertTrue(changed.endswith("\nStandalone legacy check: quality / clippy.\n"))
        self.assertIn("new test check", changed)
        self.assertEqual(self.run_cli(*args).returncode, 0)
        self.assertEqual(index.read_text(), changed)

    def test_index_labels_called_workflow_and_caller_job_separately(self):
        self.write(".github/workflows/docs.yml", "jobs:\n  render_docs:\n    runs-on: ubuntu-latest\n")
        self.lanes["lanes"][1]["job"] = "docs_caller"
        self.json("lanes.json", self.lanes)
        result = self.run_cli("index", "--lanes", "lanes.json", "--output", "index.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        index = (self.root / "index.md").read_text()
        self.assertIn("| Reusable workflow / caller job |", index)
        self.assertIn("| docs | .github/workflows/docs.yml / docs_caller |", index)
        self.assertNotIn(".github/workflows/docs.yml / render_docs", index)

    def test_index_refuses_unmarked_or_ambiguous_documents_without_writing(self):
        begin = "<!-- BEGIN repo-init workflow index -->"
        end = "<!-- END repo-init workflow index -->"
        args = ("index", "--lanes", "lanes.json", "--output", "index.md")
        for existing in ("# Handwritten index\n", f"{begin}\nmissing end\n",
                         f"{end}\n{begin}\n", f"{begin}\n{end}\n{begin}\n{end}\n",
                         f"prefix {begin}\n{end}\n"):
            with self.subTest(existing=existing):
                index = self.write("index.md", existing)
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(index.read_text(), existing)

    def test_example_index_retains_workflow_summaries_when_lane_changes(self):
        example = (EXAMPLE / "workflows" / "README.md").read_text()
        index = self.write("example-index.md", example)
        lane = json.loads((EXAMPLE / "ci-lanes.json").read_text())
        lane["lanes"][0]["check"] = "updated test check"
        self.json("example-lanes.json", lane)
        args = ("index", "--lanes", "example-lanes.json", "--output", index)
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        updated = index.read_text()
        summaries = example.split("<!-- BEGIN repo-init workflow index -->", 1)[0]
        self.assertIn("[`ci.yml`](ci.yml)", summaries)
        self.assertIn("[`reusable-test.yml`](reusable-test.yml)", summaries)
        self.assertTrue(updated.startswith(summaries))
        self.assertIn("updated test check", updated)
        self.assertEqual(self.run_cli(*args).returncode, 0)
        self.assertEqual(index.read_text(), updated)

    def test_index_preserves_crlf_outside_managed_block(self):
        begin = "<!-- BEGIN repo-init workflow index -->"
        end = "<!-- END repo-init workflow index -->"
        index = self.root / "index.md"
        index.write_bytes(f"intro\r\n{begin}\r\nold\r\n{end}\r\nmanual\r\n".encode())
        args = ("index", "--lanes", "lanes.json", "--output", "index.md")
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        generated = index.read_bytes()
        self.assertTrue(generated.startswith(b"intro\r\n"))
        self.assertTrue(generated.endswith(b"\r\nmanual\r\n"))
        self.assertNotIn(b"\n", generated.replace(b"\r\n", b""))
        self.assertEqual(self.run_cli(*args).returncode, 0)
        self.assertEqual(index.read_bytes(), generated)

    def test_wiring_requires_correct_workflows_and_dependencies(self):
        lanes = EXAMPLE / "ci-lanes.json"
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        workflow = self.write("ci.yml", original)
        args = ("check-wiring", "--lanes", lanes, "--workflow", workflow, "--default-branch", "main")
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for changed in (
            original.replace("needs: [selector, test]", "needs: [selector]"),
            original.replace("needs: selector\n    if:", "needs: []\n    if:"),
            original.replace("./.github/workflows/reusable-test.yml", "./.github/workflows/other.yml"),
            original.replace("  merge_group:\n", ""),
        ):
            with self.subTest(workflow=changed):
                self.assertNotEqual(changed, original)
                workflow.write_text(changed)
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_wiring_requires_explicit_pr_types_in_mapping_trigger(self):
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        prefix = "on:\n  pull_request:\n    types: [opened, synchronize, reopened, edited]\n  push:\n    branches: [main]\n  workflow_dispatch:\n  merge_group:"
        self.assertIn(prefix, original)
        lane = json.loads((EXAMPLE / "ci-lanes.json").read_text())
        workflow = self.write("ci.yml", original.replace(prefix, "on: [pull_request, push, workflow_dispatch, merge_group]"))
        self.json("lanes.json", lane)
        args = ("check-wiring", "--lanes", "lanes.json", "--workflow", workflow, "--default-branch", "main")
        result = self.run_cli(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must include opened, synchronize, reopened, and edited", result.stderr)
        workflow.write_text(original)
        self.assertEqual(self.run_cli(*args).returncode, 0)

    def test_wiring_requires_pr_push_and_manual_even_when_lanes_omit_them(self):
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        prefix = "on:\n  pull_request:\n    types: [opened, synchronize, reopened, edited]\n  push:\n    branches: [main]\n  workflow_dispatch:\n  merge_group:"
        self.assertIn(prefix, original)
        lane = json.loads((EXAMPLE / "ci-lanes.json").read_text())
        workflow = self.write("ci.yml", original)
        args = ("check-wiring", "--lanes", "lanes.json", "--workflow", workflow, "--default-branch", "main")
        for missing in ("pull_request", "push", "workflow_dispatch"):
            with self.subTest(missing=missing):
                events = [event for event in ("pull_request", "push", "workflow_dispatch", "merge_group")
                          if event != missing]
                lane["lanes"][0]["events"] = events
                self.json("lanes.json", lane)
                workflow.write_text(original.replace(prefix, "on: [" + ", ".join(events) + "]"))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Caller is missing required workflow events: " + missing, result.stderr)
        for single in ("pull_request", "push", "workflow_dispatch"):
            with self.subTest(single=single):
                lane["lanes"][0]["events"] = [single]
                self.json("lanes.json", lane)
                workflow.write_text(original.replace(prefix, "on: " + single))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Caller is missing required workflow events", result.stderr)
        lane["lanes"][0]["events"] = ["pull_request", "push", "workflow_dispatch"]
        self.json("lanes.json", lane)
        workflow.write_text(original.replace("  merge_group:\n", ""))
        self.assertEqual(self.run_cli(*args).returncode, 0)

    def test_wiring_rejects_pr_path_filters_but_allows_branch_and_type_filters(self):
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        lane = EXAMPLE / "ci-lanes.json"
        pr = "  pull_request:\n    types: [opened, synchronize, reopened, edited]\n"
        self.assertIn(pr, original)
        workflow = self.write("ci.yml", original)
        args = ("check-wiring", "--lanes", lane, "--workflow", workflow, "--default-branch", "main")
        for key in ("paths", "paths-ignore"):
            with self.subTest(filter=key):
                workflow.write_text(original.replace(pr, f"  pull_request:\n    {key}: ['src/**']\n    types: [opened, synchronize, reopened, edited]\n", 1))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must not use workflow-level path filters", result.stderr)
        for allowed in ("    types: [opened, synchronize, reopened, edited]\n",
                        "    branches: [main]\n    types: [opened, synchronize, reopened, edited]\n",
                        "    types: [edited, opened, synchronize, reopened, labeled]\n"):
            with self.subTest(allowed=allowed):
                workflow.write_text(original.replace(pr, "  pull_request:\n" + allowed, 1))
                result = self.run_cli(*args)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_wiring_requires_pr_activity_types_and_unfiltered_push_paths(self):
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        workflow = self.write("ci.yml", original)
        args = ("check-wiring", "--lanes", EXAMPLE / "ci-lanes.json", "--workflow", workflow,
                "--default-branch", "main")
        original_pr = "  pull_request:\n    types: [opened, synchronize, reopened, edited]\n"
        for types in ("[opened]", "[opened, synchronize]", "[opened, synchronize, reopened]", "[]", "opened"):
            with self.subTest(types=types):
                workflow.write_text(original.replace(original_pr, f"  pull_request:\n    types: {types}\n", 1))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must include opened, synchronize, reopened, and edited", result.stderr)
        for pr in ("  pull_request:\n", "  pull_request:\n    branches: [main]\n"):
            with self.subTest(default_types=pr):
                workflow.write_text(original.replace(original_pr, pr, 1))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must include opened, synchronize, reopened, and edited", result.stderr)
        for key in ("paths", "paths-ignore"):
            with self.subTest(push_filter=key):
                workflow.write_text(original.replace("  push:\n", f"  push:\n    {key}: ['src/**']\n", 1))
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("push must not use workflow-level path filters", result.stderr)

    def test_wiring_requires_provable_default_branch_coverage(self):
        original = (EXAMPLE / "workflows" / "ci.yml").read_text()
        workflow = self.write("ci.yml", original)
        args = ("check-wiring", "--lanes", EXAMPLE / "ci-lanes.json", "--workflow", workflow,
                "--default-branch", "main")
        push = "  push:\n    branches: [main]\n"
        cases = (
            original.replace(push, "  push:\n    branches: [other]\n", 1),
            original.replace(push, "  push:\n    branches: [main, '!main']\n", 1),
            original.replace(push, "  push:\n    branches-ignore: [other]\n", 1),
            original.replace(push, "  push:\n    tags: ['v*']\n", 1),
            original.replace("  pull_request:\n", "  pull_request:\n    branches: [other]\n", 1),
            original.replace("  pull_request:\n", "  pull_request:\n    branches-ignore: [other]\n", 1),
        )
        for changed in cases:
            with self.subTest(workflow=changed):
                self.assertNotEqual(original, changed)
                workflow.write_text(changed)
                self.assertNotEqual(self.run_cli(*args).returncode, 0)
        workflow.write_text(original.replace(push, "  push:\n    branches: [main, 'release/**']\n    tags: ['v*']\n", 1))
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        workflow.write_text(original)
        self.assertNotEqual(self.run_cli(*args[:-1], "trunk").returncode, 0)
        # GitHub treats '+' as a pattern operator although Git permits it in a
        # branch name. Equal YAML text does not prove literal coverage.
        workflow.write_text(original.replace("branches: [main]", "branches: ['release+candidate']", 1))
        result = self.run_cli(*args[:-1], "release+candidate")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Cannot prove push covers the default branch", result.stderr)
        workflow.write_text(original.replace(push, "  push:\n", 1))
        result = self.run_cli(*args[:-1], "release+candidate")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_wiring_rejects_misspelled_or_duplicate_lane_events(self):
        workflow = EXAMPLE / "workflows" / "ci.yml"
        lane = json.loads((EXAMPLE / "ci-lanes.json").read_text())
        args = ("check-wiring", "--lanes", "lanes.json", "--workflow", workflow, "--default-branch", "main")
        for events in (["pull_requset"], ["pull_request", "pull_request"]):
            with self.subTest(events=events):
                lane["lanes"][0]["events"] = events
                self.json("lanes.json", lane)
                self.assertNotEqual(self.run_cli(*args).returncode, 0)

    def test_gate_requires_same_attempt_and_successful_lane_verdicts(self):
        plan = self.select(self.base, "workflow_dispatch")
        verdict = lambda lane: {"lane": lane, "tested_sha": self.base, "run_id": "100",
                                "attempt": "1", "cells": next(x["cells"] for x in self.lanes["lanes"]
                                                               if x["id"] == lane), "result": "success"}
        needs = {"selector": {"result": "success", "outputs": {"plan": json.dumps(plan)}},
                 "test": {"result": "success", "outputs": {"verdict": json.dumps(verdict("test"))}},
                 "docs": {"result": "success", "outputs": {"verdict": json.dumps(verdict("docs"))}}}
        self.json("needs.json", needs)
        args = ("gate", "--lanes", "lanes.json", "--plan", "plan.json", "--needs", "needs.json",
                "--tested-sha", self.base, "--run-id", "100", "--attempt", "1")
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for label, change in (
            ("failed selector", lambda n: n["selector"].update(result="failure")),
            ("failed job", lambda n: n["test"].update(result="failure")),
            ("missing job", lambda n: n.pop("test")),
            ("stale attempt", lambda n: n["test"]["outputs"].update(verdict=json.dumps({**verdict("test"), "attempt": "2"}))),
            ("wrong sha", lambda n: n["test"]["outputs"].update(verdict=json.dumps({**verdict("test"), "tested_sha": "bad"}))),
            ("missing verdict", lambda n: n["test"]["outputs"].clear()),
            ("old verdict without cells", lambda n: n["test"]["outputs"].update(verdict=json.dumps(
                {k: v for k, v in verdict("test").items() if k != "cells"}))),
            ("reordered cells", lambda n: n["test"]["outputs"].update(verdict=json.dumps(
                {**verdict("test"), "cells": ["windows", "linux"]}))),
        ):
            with self.subTest(label=label):
                modified = json.loads(json.dumps(needs))
                change(modified)
                self.json("needs.json", modified)
                self.assertNotEqual(self.run_cli(*args).returncode, 0)
        plan["decisions"].pop()
        self.json("plan.json", plan)
        needs["selector"]["outputs"]["plan"] = json.dumps(plan)
        self.json("needs.json", needs)
        self.assertNotEqual(self.run_cli(*args).returncode, 0)

    def test_matrix_requires_each_current_attempt_cell(self):
        records = self.root / "records"
        records.mkdir()
        args = ("matrix-verdict", "--lane", "test", "--cells", '["linux","windows"]',
                "--records", records, "--tested-sha", self.base, "--run-id", "100",
                "--attempt", "2", "--output", "verdict.json")
        def record(cell, attempt):
            self.json(f"records/{cell}.json", {"lane": "test", "cell": cell,
                      "tested_sha": self.base, "run_id": "100", "attempt": str(attempt), "result": "success"})
        record("linux", 2)
        missing = self.run_cli(*args)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("windows", missing.stderr)
        self.assertIn("Re-run all jobs", missing.stderr)
        record("windows", 1)
        self.assertNotEqual(self.run_cli(*args).returncode, 0)
        record("windows", 2)
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        verdict = json.loads((self.root / "verdict.json").read_text())
        self.assertEqual(verdict["result"], "success")
        self.assertEqual(verdict["cells"], ["linux", "windows"])
        self.write("records/duplicate.json", (records / "linux.json").read_text())
        self.assertNotEqual(self.run_cli(*args).returncode, 0)
        self.assertFalse((self.root / "verdict.json").exists())

    def test_gate_rejects_miswired_matrix_passing_only_one_planned_cell(self):
        plan = self.select(self.base, "workflow_dispatch")
        self.json("records/linux.json", {"lane": "test", "cell": "linux", "tested_sha": self.base,
                                         "run_id": "100", "attempt": "1", "result": "success"})
        matrix_args = ("matrix-verdict", "--lane", "test", "--cells", '["linux"]',
                       "--records", "records", "--tested-sha", self.base, "--run-id", "100",
                       "--attempt", "1", "--output", "verdict.json")
        result = self.run_cli(*matrix_args)
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = json.loads((self.root / "verdict.json").read_text())
        needs = {"selector": {"result": "success", "outputs": {"plan": json.dumps(plan)}},
                 "test": {"result": "success", "outputs": {"verdict": json.dumps(verdict)}},
                 "docs": {"result": "success", "outputs": {"verdict": json.dumps(
                     {"lane": "docs", "tested_sha": self.base, "run_id": "100", "attempt": "1",
                      "cells": ["build"], "result": "success"})}}}
        self.json("needs.json", needs)
        gate_args = ("gate", "--lanes", "lanes.json", "--plan", "plan.json", "--needs", "needs.json",
                     "--tested-sha", self.base, "--run-id", "100", "--attempt", "1")
        result = self.run_cli(*gate_args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Verdict cells do not match the planned cells", result.stderr)
        self.json("records/windows.json", {"lane": "test", "cell": "windows", "tested_sha": self.base,
                                           "run_id": "100", "attempt": "1", "result": "success"})
        full_args = tuple('["linux","windows"]' if value == '["linux"]' else value for value in matrix_args)
        result = self.run_cli(*full_args)
        self.assertEqual(result.returncode, 0, result.stderr)
        needs["test"]["outputs"]["verdict"] = (self.root / "verdict.json").read_text()
        self.json("needs.json", needs)
        result = self.run_cli(*gate_args)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
