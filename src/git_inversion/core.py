from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import warnings

warnings.filterwarnings("ignore", message="urllib3 .* doesn't match a supported version!")

import requests


DEFAULT_MODEL = "hermes3"


@dataclass
class RepoRecord:
    name: str
    html_url: str
    description: str
    stars: int
    forks: int
    topics: list[str]
    archived: bool
    updated_at: str


@dataclass
class InversionReport:
    query: str
    missing: list[str]
    overhyped: list[str]
    undervalued: list[str]
    engine: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def has_findings(self) -> bool:
        return any((self.missing, self.overhyped, self.undervalued))


class GitHubSearchClient:
    def __init__(self, token: str | None = None) -> None:
        self.token = token or os.environ.get("GITHUB_TOKEN")

    def search(self, query: str, per_page: int = 12) -> list[RepoRecord]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "annuluslabs-git-inversion",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        response = requests.get(
            "https://api.github.com/search/repositories",
            headers=headers,
            params={"q": query, "sort": "stars", "order": "desc", "per_page": per_page},
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        return [
            RepoRecord(
                name=item["full_name"],
                html_url=item["html_url"],
                description=item.get("description") or "",
                stars=item["stargazers_count"],
                forks=item["forks_count"],
                topics=item.get("topics", []),
                archived=item.get("archived", False),
                updated_at=item["updated_at"],
            )
            for item in payload.get("items", [])
        ]


def days_since_update(updated_at: str) -> int:
    updated = datetime.strptime(updated_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - updated).days


def build_prompt(query: str, repos: list[RepoRecord]) -> str:
    compact = [
        {
            "name": repo.name,
            "stars": repo.stars,
            "forks": repo.forks,
            "topics": repo.topics,
            "archived": repo.archived,
            "updated_days_ago": days_since_update(repo.updated_at),
            "description": repo.description,
        }
        for repo in repos
    ]
    return "\n".join(
        [
            "You are git-inversion, an ecosystem gap analyst.",
            f"Topic: {query}",
            "Return strict JSON with keys missing, overhyped, undervalued.",
            "Each value must be an array of concise bullets grounded in the repository list.",
            json.dumps(compact, indent=2),
        ]
    )


def parse_report(query: str, raw_text: str, engine: str) -> InversionReport:
    payload = json.loads(raw_text)
    return InversionReport(
        query=query,
        missing=list(payload.get("missing", [])),
        overhyped=list(payload.get("overhyped", [])),
        undervalued=list(payload.get("undervalued", [])),
        engine=engine,
    )


def merge_reports(primary: InversionReport, fallback: InversionReport) -> InversionReport:
    engine = primary.engine if primary.engine == fallback.engine else f"{primary.engine}+{fallback.engine}"
    return InversionReport(
        query=primary.query,
        missing=primary.missing or fallback.missing,
        overhyped=primary.overhyped or fallback.overhyped,
        undervalued=primary.undervalued or fallback.undervalued,
        engine=engine,
    )


class OllamaGitInversionAnalyzer:
    def __init__(self, model: str = DEFAULT_MODEL, host: str = "http://127.0.0.1:11434") -> None:
        self.model = model
        self.host = host.rstrip("/")

    def analyze(self, query: str, repos: list[RepoRecord]) -> InversionReport:
        response = requests.post(
            f"{self.host}/api/generate",
            json={
                "model": self.model,
                "prompt": build_prompt(query, repos),
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2},
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        return parse_report(query, payload.get("response", "{}"), f"ollama:{self.model}")


class HeuristicGitInversionAnalyzer:
    def analyze(self, query: str, repos: list[RepoRecord]) -> InversionReport:
        if not repos:
            return InversionReport(
                query=query,
                missing=[f"No repositories found for {query}; niche may be underbuilt or query needs refinement."],
                overhyped=[],
                undervalued=[],
                engine="heuristic",
            )

        star_values = sorted(repo.stars for repo in repos)
        median = star_values[len(star_values) // 2]
        high_star = star_values[max(0, int(len(star_values) * 0.75) - 1)]

        overhyped = []
        undervalued = []
        topic_blob = " ".join(" ".join(repo.topics).lower() + " " + repo.description.lower() for repo in repos)
        missing = []

        for repo in repos:
            age_days = days_since_update(repo.updated_at)
            if repo.stars >= high_star and (repo.archived or age_days > 365):
                overhyped.append(
                    f"{repo.name}: {repo.stars} stars but stale for {age_days} days{' and archived' if repo.archived else ''}."
                )
            if repo.stars <= median and age_days <= 180 and repo.description:
                undervalued.append(
                    f"{repo.name}: only {repo.stars} stars, updated {age_days} days ago, and still shipping."
                )

        if "benchmark" not in topic_blob and "evaluation" not in topic_blob:
            missing.append(f"{query}: benchmark and evaluation harnesses are underrepresented.")
        if "dataset" not in topic_blob and "data" not in topic_blob:
            missing.append(f"{query}: reusable datasets or fixtures are missing from the visible ecosystem.")
        if "deploy" not in topic_blob and "ops" not in topic_blob and "server" not in topic_blob:
            missing.append(f"{query}: operational tooling looks thin compared to libraries and demos.")

        if not overhyped:
            overhyped.append("No obvious stale high-star leaders stood out in the sampled set.")
        if not undervalued:
            freshest = min(repos, key=lambda repo: days_since_update(repo.updated_at))
            undervalued.append(
                f"{freshest.name}: freshest repo in the sample, worth manual review even without a star discount signal."
            )

        return InversionReport(
            query=query,
            missing=missing,
            overhyped=overhyped,
            undervalued=undervalued,
            engine="heuristic",
        )


def analyze_query(
    query: str,
    per_page: int = 12,
    model: str = DEFAULT_MODEL,
    host: str = "http://127.0.0.1:11434",
    use_heuristic: bool = False,
    repos: list[RepoRecord] | None = None,
) -> InversionReport:
    sampled_repos = repos or GitHubSearchClient().search(query, per_page=per_page)
    heuristic_report = HeuristicGitInversionAnalyzer().analyze(query, sampled_repos)
    if use_heuristic:
        return heuristic_report
    try:
        report = OllamaGitInversionAnalyzer(model=model, host=host).analyze(query, sampled_repos)
        if not report.has_findings():
            return heuristic_report
        return merge_reports(report, heuristic_report)
    except (requests.RequestException, json.JSONDecodeError):
        return heuristic_report
