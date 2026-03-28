from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from git_inversion.core import HeuristicGitInversionAnalyzer, RepoRecord


def make_repo(
    name: str,
    stars: int,
    updated_at: str,
    description: str,
    *,
    topics: list[str] | None = None,
    archived: bool = False,
) -> RepoRecord:
    return RepoRecord(
        name=name,
        html_url=f"https://github.com/{name}",
        description=description,
        stars=stars,
        forks=max(1, stars // 10),
        topics=topics or [],
        archived=archived,
        updated_at=updated_at,
    )


class GitInversionTest(unittest.TestCase):
    def test_mesh_networking_fixture(self) -> None:
        repos = [
            make_repo("legacy/mesh", 12000, "2022-01-01T00:00:00Z", "mesh library", topics=["mesh"]),
            make_repo("fresh/meshd", 180, "2026-03-01T00:00:00Z", "mesh daemon", topics=["mesh", "server"]),
            make_repo("tools/radio-mesh", 90, "2026-02-10T00:00:00Z", "mesh ops toolkit", topics=["mesh", "ops"]),
        ]
        report = HeuristicGitInversionAnalyzer().analyze("mesh networking", repos)
        self.assertTrue(report.overhyped)
        self.assertTrue(report.undervalued)

    def test_local_first_fixture(self) -> None:
        repos = [
            make_repo("old/local-sync", 9000, "2023-06-01T00:00:00Z", "local-first sync engine", topics=["sync"]),
            make_repo("new/local-eval", 75, "2026-03-10T00:00:00Z", "evaluation kit", topics=["evaluation"]),
            make_repo("new/local-data", 88, "2026-03-08T00:00:00Z", "fixtures for offline apps", topics=["dataset"]),
        ]
        report = HeuristicGitInversionAnalyzer().analyze("local first", repos)
        self.assertTrue(report.missing)
        self.assertTrue(report.undervalued)

    def test_sdr_fixture(self) -> None:
        repos = [
            make_repo("archive/sdr-kit", 15000, "2021-09-01T00:00:00Z", "classic SDR toolkit", topics=["sdr"], archived=True),
            make_repo("active/rf-lab", 240, "2026-03-05T00:00:00Z", "RF server for SDR workflows", topics=["sdr", "server"]),
            make_repo("active/sigid-db", 190, "2026-02-28T00:00:00Z", "signal labels and captures", topics=["dataset", "rf"]),
        ]
        report = HeuristicGitInversionAnalyzer().analyze("sdr", repos)
        self.assertTrue(report.overhyped)
        self.assertTrue(report.undervalued)


if __name__ == "__main__":
    unittest.main()
