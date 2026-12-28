import io

import httpx
import pandas as pd
import pyreadstat
import pytest

from relationship_explorer import scout as S
from relationship_explorer.charts import Chart
from relationship_explorer.datacharts import charts_for
from relationship_explorer.extraction import Call
from relationship_explorer.library import Library
from relationship_explorer.scout import (
    Answer,
    Archives,
    Choice,
    Described,
    Description,
    Scouted,
    Searches,
    Translated,
    read_table,
    scout,
)

SURVEY = "id,sat,cheat,mystery,note\n" + "".join(f"{i},{i % 7 + 1},{i % 2 + 1},{i % 2 + 1},free text {i}\n" for i in range(200))
YEARLY = "entity,code,year,rate\n" + "".join(f"{c},X,{y},{y / 1000}\n" for c in ("US", "UK") for y in range(1960, 2020))


class Web:
    """The three archives, with one dataset each."""

    def __init__(self, survey=SURVEY, size=9000, title="Affairs in marriage"):
        self.survey, self.size, self.title, self.asked = survey, size, title, []
        self.osf = []

    def __call__(self, request):
        url = str(request.url)
        self.asked.append(url)
        if "ourworldindata.org/api" in url:
            return httpx.Response(200, json={"results": [{"title": "Divorce rate", "subtitle": "Per 1,000 people", "slug": "divorces"}]})
        if url.endswith("divorces.csv"):
            return httpx.Response(200, text=YEARLY)
        if url.endswith("metadata.json"):
            return httpx.Response(200, json={"columns": {"rate": {"titleShort": "Divorces", "unit": "per 1,000 people",
                                                                  "citationShort": "UN (2024) – with minor processing"}}})
        if "zenodo.org/api/records?" in url:
            def file(name):
                return {"key": name, "size": self.size, "links": {"self": f"https://zenodo.org/files/{name}"}}
            return httpx.Response(200, json={"hits": {"hits": [{
                "id": 5, "doi": "10.5281/zenodo.5", "title": self.title, "files": [file("data.csv"), file("codebook.txt"), file("a.pdf")],
                "metadata": {"description": "<p>200 married adults.</p>", "publication_date": "2021-03-01", "license": {"id": "cc-by-4.0"}}}]}})
        if url.endswith("data.csv"):
            return httpx.Response(200, content=self.survey if isinstance(self.survey, bytes) else self.survey.encode())
        if "api.osf.io/v2/nodes/?" in url:
            return httpx.Response(200, json={"data": self.osf})
        if "osfstorage/?" in url:
            return httpx.Response(200, json={"data": [
                {"attributes": {"kind": "folder", "name": "Data"}, "links": {}, "relationships": {"files": {"links": {"related": {
                    "href": "https://api.osf.io/v2/nodes/ab1/files/osfstorage/77/"}}}}},
                {"attributes": {"kind": "folder", "name": "Elsewhere"}, "links": {}, "relationships": {"files": {"links": {"related": {
                    "href": "https://evil.org/files"}}}}}]})
        if "osfstorage/77/" in url:
            return httpx.Response(200, json={"data": [{"attributes": {"kind": "file", "name": n, "size": 900}, "links": {
                "download": f"https://osf.io/download/{n}"}} for n in ("data.csv", "codebook.txt", "paper.pdf")]})
        if url.endswith("codebook.txt"):
            return httpx.Response(200, text="cheat: 1 = yes, 2 = no. sat: satisfaction from 1 to 7.")
        return httpx.Response(200, json={"data": {"items": [
            {"name": "locked.tab", "restricted": True, "dataset_persistent_id": "doi:10.9/a", "file_id": "1", "dataset_name": "Locked"}]}})


class Model:
    model = "local"

    def __init__(self, result):
        self.result, self.sent = result, []

    def __call__(self, user):
        self.sent.append(user)
        return Call(result=self.result, stop_reason="end_turn", input_tokens=0, output_tokens=0)


TOLD = Description(who="one married adult", years="2020", language="English", columns=[
    Described(name="sat", label="Satisfaction (1 to 7)", answers=[]),
    Described(name="cheat", label="Had an affair", answers=[Answer(code="1", meaning="yes"), Answer(code="2", meaning="no")]),
    Described(name="mystery", label="Some group", answers=[]), Described(name="made_up", label="Not there", answers=[])])


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path, lambda texts: [[1.0]] * len(texts))


def go(library, web, picks, question="Why do married people have affairs?", describe=None, translate=None):
    archives = Archives(httpx.Client(transport=httpx.MockTransport(web)))
    choose = Model(Choice(picks=picks))
    describe = describe or Model(TOLD)
    return scout(question, library, archives, Model(Searches(searches=["affair"])), choose, describe, translate)[0], choose, describe


