# dating-preference-explorer

## Setup

```bash
uv sync
cp .env.example .env   # then fill in the keys
```

Then collect the data and build the database; see
[data/README.md](data/README.md) for the scripts in order, what each keeps and
what it costs. Downloaded and generated data stay out of git.

Sources so far: Reddit posts from the Webis-TLDR-17 corpus (2006 to 2016) and
the Arctic Shift archive (2017 on), YouTube comments on street-interview,
dating and reaction videos, and Bluesky posts (2023 on). Video transcripts from
Gemini are kept private.

## Data credits

Reddit posts come from Webis-TLDR-17 (Syed, Völske, Potthast and Stein, 2017),
[doi:10.5281/zenodo.1043504](https://doi.org/10.5281/zenodo.1043504), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Reddit posts from 2017 on come from [Project Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift)
by Arthur Heitmann.
