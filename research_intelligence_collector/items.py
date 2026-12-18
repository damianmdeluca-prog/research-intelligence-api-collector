# Define here the models for your scraped items
#
# See documentation in:
# https://docs.scrapy.org/en/latest/topics/items.html

import scrapy


class WorkItem(scrapy.Item):
    doi = scrapy.Field()
    title = scrapy.Field()
    publication_date = scrapy.Field()
    publication_year = scrapy.Field()
    publication_type = scrapy.Field()
    publisher = scrapy.Field()
    venue = scrapy.Field()
    reference_url = scrapy.Field()
    language = scrapy.Field()


class AuthorItem(scrapy.Item):
    name = scrapy.Field()
    orcid = scrapy.Field()
    order = scrapy.Field()


class WorkAuthorItem(scrapy.Item):
    doi = scrapy.Field()
    author_name = scrapy.Field()
    author_orcid = scrapy.Field()
    author_order = scrapy.Field()


class SourceRecordItem(scrapy.Item):
    source = scrapy.Field()
    source_record_id = scrapy.Field()
    doi = scrapy.Field()
    retrieved_at = scrapy.Field()
    raw_metadata = scrapy.Field()