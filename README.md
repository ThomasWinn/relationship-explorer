# dating-preference-explorer

## Setup

```bash
pip install -r requirements.txt
python scripts/fetch_webis_tldr.py
```

The second command downloads the Webis-TLDR-17 Reddit corpus (a 3.1 GB zip from
Zenodo) and keeps only dating and relationship subreddits, writing
`data/processed/webis_dating.parquet`. Downloaded and generated data stay out of
git. See [data/README.md](data/README.md) for the fields, options and the
dataset's CC BY 4.0 attribution.

## Data credits

Reddit posts come from Webis-TLDR-17 (Syed, Völske, Potthast and Stein, 2017),
[doi:10.5281/zenodo.1043504](https://doi.org/10.5281/zenodo.1043504), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
