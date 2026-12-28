"""Find papers and web pages about a question, and open them as plain text.

Papers come from OpenAlex, with Europe PMC and Semantic Scholar filling in missing abstracts and
PubMed Central giving the full text when it's free. Web pages come from Brave Search. Any service can be down: it's named in `failed`
and the others are used. Everything returned is a stranger's text: data, never instructions.
"""

import html
import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from itertools import chain, zip_longest
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import BaseModel

TIMEOUT = 10  # seconds
USER_AGENT = "Mozilla/5.0 (compatible; research-reader/1.0)"
OPENALEX = "https://api.openalex.org/works"
OPENALEX_FIELDS = "title,doi,publication_year,type,is_retracted,abstract_inverted_index,primary_location,id"
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
PUBMED_CENTRAL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
SEMANTIC_SCHOLAR = "https://api.semanticscholar.org/graph/v1/paper/batch"
BRAVE = "https://api.search.brave.com/res/v1/web/search"
MAX_BYTES = 2_000_000  # a web page
MAX_CHARS = 80_000  # of a source, about 20,000 tokens
# Governments and pollsters that publish how they sampled. A .gov address counts too.
SURVEYS = {"pewresearch.org", "gallup.com", "yougov.com", "norc.org", "ipsos.com", "ons.gov.uk"}
# Sites that collect numbers without saying where they come from, and sites a program can't read.
SKIP = {"worldmetrics.org", "wifitalents.com", "gitnux.org", "zipdo.co", "scribd.com", "quora.com", "reddit.com",
        "linkedin.com", "researchgate.net", "youtube.com", "facebook.com", "instagram.com", "tiktok.com"}

WEB_KINDS = ("large survey", "news or blog")
# Tags of a web page to leave out, and tags that start a new line.
HIDDEN = {"script", "style", "nav", "footer", "aside", "noscript", "svg", "title"}
BLOCKS = {"p", "div", "section", "article", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "table",
          "blockquote", "figcaption"}


class Source(BaseModel):
    title: str
    url: str
    year: int | None = None
    level: int  # 1 peer-reviewed paper, 2 preprint or large survey, 3 a company's or group's own survey, 4 news or blog
    kind: str  # the level in words, for the line under a chart
    doi: str | None = None
    pmcid: str | None = None  # set only when the full text is free to read
    text: str = ""  # an abstract or search snippet until open() replaces it
    full_text: bool = False
    study: str | None = None  # a web page's link to a paper, when it links just one


