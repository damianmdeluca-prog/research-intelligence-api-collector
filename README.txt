# Research Intelligence & DOI Metadata Collector

Python application that searches academic publications in Crossref and OpenAlex, collects their metadata, identifies duplicate publications, unifies the information by DOI and stores it in PostgreSQL. It generates five CSV files in `output/` with the accumulated data.

## Sources

- **Crossref**: public REST API (`https://api.crossref.org`). Requires an email address for the "polite" pool. Documentation: https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- **OpenAlex**: public REST API (`https://api.openalex.org`). Recommends a free API key. Documentation: https://docs.openalex.org/

No full articles, PDFs or abstracts are downloaded.

## What it collects

Only journal articles and conference papers, with a valid DOI. Books, book chapters, preprints, dissertations and reports are excluded.

## Installation

1. Clone the repository.
2. Create a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

On Windows, activate with `.venv\Scripts\activate`.

3. Install the project dependencies:

```bash
pip install -r requirements.txt
```

4. Create the database in PostgreSQL:

```sql
CREATE DATABASE research_intelligence;
```

Tables are created automatically by the pipeline on startup.

## Configuration

`config.yaml` in the project root ships with placeholder values (`TU_...`) so no credentials are published. Replace them with your real values before running:

```yaml
crossref:
  mailto: "your_email@example.com"
openalex:
  api_key: "your_openalex_api_key"
postgres:
  host: "localhost"
  port: "5432"
  dbname: "research_intelligence"
  user: "your_user"
  password: "your_password"
search:
  max_results_per_query: 15
  terms_file: "input/search_terms.txt"
```

The spiders will not start while any `TU_` placeholder remains.

Do not share raw Scrapy logs publicly: when a request fails, Scrapy may log the full request URL, which includes your OpenAlex API key and Crossref email. The spiders catch failed requests and log only the search term and the error type.

Search terms go in `input/search_terms.txt`, one per line. Default:

```
web scraping
web data extraction
data integration
```

## Usage

Run both spiders:

```bash
scrapy crawl crossref
scrapy crawl openalex
```

Each run performs three searches (one per term), with up to 15 results each, and stores the data in PostgreSQL. At the end, it generates in `output/`:

- `works.csv`
- `authors.csv`
- `work_authors.csv`
- `source_records.csv`
- `detected_changes.csv`

If an individual item fails to store, the pipeline rolls back that item, logs the error and continues with the rest of the run.

The CSV files are regenerated on every run with all data accumulated in the database, not only the records from the latest search.

## Structure

```
research-intelligence-collector/
├── examples/
├── input/
│   └── search_terms.txt
├── output/
├── research_intelligence_collector/
│   ├── spiders/
│   │   ├── crossref.py
│   │   └── openalex.py
│   ├── config_loader.py
│   ├── items.py
│   ├── pipelines.py
│   └── settings.py
├── config.yaml
├── requirements.txt
├── scrapy.cfg
├── .gitignore
└── README.md
```

`examples/` contains sample CSV output from a previous run (`source_records.csv` is truncated to 5 rows).

## Database

The pipeline creates six tables:

- `works`: unified publications, one row per DOI.
- `authors`: authors, with name and ORCID.
- `work_authors`: publication-author relationship, with order of appearance.
- `source_records`: original records from each API, with the full JSON.
- `extraction_runs`: run history.
- `detected_changes`: metadata changes detected between runs.

A publication that does not appear in a later run is not deleted.

## Attribution

This project uses data from Crossref and OpenAlex. Crossref and OpenAlex are independent sources; this project is not affiliated with either of them. Their respective reuse terms are respected.

## License

MIT, Copyright (c) 2026 damianmdeluca-prog.
