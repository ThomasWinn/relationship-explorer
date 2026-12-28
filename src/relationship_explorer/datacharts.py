"""Charts from raw data for a question: from the datasets we have, or from one the scout goes out and finds.

    uv run python -m relationship_explorer.datacharts "Do people marry later now?"
"""

import sys

from relationship_explorer.charts import Chart
from relationship_explorer.library import Library
from relationship_explorer.plots import data_charts
from relationship_explorer.scout import scout


def charts_for(question: str, library: Library | None = None, find=scout, draw=data_charts) -> tuple[list[Chart], str, float]:
    """Up to 5 charts from what we have and 5 from what the scout found, how they were found, and the cost. A new dataset is saved, so the next question finds it at home."""
    library = library or Library()
    charts, answered, spent = draw(question, library)
    if answered:
        return charts, "Answered from saved datasets.", spent
    scouted, cost = find(question, library)
    spent += cost
    new, fits = [], False
    if scouted.saved:
        new, fits, cost = draw(question, library, only=scouted.saved)
        spent += cost
    said = "A new dataset answers it." if fits else "No dataset answers it directly, so these are about nearby things." if new or charts else (
        "No dataset is about this.")
    return new + charts, " ".join(filter(None, [said, scouted.note])), spent


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    found, how, dollars = charts_for(sys.argv[1])
    for chart in found:
        print(f"- {chart.title} | {chart.subtitle}\n    {chart.note}\n    {chart.source} {chart.url}")
    print(f"{len(found)} charts, ${dollars:.4f}. {how}")