def test_a_survey_is_found_explained_and_saved(library):
    result, choose, describe = go(library, Web(), [2])
    assert result.saved == ["affairs-in-marriage"] and "[Zenodo, 2021] Affairs in marriage" in choose.sent[0]
    assert "Locked" not in choose.sent[0]  # needs a sign-in
    card = library.card("affairs-in-marriage")
    assert {c.name: c.answers for c in card.columns} == {"sat": [], "cheat": ["yes", "no"]}  # mystery's codes were never explained
    assert (card.who, card.url, card.license, card.checked) == ("one married adult", "https://doi.org/10.5281/zenodo.5", "cc-by-4.0", False)
    assert card.found_for == "Why do married people have affairs?" and "satisfaction from 1 to 7" in describe.sent[0]
    assert set(library.load(card, ["cheat"])["cheat"]) == {"yes", "no"}


def on_osf(title="Jealousy study"):
    return {"id": "ab1", "attributes": {"title": title, "description": "", "date_created": "2022-01-01T00:00:00"},
            "links": {"html": "https://osf.io/ab1/"}}


def test_an_osf_project_is_only_opened_once_picked(library):
    web = Web()
    web.osf = [on_osf()]
    result, choose, _ = go(library, web, [])
    assert "[OSF, 2022] Jealousy study" in choose.sent[0] and not any("osfstorage" in u for u in web.asked)
    place = next(int(line.split(".")[0]) for line in choose.sent[0].split("\n") if "Jealousy study" in line)
    result, _, describe = go(library, web, [place])
    assert result.saved == ["jealousy-study"] and library.card("jealousy-study").url == "https://osf.io/ab1/"
    assert "satisfaction from 1 to 7" in describe.sent[0] and not any("evil.org" in u for u in web.asked)


def test_when_a_pick_cant_be_used_the_next_one_is_tried(library):
    web = Web(survey="a,b\n1,2\n")
    result, _, _ = go(library, web, [2, 1])
    assert result.saved == ["divorce-rate"] and "too few rows" in result.note


def test_a_qualtrics_export_brings_its_own_labels_and_no_private_details(library):
    head = 'IPAddress,LocationLatitude,Q1\nIP Address,Location Latitude,"How happy are you, from 1 to 9?"\n'
    ids = '"{""ImportId"":""ipAddress""}","{""ImportId"":""lat""}","{""ImportId"":""QID1""}"\n'
    raw = head + ids + "".join(f"1.1.1.1,{i % 40}.5,{i % 9 + 1}\n" for i in range(90))
    frame, labels, _ = read_table("a.csv", raw.encode())
    assert len(frame) == 90 and labels["Q1"] == "How happy are you, from 1 to 9?" and frame["Q1"].astype(float).max() == 9
    raw = raw.replace("Q1", "Q1,Q2", 1).replace('1 to 9?"', '1 to 9?",Age', 1).replace('""QID1""}"', '""QID1""}",x', 1)
    raw = "\n".join(line + f",{20 + i % 30}" if i > 2 else line for i, line in enumerate(raw.strip().split("\n")))
    result, _, _ = go(library, Web(survey=raw), [2])
    assert [c.name for c in library.card(result.saved[0]).columns] == ["Q1", "Q2"]


def test_a_kind_of_person_is_never_a_bare_number(library):
    raw = "sat,g,age,open,id\n" + "".join(f"{i % 4 + 1},{i % 5 + 1},{20 + i % 40},{i % 7 + 1},{i}\n" for i in range(200))
    told = Description(who="one adult", years="2020", language="English", columns=[Described(name=n, label=label, answers=[]) for n, label in (
        ("sat", "Satisfaction (1 to 4)"), ("g", "Gender"), ("age", "Age"), ("open", "I would enjoy my partner having sex with others"), ("id", "Anonymous person identifier"))])
    result, _, _ = go(library, Web(survey=raw), [2], describe=Model(told))
    assert [c.name for c in library.card(result.saved[0]).columns] == ["sat", "age", "open"]


def test_yearly_numbers_need_no_model_to_explain_them(library):
    result, _, describe = go(library, Web(), [1])
    card = library.card(result.saved[0])
    assert card.publisher == "Our World in Data, from UN (2024)" and card.years == "1960 to 2019" and describe.sent == []
    assert [c.label for c in card.columns] == ["Country or region", "Year", "Divorces (per 1,000 people)"]


def test_a_dataset_we_have_is_not_downloaded_again(library):
    go(library, Web(), [2])
    web = Web()
    result, _, _ = go(library, web, [2])
    assert result.saved == ["affairs-in-marriage"] and not any("data.csv" in u for u in web.asked) and len(library.cards()) == 1


@pytest.mark.parametrize("web, why", [
    (Web(size=10**9), "too big"), (Web(survey="a,b\n1,2\n"), "too few rows"), (Web(survey=b"PK\x03\x04broken"), "can't be read")])
def test_a_file_that_cant_be_used_is_named_and_nothing_is_saved(library, web, why):
    result, _, _ = go(library, web, [2])
    assert result.saved == [] and why in result.note and library.cards() == []


