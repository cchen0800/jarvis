"""He keeps Chris's place.

Chris, 2026-09-02: "I want to ask 'Where was I?' so that I can quickly
resume something after changing contexts." And the floor under it: "Never
invents a next step when the recorded context is insufficient."

What this file guards:

- The snapshot reads the checkout, not the model: branch, commits, the
  title of the Claude Code session that was open.
- "Where was I" says the objective, the branch and the next step, each from
  the record, and says plainly when no next step is written down.
- An idea, a next step and a wrap-up land on the project's log with a stamp
  and a source; forget retires a line without deleting the history.
- "This project" is the one touched last, and two touched together are a
  question, not a guess.
- Old context is labelled old, older still is labelled stale.
- Both doors carry the tools, and the fast lane answers without a model.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import projects, stage


def _git(path: Path, *args: str, when: float | None = None) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"@{int(when)} +0000"
    subprocess.run(["git", "-C", str(path), *args], check=True,
                   capture_output=True, env=env)


def _repo(base: Path, name: str, commits: int = 2) -> Path:
    """A repo with its commits two days old, so a test that cares about
    what was touched last is deciding on the session, not on setup."""
    p = (base / name)
    p.mkdir()
    p = p.resolve()      # macOS: /var is /private/var, and slugs must agree
    _git(p, "init", "-q", "-b", "main")
    _git(p, "remote", "add", "origin", f"git@github.com:cchen0800/{name}.git")
    for i in range(commits):
        (p / f"f{i}.txt").write_text(str(i))
        _git(p, "add", ".")
        _git(p, "commit", "-q", "-m", f"commit {i} of {name}",
             when=time.time() - 2 * 86400 + i)
    return p


def _session(sessions: Path, repo: Path, title: str, first: str, last: str,
             when: float | None = None) -> None:
    d = sessions / projects._claude_slug(repo)
    d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when or time.time()))
    rows = [{"type": "ai-title", "aiTitle": title},
            {"type": "user", "timestamp": stamp, "cwd": str(repo),
             "gitBranch": "main", "message": {"role": "user", "content": first}},
            {"type": "user", "timestamp": stamp, "cwd": str(repo),
             "gitBranch": "main",
             "message": {"role": "user",
                         "content": [{"type": "text", "text": last}]}}]
    (d / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")


class Sandbox(unittest.TestCase):
    """Every test gets its own life OS, its own home, and its own host."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "context" / "jarvis" / "projects"
        self.sessions = base / "claude"
        for what, value in (("_root", lambda: self.root),
                            ("_claude_sessions_dir", lambda p: self.sessions),
                            ("HOST", "laptop")):
            patcher = mock.patch.object(projects, what, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.repos = base / "repos"
        self.repos.mkdir()
        stage.show("idle")


class TheSnapshotReadsTheCheckoutTests(Sandbox):

    def test_branch_commits_and_the_session_title_are_recorded(self):
        repo = _repo(self.repos, "jarvis")
        (repo / "wip.txt").write_text("x")
        _session(self.sessions, repo, "Wake word tuning",
                 "make the wake word stricter", "run the tests again")
        out = projects.snapshot(repo)
        self.assertTrue(out["ok"])
        self.assertEqual(out["slug"], "jarvis")
        self.assertEqual(out["branch"], "main")
        self.assertEqual(out["dirty_count"], 1)
        self.assertEqual([c["text"] for c in out["commits"]],
                         ["commit 1 of jarvis", "commit 0 of jarvis"])
        self.assertEqual(out["session"]["title"], "Wake word tuning")
        self.assertEqual(out["session"]["last"], "run the tests again")
        saved = json.loads((self.root / "jarvis" / "snapshot.laptop.json").read_text())
        self.assertEqual(saved["host"], "laptop")
        self.assertGreater(saved["at"], time.time() - 5)

    def test_the_slug_comes_from_the_remote_so_two_checkouts_are_one_project(self):
        repo = _repo(self.repos, "homectl-checkout")
        _git(repo, "remote", "set-url", "origin", "git@github.com:cchen0800/jarvis.git")
        self.assertEqual(projects.slug_for(repo), "jarvis")
        # And the Mini's folder name is an alias of the same project.
        projects.register(repo)
        self.assertEqual(projects.resolve("homectl")["slug"], "jarvis")

    def test_a_worktree_is_recorded_under_its_main_checkout(self):
        repo = _repo(self.repos, "jarvis")
        wt = self.repos / "jarvis-wt"
        _git(repo, "worktree", "add", "-q", "-b", "feature", str(wt))
        (wt / "wip.txt").write_text("x")
        out = projects.snapshot(wt)
        self.assertEqual(out["path"], str(repo.resolve()))
        self.assertIn("feature", out["worktrees"])
        # The branch and the dirty files are the worktree's: that is where
        # he was, even though the project is filed under main's path.
        self.assertEqual(out["branch"], "feature")
        self.assertEqual(out["dirty_count"], 1)
        self.assertEqual(out["worktree"], str(wt.resolve()))
        self.assertEqual(projects.where_was_i("jarvis")["branch"], "feature")

    def test_a_folder_that_is_not_a_repo_is_still_a_project(self):
        (self.repos / "context").mkdir()
        out = projects.snapshot(self.repos / "context")
        self.assertTrue(out["ok"])
        self.assertFalse(out["git"])
        self.assertEqual(out["slug"], "context")


class WhereWasITests(Sandbox):

    def setUp(self):
        super().setUp()
        self.repo = _repo(self.repos, "jarvis")
        _session(self.sessions, self.repo, "Wake word tuning",
                 "make the wake word stricter", "run the tests again")
        projects.snapshot(self.repo)

    def test_it_says_the_objective_and_admits_there_is_no_next_step(self):
        w = projects.where_was_i("jarvis")
        self.assertTrue(w["ok"])
        self.assertEqual(w["objective"]["text"], "Wake word tuning")
        self.assertIn("Claude Code session", w["objective"]["source"])
        self.assertIsNone(w["next"])
        self.assertIn("No next step is written down", w["said"])
        self.assertIn("Next: nothing written down", w["screen"]["body"])
        self.assertIn("Wake word tuning", w["said"])
        self.assertIn("Branch main", w["said"])

    def test_a_next_step_he_said_comes_back_with_its_source(self):
        projects.note("next", "retrain the verifier", "jarvis")
        w = projects.where_was_i("jarvis")
        self.assertEqual(w["next"]["text"], "retrain the verifier")
        self.assertEqual(w["next"]["source"], "his words")
        self.assertIn("Next: retrain the verifier", w["said"])

    def test_every_fact_carries_a_time_and_a_source(self):
        projects.note("problem", "the C920 drops out", "jarvis")
        w = projects.where_was_i("jarvis")
        for item in [w["objective"]] + w["changes"] + w["unresolved"]:
            self.assertTrue(item["at"], item)
            self.assertTrue(item["source"], item)
            self.assertIn("ago", item)

    def test_old_context_is_labelled_not_presented_as_now(self):
        old = time.time() - 4 * 86400
        snap = json.loads((self.root / "jarvis" / "snapshot.laptop.json").read_text())
        snap["at"] = old
        snap["session"]["last_at"] = old
        (self.root / "jarvis" / "snapshot.laptop.json").write_text(json.dumps(snap))
        w = projects.where_was_i("jarvis")
        self.assertTrue(w["stale"])
        self.assertTrue(w["objective"]["old"])
        self.assertIn("days ago", w["said"])
        self.assertIn("that is old", w["said"])
        self.assertIn("(stale)", w["screen"]["title"])

    def test_an_unknown_project_is_a_question_with_real_names(self):
        w = projects.where_was_i("nonsense-project-name")
        self.assertFalse(w["ok"])
        self.assertIn("jarvis", w["choices"])
        self.assertIn("Which project", w["say"])


class TheRecordTests(Sandbox):

    def setUp(self):
        super().setUp()
        self.repo = _repo(self.repos, "jarvis")
        projects.snapshot(self.repo)

    def test_an_idea_lands_with_a_stamp_and_a_short_confirmation(self):
        out = projects.note("idea", "let TV queues hold documentation pages",
                            "jarvis", context="he was on the queue code")
        self.assertTrue(out["ok"])
        self.assertEqual(out["say"], "Idea filed under jarvis.")
        rows = projects.log("jarvis")
        self.assertEqual(rows[-1]["kind"], "idea")
        self.assertEqual(rows[-1]["source"], "voice")
        self.assertEqual(rows[-1]["context"], "he was on the queue code")
        self.assertGreater(rows[-1]["at"], time.time() - 5)
        # And the readable page beside it, for Chris and for /checkin.
        page = (self.root / "jarvis" / "notes.md").read_text()
        self.assertIn("let TV queues hold documentation pages", page)

    def test_a_wrap_up_records_the_git_facts_and_asks_for_the_next_step(self):
        (self.repo / "today.txt").write_text("t")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "today's commit")
        out = projects.wrap_up("jarvis", changed="built the queue")
        self.assertTrue(out["ok"])
        rec = out["recorded"]
        self.assertEqual(rec["branch"], "main")
        self.assertEqual(rec["changed"], "built the queue")
        # Only today's work: the first wrap-up does not claim the history.
        self.assertEqual(rec["commits"], ["today's commit"])
        self.assertEqual(rec["next"], "")
        self.assertIn("What is next", out["say"])
        self.assertIn("ask", out)
        # It feeds "where was I".
        w = projects.where_was_i("jarvis")
        self.assertEqual(w["last_wrap_up"]["text"], "built the queue")
        self.assertEqual(w["changes"][0]["text"], "built the queue")

    def test_a_wrap_up_with_a_next_step_does_not_ask(self):
        out = projects.wrap_up("jarvis", changed="x", next_step="write tests")
        self.assertNotIn("ask", out)
        self.assertEqual(projects.where_was_i("jarvis")["next"]["text"], "write tests")

    def test_the_second_wrap_up_only_counts_commits_since_the_first(self):
        projects.wrap_up("jarvis", changed="first")
        time.sleep(1.1)
        (self.repo / "new.txt").write_text("n")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "one more")
        out = projects.wrap_up("jarvis", changed="second")
        self.assertEqual(out["recorded"]["commits"], ["one more"])

    def test_forget_retires_a_line_and_keeps_the_history(self):
        rid = projects.note("fact", "wrong thing", "jarvis")["id"]
        self.assertIn(rid, [r["id"] for r in projects.log("jarvis")])
        out = projects.forget(rid, "jarvis")
        self.assertTrue(out["ok"])
        self.assertNotIn(rid, [r["id"] for r in projects.log("jarvis")])
        raw = (self.root / "jarvis" / "log.jsonl").read_text()
        self.assertIn("wrong thing", raw)
        self.assertIn('"forget"', raw)

    def test_facts_are_inspectable_line_by_line_with_ids(self):
        projects.note("decision", "Tailscale only, no public URL", "jarvis")
        out = projects.facts("jarvis")
        self.assertTrue(out["ok"])
        rec = out["records"][-1]
        self.assertEqual(rec["kind"], "decision")
        self.assertTrue(rec["id"])
        self.assertEqual(out["snapshots"][0]["host"], "laptop")

    def test_a_kind_the_record_does_not_take_is_refused(self):
        self.assertFalse(projects.note("rumour", "x", "jarvis")["ok"])
        self.assertFalse(projects.note("idea", "   ", "jarvis")["ok"])


