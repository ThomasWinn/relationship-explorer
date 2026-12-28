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


def test_less_than_and_greater_than_signs_survive():
    text = "It fell (p < .05) and 31% said yes (n > 40)."
    assert sources(Web(keyword=[work("A", abstract=text)])).papers("q")[0].text == text


# The web, and opening what was found

PMC_XML = """<article><front><article-meta><abstract><p>Short.</p></abstract></article-meta></front><body><sec>
<title>Results</title><p>Women chose 6.4<sup>12</sup> inches.</p><table-wrap><caption><p>Table 1. Ages</p></caption>
<table><tr><th>Variable</th><th>M</th><th>SD</th></tr><tr><td>Age</td><td><bold>24.7</bold></td><td>10.5</td></tr>
</table></table-wrap></sec></body><back><ref-list><ref>Cited work, 99%.</ref></ref-list></back></article>"""
FULL_TEXT = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML"
FREE = [{"doi": "10.1/a", "pmcid": "PMC1", "isOpenAccess": "Y"}]


def test_open_reads_free_full_text_and_its_tables():
    s = sources(Web(keyword=[work("A")], epmc=FREE, pages={FULL_TEXT: httpx.Response(200, text=PMC_XML)}))
    opened = s.open(s.papers("q")[0])
    assert opened.full_text and "Women chose 6.4 12 inches." in opened.text  # a footnote mark never joins a number
    assert "Table 1. Ages" in opened.text and "Age | 24.7 | 10.5" in opened.text
    assert "Women preferred six." in opened.text and "Cited work" not in opened.text


def test_open_falls_back_to_the_abstract():
    s = sources(Web(keyword=[work("A")], epmc=FREE))
    opened = s.open(s.papers("q")[0])
    assert not opened.full_text and opened.text == "Women preferred six."


NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=1"


@pytest.mark.parametrize("ncbi, europe, full, failed", [
    (httpx.Response(200, text=PMC_XML), httpx.Response(500), True, []),
    (httpx.Response(429), httpx.Response(200, text=PMC_XML), True, []),
    (httpx.Response(200, text="<article/>"), httpx.Response(404), False, []),  # neither has it
    (httpx.Response(500), httpx.Response(500), False, ["PubMed Central"])])
def test_full_text_has_a_backup(ncbi, europe, full, failed):
    s = sources(Web(keyword=[work("A")], epmc=FREE, pages={NCBI: ncbi, FULL_TEXT: europe}))
    assert s.open(s.papers("q")[0]).full_text == full and s.failed == failed


def result(url, title="A page", text="A snippet."):
    return {"url": url, "title": title, "description": text, "page_age": "2024-02-05T00:00:00"}


def open_page(page, url="https://blog.example.com/x", **web):
    s = sources(Web(brave=[result(url)], pages={url: page}, **web))
    return s.open(s.web("q")[0])


def test_open_reads_a_page_without_scripts_or_menus():
    opened = open_page("<title>T</title><nav>Menu 5%</nav><script>var a = '9%'</script><h1>Sleep</h1><p>About "
                       "<b>31%</b> sleep apart &amp; like it.</p><table><tr><td>Men</td><td>45%</td></tr></table>"
                       "<footer>Contact</footer>")
    assert opened.full_text and opened.year == 2024
    assert opened.text.splitlines() == ["Sleep", "About 31% sleep apart & like it.", "Men | 45%"]


@pytest.mark.parametrize("page", [
    httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}),
    httpx.Response(200, html="<p>" + "a" * 2_100_000), httpx.Response(403), httpx.Response(200, html="<p></p>")])
def test_a_pdf_a_huge_page_a_blocked_page_and_an_empty_page_are_skipped(page):
    assert open_page(page) is None


@pytest.mark.parametrize("url, asked", [
    ("https://pmc.ncbi.nlm.nih.gov/articles/PMC123/", "pmcid:PMC123"),
    ("https://pubmed.ncbi.nlm.nih.gov/25487360/", "pmid:25487360"),
    ("https://www.nature.com/articles/s41598-025-12607-1.pdf", "doi:10.1038/s41598-025-12607-1"),
    ("https://journals.example.org/doi/full/10.1177/00221465?download=true", "doi:10.1177/00221465")])
def test_a_web_result_that_is_a_paper_becomes_one(url, asked):
    web = Web(brave=[result(url)])
    web.replies = {}
    def reply(request):
        if request.url.path == f"/works/{asked}":
            return httpx.Response(200, json=work("The paper"))
        return web(request)
    [paper] = Sources(httpx.Client(transport=httpx.MockTransport(reply))).web("q")
    assert (paper.title, paper.level) == ("The paper", 1)


@pytest.mark.parametrize("links, study", [
    (["https://doi.org/10.1/a", "https://doi.org/10.1/A", "https://example.com"], "doi:10.1/a"),
    (["https://doi.org/10.1/a", "https://doi.org/10.2/b"], None),
    (["https://pubmed.ncbi.nlm.nih.gov/123/"], "pmid:123"), ([], None)])
def test_a_page_that_links_one_study_remembers_it(links, study):
    page = "<p>A new study.</p>" + "".join(f'<a href="{u}">x</a>' for u in links)
    assert open_page(page).study == study


@pytest.mark.parametrize("url, level, kind", [
    ("https://www.pewresearch.org/x", 2, "large survey"), ("https://www.cdc.gov/x", 2, "large survey"),
    ("https://notpewresearch.org/x", 4, "news or blog"), ("https://blog.example.com/x", 4, "news or blog")])
def test_web_levels(url, level, kind):
    [page] = sources(Web(brave=[result(url)])).web("q")
    assert (page.level, page.kind, page.text) == (level, kind, "A snippet.")


def test_a_year_in_the_address_beats_the_date_the_search_gives():
    pages = sources(Web(brave=[result("https://news.example.edu/story/2003/10/x"), result("https://a.example/20031")])).web("q")
    assert [p.year for p in pages] == [2003, 2024]


def test_sites_of_unsourced_numbers_and_plain_http_are_left_out():
    urls = ["https://worldmetrics.org/x", "https://www.quora.com/x", "http://example.com/x"]
    assert sources(Web(brave=[result(u) for u in urls])).web("q") == []


def test_a_researchers_words_go_only_to_the_word_search():
    web = Web(keyword=[work("A")])
    sources(web).papers("Do couples sleep apart?", "sleep separately")
    asked = [url for url in web.asked if "openalex" in url]
    assert sum("sleep+separately" in url or "sleep%20separately" in url for url in asked) == 1 and len(asked) == 2