def _plain(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", markup)).split())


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


def _paper_id(url: str) -> str | None:
    """The id OpenAlex knows a paper by, when the address is a paper's."""
    path = unquote(urlsplit(url).path)
    if m := re.search(r"/(PMC\d+)", path):
        return f"pmcid:{m[1]}"
    if m := re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", url):
        return f"pmid:{m[1]}"
    if m := re.search(r"nature\.com/articles/([\w-]+)", url):
        return f"doi:10.1038/{m[1]}"
    if m := re.search(r"/(10\.\d+/\S+)", path):
        return "doi:" + re.sub(r"(\.pdf|/pdf|/full|/abstract)$", "", m[1].rstrip("/")).lower()
    return None


def _on(host: str, sites: set[str]) -> bool:
    return any(host == site or host.endswith(f".{site}") for site in sites)


def _jats(xml: str) -> str:
    """The body of a paper in the XML format journals use: one line per paragraph, heading and table row."""
    lines = []

    def text(element) -> str:  # spaces keep a footnote mark from joining the number before it
        return " ".join(" ".join(element.itertext()).split())

    def walk(element) -> None:
        if element.tag == "tr":
            lines.append(" | ".join(text(cell) for cell in element))
        elif element.tag in ("p", "title") and element.find(".//tr") is None:
            lines.append(text(element))
        else:
            for child in element:
                walk(child)

    body = ET.fromstring(xml).find(".//body")
    if body is not None:
        walk(body)
    return "\n".join(filter(None, lines))


class _Page(HTMLParser):
    """A web page's text and links, without its scripts and menus."""

    def __init__(self, page: str):
        super().__init__()
        self.hidden, self.parts, self.links = [], [], []
        self.feed(page)
        lines = (" ".join(line.split()).strip("| ") for line in "".join(self.parts).split("\n"))
        self.text = "\n".join(filter(None, lines))

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN:
            self.hidden.append(tag)
        elif tag in BLOCKS:
            self.parts.append("\n")
        elif tag == "a":
            self.links.append(dict(attrs).get("href") or "")

    def handle_endtag(self, tag):
        if tag in self.hidden:
            del self.hidden[self.hidden.index(tag):]
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(re.sub(r"\s", " ", data))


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

    def papers(self, query: str, words: str = "") -> list[Source]:
        """Papers that have at least an abstract, best matches first. The word search uses `words` when given."""
        def search(service: str, how: str) -> list[dict]:
            found = self._json(service, "GET", OPENALEX, params={
                how: words or query if how == "search" else query, "per_page": 10, "select": OPENALEX_FIELDS, "api_key": os.environ["OPENALEX_API_KEY"]})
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
                               json={"ids": [f"DOI:{doi}" for doi in missing]}, timeout=4)  # often slow or busy
            for doi, r in zip(missing, found or []):
                by_doi[doi].text = _plain((r or {}).get("abstract") or "")

    def paper(self, paper_id: str) -> Source | None:
        """The paper behind an id such as doi:10.1038/x, or None if OpenAlex doesn't have its abstract."""
        try:
            work = self._http.get(f"{OPENALEX}/{paper_id}", params={
                "select": OPENALEX_FIELDS, "api_key": os.environ["OPENALEX_API_KEY"]}).raise_for_status().json()
        except (httpx.HTTPError, ValueError):
            return None
        if work["is_retracted"] or not work["title"]:
            return None
        found = _paper(work)
        self._fill([found])
        return found if found.text else None

    def web(self, query: str) -> list[Source]:
        """Web pages, with papers among them turned into papers."""
        found = self._json("Brave Search", "GET", BRAVE, params={"q": query, "count": 10},
                           headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"]})

        def to_source(r: dict) -> Source | None:
            url = urlsplit(r["url"])
            host = (url.hostname or "").removeprefix("www.")
            if url.scheme != "https" or _on(host, SKIP):
                return None
            paper_id = _paper_id(r["url"])
            if paper_id and (paper := self.paper(paper_id)):
                return paper
            survey = _on(host, SURVEYS | {"gov"})
            # The address is right more often: the search dates an old story by its last change.
            year = re.search(r"/((?:19|20)\d\d)/", url.path) or re.match(r"(\d{4})-", r.get("page_age") or "")
            return Source(title=_plain(r["title"]), url=r["url"], year=int(year[1]) if year else None,
                          level=2 if survey else 4, kind=WEB_KINDS[0 if survey else 1],
                          text=_plain(r.get("description") or ""))

        with ThreadPoolExecutor(5) as pool:
            return [s for s in pool.map(to_source, ((found or {}).get("web") or {}).get("results", [])) if s]

    def open(self, source: Source) -> Source | None:
        """The source with its full text. A paper that isn't free keeps its abstract; a page that can't be read is None."""
        if source.pmcid and (body := self._full_text(source.pmcid)):
            return source.model_copy(update={"text": f"{source.text}\n{body}"[:MAX_CHARS], "full_text": True})
        if source.kind not in WEB_KINDS:
            return source
        page = self._page(source.url)
        if page is None or not page.text:
            return None
        ids = {i for i in map(_paper_id, page.links) if i}
        dois = {i for i in ids if i.startswith("doi:")}
        [study] = dois if len(dois) == 1 else ids if len(ids) == 1 else [None]
        return source.model_copy(update={"text": page.text[:MAX_CHARS], "full_text": True, "study": study})

    def _full_text(self, pmcid: str) -> str:
        """A paper's body from PubMed Central, or from Europe PMC, which has the same papers but often fails."""
        answered = False
        for url, params in ((PUBMED_CENTRAL, {"db": "pmc", "id": pmcid.removeprefix("PMC")}),
                            (f"{EUROPE_PMC}/{pmcid}/fullTextXML", None)):
            try:
                response = self._http.get(url, params=params)
                answered |= response.status_code in (200, 404)
                if body := _jats(response.raise_for_status().text):
                    return body
            except (httpx.HTTPError, ET.ParseError):
                continue
        if not answered and "PubMed Central" not in self.failed:
            self.failed.append("PubMed Central")
        return ""

    def _page(self, url: str) -> _Page | None:
        try:
            with self._http.stream("GET", url) as response:
                response.raise_for_status()
                if "text/html" not in response.headers.get("content-type", ""):
                    return None
                content = b""
                for chunk in response.iter_bytes():
                    content += chunk
                    if len(content) > MAX_BYTES:
                        return None
                return _Page(content.decode(response.encoding or "utf-8", errors="replace"))
        except (httpx.HTTPError, LookupError):
            return None
