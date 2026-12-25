"""Paper and web sources, against small copies of what each service really sends. No network."""

import json

import httpx
import pytest

from relationship_explorer.sources import Sources


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "key")
    monkeypatch.setenv("BRAVE_API_KEY", "key")


def work(title, doi="10.1/a", abstract="Women preferred six.", type="article", journal=True, retracted=False, year=2015):
    index = {}
    for i, word in enumerate(abstract.split()):
        index.setdefault(word, []).append(i)
    return {"title": title, "doi": doi and f"https://doi.org/{doi}", "publication_year": year, "type": type,
            "is_retracted": retracted, "abstract_inverted_index": index or None, "id": "https://openalex.org/W1",
            "primary_location": {"landing_page_url": "https://example.org/w1",
                                 "source": {"type": "journal"} if journal else None}}


class Web:
    """Stands in for the internet: canned replies by the start of the address. Anything else is a 404."""

    def __init__(self, keyword=(), meaning=(), **replies):
        self.keyword, self.meaning, self.replies, self.asked = keyword, meaning, replies.pop("pages", {}), []
        self.epmc, self.s2, self.brave = (replies.get(k) or [] for k in ("epmc", "s2", "brave"))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.asked.append(url)
        if url.startswith("https://api.openalex.org/works"):
            works = self.meaning if "search.semantic" in request.url.params else self.keyword
            return works if isinstance(works, httpx.Response) else httpx.Response(200, json={"results": list(works)})
        if url.startswith("https://www.ebi.ac.uk/europepmc/webservices/rest/search"):
            return httpx.Response(200, json={"resultList": {"result": self.epmc}})
        if url.startswith("https://api.semanticscholar.org"):
            wanted = json.loads(request.content)["ids"]
            found = {r["doi"]: r for r in self.s2}
            return httpx.Response(200, json=[found.get(i.removeprefix("DOI:")) for i in wanted])
        if url.startswith("https://api.search.brave.com"):
            return httpx.Response(200, json={"web": {"results": self.brave}})
        reply = self.replies.get(url, httpx.Response(404))
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, html=reply)


def sources(web: Web) -> Sources:
    return Sources(httpx.Client(transport=httpx.MockTransport(web), follow_redirects=True))


def test_papers_merges_both_searches_and_drops_repeats():
    web = Web(keyword=[work("Women's Preferences for Penis Size", "10.1/A"),
                       work("(041) Women’s preferences for penis size.", "10.6084/m9", type="dataset")],
              meaning=[work("The same paper under another title", "10.1/a")])
    [paper] = sources(web).papers("size")
    assert (paper.title, paper.level, paper.kind) == ("Women's Preferences for Penis Size", 1, "peer-reviewed paper")
    assert paper.text == "Women preferred six." and paper.url == "https://doi.org/10.1/a" and not paper.full_text


def test_results_of_the_two_searches_alternate():
    web = Web(keyword=[work("A", "10.1/a"), work("B", "10.1/b")], meaning=[work("C", "10.1/c")])
    assert [p.title for p in sources(web).papers("q")] == ["A", "C", "B"]


def test_retracted_papers_are_left_out():
    assert sources(Web(keyword=[work("Bad", retracted=True)])).papers("q") == []


def test_a_missing_abstract_comes_from_europe_pmc_then_semantic_scholar():
    web = Web(keyword=[work("A", "10.1/a", ""), work("B", "10.1/b", ""), work("C", "10.1/c", "")],
              epmc=[{"doi": "10.1/A", "abstractText": "<h4>Results</h4>31% did.", "pmcid": "PMC1", "isOpenAccess": "Y"}],
              s2=[{"doi": "10.1/b", "abstract": "42% did."}])
    a, b = sources(web).papers("q")
    assert (a.title, a.text, a.pmcid) == ("A", "Results 31% did.", "PMC1")
    assert (b.title, b.text, b.pmcid) == ("B", "42% did.", None)


def test_a_paper_that_is_not_open_access_has_no_full_text_id():
    web = Web(keyword=[work("A")], epmc=[{"doi": "10.1/a", "pmcid": "PMC1", "isOpenAccess": "N"}])
    assert sources(web).papers("q")[0].pmcid is None


@pytest.mark.parametrize("type, journal, level, kind", [
    ("article", True, 1, "peer-reviewed paper"), ("review", True, 1, "peer-reviewed paper"),
    ("article", False, 2, "paper outside a journal"), ("preprint", False, 2, "preprint"),
    ("dissertation", False, 2, "dissertation"), ("conference-abstract", True, 2, "conference abstract")])
def test_levels(type, journal, level, kind):
    [paper] = sources(Web(keyword=[work("A", type=type, journal=journal)])).papers("q")
    assert (paper.level, paper.kind) == (level, kind)


def test_a_search_that_is_down_is_skipped():
    s = sources(Web(keyword=[work("A")], meaning=httpx.Response(429, json={"error": "Rate limit exceeded"})))
    assert [p.title for p in s.papers("q")] == ["A"]
    assert s.failed == ["OpenAlex meaning search"]


def test_a_service_that_cannot_be_reached_is_skipped():
    def broken(request):
        raise httpx.ConnectError("down")
    s = Sources(httpx.Client(transport=httpx.MockTransport(broken)))
    assert s.papers("q") == [] and sorted(s.failed) == ["OpenAlex", "OpenAlex meaning search"]
