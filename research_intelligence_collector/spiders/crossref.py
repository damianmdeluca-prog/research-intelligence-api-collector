import json
from datetime import datetime, timezone
import scrapy
import html
from research_intelligence_collector.config_loader import load_config
from research_intelligence_collector.items import SourceRecordItem, WorkAuthorItem, WorkItem


class CrossrefSpider(scrapy.Spider):
    name = "crossref"
    allowed_domains = ["api.crossref.org"]
    base_url = "https://api.crossref.org/works"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config = load_config()
        self.mailto = self.config["crossref"]["mailto"]
        self.max_results = int(self.config["search"]["max_results_per_query"])
        self.terms_file = self.config["search"]["terms_file"]

    async def start(self):
        with open(self.terms_file, "r", encoding="utf-8") as f:
            terms = [line.strip() for line in f if line.strip()]
        for term in terms:
            url = (
                f"{self.base_url}?query={term}"
                f"&rows={self.max_results}"
                f"&filter=type:journal-article,type:proceedings-article"
                f"&mailto={self.mailto}"
            )
            yield scrapy.Request(
                url, callback=self.parse, errback=self.errback, meta={"term": term}
            ) 

    def parse(self, response):
        data = json.loads(response.text)
        items = data.get("message", {}).get("items", [])
        retrieved_at = datetime.now(timezone.utc).isoformat()
        for work in items:
            doi = work.get("DOI")
            if not doi:
                continue
            doi = doi.strip().lower()
            work_type = work.get("type")
            if work_type == "journal-article":
                publication_type = "journal-article"
            elif work_type == "proceedings-article":
                publication_type = "proceedings-article"
            else:
                continue
            title = [html.unescape(t) for t in (work.get("title") or [])]
            container = [html.unescape(c) for c in (work.get("container-title") or [])]
            issued = work.get("issued", {}).get("date-parts") or [[None]]
            work_item = WorkItem(
                doi=doi,
                title=title[0] if title else None,
                publication_date=self._format_date(issued[0]),
                publication_year=issued[0][0] if issued and issued[0] else None,
                publication_type=publication_type,
                publisher=work.get("publisher"),
                venue=container[0] if container else None,
                language=work.get("language"),
            )
            yield work_item
            source_item = SourceRecordItem(
                source="crossref",
                source_record_id=doi,
                doi=doi,
                retrieved_at=retrieved_at,
                raw_metadata=work,
            )
            yield source_item
            for idx, author in enumerate(work.get("author", []), start=1):
                name = " ".join(
                    part for part in [author.get("given"), author.get("family")] if part
                ) or None
                yield WorkAuthorItem(
                    doi=doi,
                    author_name=name,
                    author_orcid=author.get("ORCID"),
                    author_order=idx,
                )

    def _format_date(self, date_parts):
        if not date_parts or date_parts[0] is None:
            return None
        parts = [str(p) for p in date_parts if p is not None]
        if len(parts) == 1:
            return f"{int(parts[0]):04d}"
        if len(parts) == 2:
            return f"{int(parts[0]):04d}-{int(parts[1]):02d}"
        return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"

    def errback(self, failure):
        term = failure.request.meta.get("term")
        self.logger.error(f"Search failed for term '{term}': {failure.value!r}")