class ThisProjectTests(Sandbox):

    def test_this_project_is_the_one_touched_last(self):
        a = _repo(self.repos, "alpha")
        b = _repo(self.repos, "beta")
        projects.snapshot(a)
        projects.snapshot(b)
        _session(self.sessions, a, "Alpha work", "do alpha", "more alpha",
                 when=time.time() - 3600)
        _session(self.sessions, b, "Beta work", "do beta", "more beta",
                 when=time.time() - 60)
        projects.snapshot(a)
        projects.snapshot(b)
        self.assertEqual(projects.active()["project"]["slug"], "beta")
        out = projects.note("idea", "an idea for beta")
        self.assertEqual(out["project"], "beta")

    def test_two_touched_together_are_a_question(self):
        a = _repo(self.repos, "alpha")
        b = _repo(self.repos, "beta")
        now = time.time()
        _session(self.sessions, a, "Alpha work", "do alpha", "more alpha", when=now - 120)
        _session(self.sessions, b, "Beta work", "do beta", "more beta", when=now - 60)
        projects.snapshot(a)
        projects.snapshot(b)
        found = projects.active()
        self.assertEqual({r["slug"] for r in found["ambiguous"]}, {"alpha", "beta"})
        out = projects.note("idea", "which one")
        self.assertFalse(out["ok"])
        self.assertTrue(out["needs_clarification"])
        self.assertIn("alpha", out["say"])
        self.assertIn("beta", out["say"])

    def test_the_deck_card_is_room_safe(self):
        repo = _repo(self.repos, "jarvis")
        _session(self.sessions, repo, "Wake word tuning", "a", "b")
        projects.snapshot(repo)
        projects.note("idea", "a secret idea", "jarvis")
        projects.note("next", "retrain the verifier", "jarvis")
        card = projects.card()
        self.assertEqual(card["eyebrow"], "where you left off")
        self.assertIn("retrain the verifier", card["headline"])
        self.assertNotIn("secret", json.dumps(card))


