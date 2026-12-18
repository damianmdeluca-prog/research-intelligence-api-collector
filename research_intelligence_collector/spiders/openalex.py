import json
from datetime import datetime, timezone
import scrapy
from research_intelligence_collector.config_loader import load_config
from research_intelligence_collector.items import SourceRecordItem, WorkAuthorItem, WorkItem


class OpenAlexSpider(scrapy.Spider):
    name = "openalex"
    allowed_domains = ["api.openalex.org"]
    base_url = "https://api.openalex.org/works"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config = load_config()
        self.api_key = self.config["openalex"]["api_key"]
        self.max_results = int(self.config["search"]["max_results_per_query"])
        self.terms_file = self.config["search"]["terms_file"]

    async def start(self):
        with open(self.terms_file, "r", encoding="utf-8") as f:
            terms = [line.strip() for line in f if line.strip()]
        for term in terms:
            url = (
                f"{self.base_url}?search={term}"
                f"&filter=type:article|conference-paper"
                f"&per_page={self.max_results}"
                f"&api_key={self.api_key}"
            )
            yield scrapy.Request(
                url, callback=self.parse, errback=self.errback, meta={"term": term}
            )

    def parse(self, response):
        data = json.loads(response.text)
        results = data.get("results", [])
        retrieved_at = datetime.now(timezone.utc).isoformat()
        for work in results:
            doi = work.get("doi")
            if not doi:
                continue
            doi = doi.replace("https://doi.org/", "").strip().lower()
            publication_type = self._resolve_type(work)
            if publication_type is None:
                continue
            work_item = WorkItem(
                doi=doi,
                title=work.get("title"),
                publication_date=work.get("publication_date"),
                publication_year=work.get("publication_year"),
                publication_type=publication_type,
                publisher=work.get("primary_location", {}).get("source", {}).get("host_organization_name"),
                venue=work.get("primary_location", {}).get("source", {}).get("display_name"),
                language=work.get("language"),
            )
            yield work_item
            source_item = SourceRecordItem(
                source="openalex",
                source_record_id=work.get("id", "").replace("https://openalex.org/", ""),
                doi=doi,
                retrieved_at=retrieved_at,
                raw_metadata=work,
            )
            yield source_item
            for idx, authorship in enumerate(work.get("authorships", []), start=1):
                author = authorship.get("author", {})
                yield WorkAuthorItem(
                    doi=doi,
                    author_name=author.get("display_name"),
                    author_orcid=author.get("orcid"),
                    author_order=idx,
                )

    def _resolve_type(self, work):
        work_type = work.get("type")
        source_type = (
            work.get("primary_location", {})
            .get("source", {})
            .get("type")
        )
        if work_type == "conference-paper":
            return "proceedings-article"
        if work_type == "article" and source_type == "journal":
            return "journal-article"
        return None

    def errback(self, failure):
        term = failure.request.meta.get("term")
        self.logger.error(f"Search failed for term '{term}': {failure.value!r}")