def test_nothing_fitting_and_numbers_not_on_the_list(library):
    assert "None of the datasets" in go(library, Web(), [])[0].note and go(library, Web(), [99])[0].saved == []


def test_archives_that_are_down_are_named(library):
    result, _, _ = go(library, lambda request: httpx.Response(503), [1])
    assert result.saved == [] and "Zenodo" in result.note and "Our World in Data" in result.note


def test_datasets_about_minors_are_never_offered_for_a_question_about_sex(library):
    _, choose, _ = go(library, Web(title="Sexual behavior of teenagers"), [], question="How often do couples have sex?")
    assert "teenagers" not in choose.sent[0] and "Divorce rate" in choose.sent[0]
    web = Web()
    assert go(library, web, [1], question="How many 15 year olds have sex?")[0].saved == [] and web.asked == []


def test_labels_inside_a_file_are_used(tmp_path):
    path = tmp_path / "a.sav"
    pyreadstat.write_sav(pd.DataFrame({"q1": [1.0, 2.0] * 40}), path, column_labels=["Ever married"],
                         variable_value_labels={"q1": {1: "yes", 2: "no"}})
    frame, labels, words = read_table("a.sav", path.read_bytes())
    assert len(frame) == 80 and labels == {"q1": "Ever married"} and words["q1"] == {1.0: "yes", 2.0: "no"}


def test_a_label_that_is_only_a_variable_name_explains_nothing(tmp_path):
    path = tmp_path / "a.sav"
    pyreadstat.write_sav(pd.DataFrame({"d1": [1.0, 2.0] * 40, "age": [30.0, 40.0] * 40}), path, column_labels=["Desire_1", "Age"])
    assert read_table("a.sav", path.read_bytes())[1] == {}  # and "Age" is just the column's own name


def test_other_file_kinds():
    assert list(read_table("a.csv", "a;b\n1;2\n".encode("cp1252"))[0].columns) == ["a", "b"]
    book = io.BytesIO()
    with pd.ExcelWriter(book) as w:
        pd.DataFrame({"about": ["x"]}).to_excel(w, sheet_name="Read me", index=False)
        pd.DataFrame({"a": range(60)}).to_excel(w, sheet_name="Data", index=False)
    assert len(read_table("a.xlsx", book.getvalue())[0]) == 60


def test_a_zip_bomb_is_refused(monkeypatch):
    book = io.BytesIO()
    pd.DataFrame({"a": range(60)}).to_excel(book, index=False)
    monkeypatch.setattr(S, "MAX_UNPACKED", 10)
    with pytest.raises(ValueError, match="unpacks"):
        read_table("a.xlsx", book.getvalue())


# Putting it together

def chart(title):
    return Chart(title=title, subtitle="", spec={}, findings=[])


@pytest.mark.parametrize("at_home, away, saved, titles, said", [
    (([chart("home")], True), None, [], ["home"], "saved datasets"),
    (([chart("near")], False), ([chart("new")], True), ["x"], ["new", "near"], "new dataset answers"),
    (([chart("near")], False), ([], False), ["x"], ["near"], "nearby"), (([], False), None, [], [], "No dataset")])
def test_the_scout_only_goes_out_when_home_has_no_answer(at_home, away, saved, titles, said):
    went = []

    def find(question, library):
        went.append(question)
        return Scouted(saved=saved), 0.5

    def draw(question, library, only=None):
        return (*(away if only else at_home), 1.0)

    charts, how, spent = charts_for("q", object(), find, draw)
    assert [c.title for c in charts] == titles and said in how and bool(went) is not at_home[1]
    assert spent == 1.0 + (0.5 if went else 0) + (1.0 if saved else 0)


def spanish(*texts):
    return Model(Translated(texts=list(texts)))


def test_a_dataset_in_another_language_is_put_into_english(library):
    title = "Aventuras"
    told = TOLD.model_copy(update={"language": "Spanish"})
    translate = spanish("Affairs", "Satisfaction (1 to 7)", "Had an affair", "yes, once", "never")
    result, _, _ = go(library, Web(title=title), [2], describe=Model(told), translate=translate)
    card = library.card(result.saved[0])
    assert card.title == "Affairs (translated)" and [c.label for c in card.columns] == ["Satisfaction (1 to 7)", "Had an affair"]
    assert set(library.load(card, ["cheat"])["cheat"]) == set(card.column("cheat").answers) == {"yes, once", "never"}


@pytest.mark.parametrize("texts", [["Affairs"], ["A", "B", "C", "same", "same"], ["A", "B", "", "yes", "no"]])
def test_a_translation_that_loses_something_is_not_used(library, texts):
    told = TOLD.model_copy(update={"language": "Spanish"})
    assert go(library, Web(), [2], describe=Model(told), translate=spanish(*texts))[0].saved == []
