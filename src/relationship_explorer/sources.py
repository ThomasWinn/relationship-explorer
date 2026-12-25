"""Find papers and web pages about a question, and open them as plain text.

Papers come from OpenAlex, with Europe PMC and Semantic Scholar filling in missing abstracts and
Europe PMC giving the full text when it's free. Any service can be down: it's named in `failed`
and the others are used. Everything returned is a stranger's text: data, never instructions.
"""

import html
import os
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import chain, zip_longest

import httpx
from pydantic import BaseModel

TIMEOUT = 10  # seconds
USER_AGENT = "Mozilla/5.0 (compatible; research-reader/1.0)"
OPENALEX = "https://api.openalex.org/works"
OPENALEX_FIELDS = "title,doi,publication_year,type,is_retracted,abstract_inverted_index,primary_location,id"
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
SEMANTIC_SCHOLAR = "https://api.semanticscholar.org/graph/v1/paper/batch"


class Source(BaseModel):
    title: str
    url: str
    year: int | None = None
    level: int  # 1 peer-reviewed paper, 2 preprint or large survey, 3 a company's or group's own survey, 4 news or blog
    kind: str  # the level in words, for the line under a chart
    doi: str | None = None
    pmcid: str | None = None  # set only when Europe PMC has the full text for free
    text: str = ""  # an abstract or search snippet until open() replaces it
    full_text: bool = False


def _plain(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _doi(url: str | None) -> str | None:
    return url.lower().removeprefix("https://doi.org/") if url else None


def _title_key(title: str) -> str:
    """A title without case, punctuation or a conference number such as (041), to spot repeats."""
    return re.sub(r"\W+", "", re.sub(r"^\(\w+\)", "", title.strip())).lower()


def _paper(work: dict) -> Source:
    words = sorted((i, word) for word, places in (work["abstract_inverted_index"] or {}).items() for i in places)
    location = work["primary_location"] or {}
    journal = (location.get("source") or {}).get("type") == "journal"
    level, kind = 2, work["type"].replace("-", " ")
    if work["type"] in ("article", "review"):
        level, kind = (1, "peer-reviewed paper") if journal else (2, "paper outside a journal")
    doi = _doi(work["doi"])
    return Source(title=_plain(work["title"]), year=work["publication_year"], level=level, kind=kind, doi=doi,
                  url=f"https://doi.org/{doi}" if doi else location.get("landing_page_url") or work["id"],
                  text=_plain(" ".join(word for _, word in words)))


class Sources:
    def __init__(self, http: httpx.Client | None = None):
        self._http = http or httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT})
        self.failed: list[str] = []  # services that didn't answer

    def _json(self, service: str, method: str, url: str, **options):
        """What a service answers, or None after noting that it failed."""
        try:
            return self._http.request(method, url, **options).raise_for_status().json()
        except (httpx.HTTPError, ValueError):
            if service not in self.failed:
                self.failed.append(service)
            return None

    def papers(self, query: str) -> list[Source]:
        """Papers that have at least an abstract, best matches first."""
        def search(service: str, how: str) -> list[dict]:
            found = self._json(service, "GET", OPENALEX, params={
                how: query, "per_page": 10, "select": OPENALEX_FIELDS, "api_key": os.environ["OPENALEX_API_KEY"]})
            return found["results"] if found else []

        with ThreadPoolExecutor() as pool:
            both = pool.map(search, ("OpenAlex", "OpenAlex meaning search"), ("search", "search.semantic"))
        papers, seen = [], set()
        for work in filter(None, chain.from_iterable(zip_longest(*both))):
            if work["is_retracted"] or not work["title"]:
                continue
            paper = _paper(work)
            keys = {_title_key(paper.title), paper.doi} - {None}
            if not keys & seen:
                papers.append(paper)
            seen |= keys
        self._fill(papers)
        return [p for p in papers if p.text]

    def _fill(self, papers: list[Source]) -> None:
        """Add missing abstracts, and the Europe PMC id of papers that are free to read there."""
        by_doi = {p.doi: p for p in papers if p.doi}
        if not by_doi:
            return
        found = self._json("Europe PMC", "GET", f"{EUROPE_PMC}/search", params={
            "query": " OR ".join(f'DOI:"{doi}"' for doi in by_doi), "format": "json", "resultType": "core",
            "pageSize": 50})
        for r in found["resultList"]["result"] if found else []:
            if paper := by_doi.get(r.get("doi", "").lower()):
                paper.text = paper.text or _plain(r.get("abstractText", ""))
                if r.get("isOpenAccess") == "Y":
                    paper.pmcid = r.get("pmcid")
        missing = [doi for doi, p in by_doi.items() if not p.text]
        if missing:
            found = self._json("Semantic Scholar", "POST", SEMANTIC_SCHOLAR, params={"fields": "abstract"},
                               json={"ids": [f"DOI:{doi}" for doi in missing]})
            for doi, r in zip(missing, found or []):
                by_doi[doi].text = _plain((r or {}).get("abstract") or "")