class BothDoorsCarryTheToolsTests(Sandbox):
    """The bedroom uses live.Tools; a laptop driving the real room uses
    HTTPTools. A tool in only one of them is the oldest bug in this repo."""

    def setUp(self):
        super().setUp()
        self.repo = _repo(self.repos, "jarvis")
        _session(self.sessions, self.repo, "Wake word tuning", "a", "b")
        projects.snapshot(self.repo)

    def test_the_model_is_told_the_tools_exist(self):
        from homectl import live as live_mod
        names = [t["name"] for block in live_mod.TOOLS
                 for t in block.get("function_declarations", [])]
        self.assertIn("where_was_i", names)
        self.assertIn("project_note", names)

    def test_the_bedroom_door_writes_the_record_without_the_server(self):
        from homectl import live as live_mod
        out = live_mod.Tools().run("project_note", {"action": "idea",
                                                    "text": "an idea",
                                                    "project": "jarvis"})
        self.assertEqual(out["result"]["say"], "Idea filed under jarvis.")
        self.assertEqual(projects.log("jarvis")[-1]["text"], "an idea")

    def test_the_bedroom_door_asks_the_room_for_where_so_the_card_is_shown(self):
        from homectl import live as live_mod
        sent = {}

        class Fake(live_mod.Tools):
            def _server_post(self, path, body, timeout=10):
                sent.update({"path": path, "body": body})
                return {"ok": True, "say": "x"}

        Fake().run("where_was_i", {"project": "jarvis"})
        self.assertEqual(sent["path"], "/project")
        self.assertEqual(sent["body"]["action"], "where")

    def test_the_laptop_door_posts_to_the_room(self):
        from homectl import live as live_mod
        sent = {}

        class Fake(live_mod.HTTPTools):
            def _req(self, method, path, body=None):
                sent.update({"method": method, "path": path, "body": body})
                return {"ok": True}

        Fake("http://x", "t").run("project_note", {"action": "wrap_up",
                                                    "changed": "c", "next": "n"})
        self.assertEqual((sent["method"], sent["path"]), ("POST", "/project"))
        self.assertEqual(sent["body"]["action"], "wrap_up")
        self.assertEqual(sent["body"]["next"], "n")

    def test_the_room_serves_the_routes(self):
        import server
        self.assertIn("/project", server.ROUTES["POST"])
        self.assertIn("/where", server.ROUTES["GET"])
        self.assertIn("/projects", server.ROUTES["GET"])

    def test_the_route_shows_the_card_and_hands_back_the_sentence(self):
        import server
        out = server._project_action({"action": "where", "project": "jarvis"})
        self.assertTrue(out["ok"])
        self.assertEqual(out["say"], out["said"])
        st = stage.state()
        self.assertEqual(st["kind"], "text")
        self.assertEqual(st["payload"]["title"], "jarvis")
        self.assertIn("Wake word tuning", st["payload"]["body"])

    def test_where_was_i_is_a_fast_lane(self):
        import server
        said = server._fast_intent("jarvis where was i with jarvis")
        self.assertIn("Wake word tuning", said)
        self.assertIn("No next step is written down", said)
        self.assertEqual(stage.state()["kind"], "text")

    def test_the_warm_brain_has_the_same_tools(self):
        import re
        src = Path(__file__).resolve().parent.parent.joinpath("mcp_server.py").read_text()
        for name in ("where_was_i", "project_note"):
            m = re.search(r"@mcp\.tool\(\)\s*\ndef " + name + r"\(", src)
            self.assertIsNotNone(m, name)
        self.assertIn('_homectl_post("/project"', src)


if __name__ == "__main__":
    unittest.main()
