"""The CLI's own promises: warn loudly, never fake a short board, read only."""

import datetime as dt
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import estimate
import pytest
import scout
from bounty import HARDWARE_GPU, HARDWARE_NONE, STATUS_OPEN, Bounty
from sources import SourceError, comma, run_gh

TODAY = dt.date(2026, 8, 30)


def mk(ref, **kw):
    base = dict(source="comma", ref=ref, title=ref, url="", amount_usd=500,
                amount_is_stated=True, hardware=HARDWARE_NONE,
                status=STATUS_OPEN, competitors=0, updated_at="2026-08-29")
    base.update(kw)
    return Bounty(**base)


class Board:
    SOURCE = "board"

    def __init__(self, *bounties, warning=None):
        self.bounties, self.warning = bounties, warning

    def fetch(self, warn):
        if self.warning:
            warn(self.warning)
        return list(self.bounties)


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    """Run the scout over fake boards, with its state in a temp folder."""
    monkeypatch.setattr(scout, "ROOT", tmp_path)
    monkeypatch.setattr(scout, "STATE", tmp_path / "state" / "seen.json")
    monkeypatch.setattr(scout, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(estimate, "CACHE_PATH", tmp_path / "state" / "estimates.json")

    def _run(board, *flags):
        monkeypatch.setattr(scout, "ADAPTERS", [board])
        monkeypatch.setattr(sys, "argv", ["scout.py", "--no-model", *flags])
        code = scout.main()
        return code, capsys.readouterr()
    return _run


class TestShortBoardIsNeverSilent:
    WARNING = "comma: no `read:project` scope"

    def test_json_still_warns_and_stdout_stays_json(self, run):
        code, out = run(Board(mk("r#1"), warning=self.WARNING), "--json")
        assert code == 0
        assert [r["ref"] for r in json.loads(out.out)] == ["r#1"]
        assert self.WARNING in out.err

    def test_new_only_with_nothing_new_still_warns(self, run):
        # "no new bounties" from a board that failed to load is not news-free.
        run(Board(mk("r#1")))
        code, out = run(Board(mk("r#1"), warning=self.WARNING), "--new-only")
        assert code == 3
        assert self.WARNING in out.err


class TestNewOnlyWithJson:
    def test_reports_only_what_is_new(self, run):
        run(Board(mk("r#1")), "--json")
        code, out = run(Board(mk("r#1"), mk("r#2")), "--json", "--new-only")
        assert code == 0
        assert [r["ref"] for r in json.loads(out.out)] == ["r#2"]

    def test_nothing_new_is_an_empty_list_and_exit_3(self, run):
        run(Board(mk("r#1")), "--json")
        code, out = run(Board(mk("r#1")), "--json", "--new-only")
        assert code == 3
        assert json.loads(out.out) == []


class TestTinygradCaveat:
    CAVEAT = "tinygrad marks a lock by cell colour"

    def test_report_says_an_open_tinygrad_row_may_be_taken(self, run):
        _, out = run(Board(mk("t#1", source="tinygrad")))
        assert self.CAVEAT in out.out

    def test_report_without_tinygrad_rows_does_not(self, run):
        _, out = run(Board(mk("t#1", source="tinygrad", hardware=HARDWARE_GPU), mk("r#1")))
        assert self.CAVEAT not in out.out


class TestMissingGh:
    def test_a_machine_without_gh_degrades_instead_of_crashing(self, monkeypatch):
        def no_gh(*_a, **_k):
            raise FileNotFoundError("gh")
        monkeypatch.setattr(subprocess, "run", no_gh)
        with pytest.raises(SourceError, match="GitHub CLI"):
            run_gh(["gh", "api", "x"])


class TestCommaDrafts:
    def test_draft_items_keep_their_own_titles_and_refs(self, monkeypatch):
        # A draft has no issue behind it. Without its title, every draft on the
        # board collapsed into one "(draft item)" with one shared ref.
        assert "... on DraftIssue" in comma._QUERY
        titles = ["Port A", "Port B"]
        page = {"data": {"organization": {"projectV2": {"items": {
            "pageInfo": {"hasNextPage": False, "endCursor": None},
            "nodes": [{"content": {"title": t}} for t in titles]}}}}}
        monkeypatch.setattr(comma, "run_gh", lambda *a, **k: subprocess.CompletedProcess(
            a, 0, stdout=json.dumps(page), stderr=""))
        board = comma._from_board(lambda _m: None)
        assert [b.title for b in board] == titles
        assert len({b.ref for b in board}) == 2


class TestEstimateCannotAct:
    def test_claude_reads_the_issue_with_no_tools(self, monkeypatch):
        # Issue text is written by strangers. Handing it to a session that has
        # tools would be the one way this read-only scout could end up acting.
        seen = {}

        def fake_run(argv, **_kw):
            seen["argv"] = argv
            return subprocess.CompletedProcess(argv, 0, stdout="6\n", stderr="")
        monkeypatch.setattr(estimate.shutil, "which", lambda _n: "/bin/claude")
        monkeypatch.setattr(estimate.subprocess, "run", fake_run)
        assert estimate._ask_claude(mk("r#1")) == 6
        argv = seen["argv"]
        assert argv[argv.index("--tools") + 1] == ""
        assert "--strict-mcp-config" in argv   # no connectors either
