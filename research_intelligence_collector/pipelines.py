import json
import pandas as pd
import psycopg2
from research_intelligence_collector.config_loader import load_config
from research_intelligence_collector.items import SourceRecordItem, WorkAuthorItem, WorkItem
from pathlib import Path
from datetime import datetime, timezone


class PostgresPipeline:
    def __init__(self):
        self.config = load_config()
        self.conn = None
        self.cur = None
        self.run_id = None
        self.items_count = 0

    def open_spider(self, spider):
        pg = self.config["postgres"]
        self.conn = psycopg2.connect(
            host=pg["host"],
            port=pg["port"],
            dbname=pg["dbname"],
            user=pg["user"],
            password=pg["password"],
        )
        self.cur = self.conn.cursor()
        self._create_tables()
        self.run_id = self._start_run(spider.name)

    def _create_tables(self):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS works (
                doi TEXT PRIMARY KEY,
                title TEXT,
                publication_date TEXT,
                publication_year INTEGER,
                publication_type TEXT,
                publisher TEXT,
                venue TEXT,
                reference_url TEXT,
                language TEXT
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS authors (
                id SERIAL PRIMARY KEY,
                name TEXT,
                orcid TEXT,
                UNIQUE (name, orcid)
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS work_authors (
                doi TEXT REFERENCES works(doi),
                author_id INTEGER REFERENCES authors(id),
                author_order INTEGER,
                UNIQUE (doi, author_id, author_order)
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS source_records (
                id SERIAL PRIMARY KEY,
                source TEXT,
                source_record_id TEXT,
                doi TEXT REFERENCES works(doi),
                retrieved_at TEXT,
                raw_metadata JSONB,
                UNIQUE (source, source_record_id)
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS extraction_runs (
                id SERIAL PRIMARY KEY,
                source TEXT,
                started_at TEXT,
                finished_at TEXT,
                items_count INTEGER
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS detected_changes (
                id SERIAL PRIMARY KEY,
                doi TEXT REFERENCES works(doi),
                field_name TEXT,
                old_value TEXT,
                new_value TEXT,
                detected_at TEXT
            )
        """)
        self.conn.commit()

    def _start_run(self, source):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute(
            """
            INSERT INTO extraction_runs (source, started_at, finished_at, items_count)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (source, datetime.now(timezone.utc).isoformat(), None, 0),
        )
        inserted = self.cur.fetchone()
        assert inserted is not None
        run_id = inserted[0]
        self.conn.commit()
        return run_id

    def process_item(self, item, spider):
        if isinstance(item, WorkItem):
            self._process_work(item)
        elif isinstance(item, SourceRecordItem):
            self._process_source_record(item)
        elif isinstance(item, WorkAuthorItem):
            self._process_work_author(item)
        self.items_count += 1
        return item

    def _process_work(self, item):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute(
            "SELECT doi, title, publication_date, publication_year, "
            "publication_type, publisher, venue, language FROM works WHERE doi = %s",
            (item["doi"],),
        )
        row = self.cur.fetchone()
        if row is None:
            self.cur.execute(
                """
                INSERT INTO works (
                    doi, title, publication_date, publication_year,
                    publication_type, publisher, venue, reference_url, language
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    item["doi"], item.get("title"), item.get("publication_date"),
                    item.get("publication_year"), item.get("publication_type"),
                    item.get("publisher"), item.get("venue"),
                    f"https://doi.org/{item['doi']}", item.get("language"),
                ),
            )
            self.conn.commit()
            return
        columns = [
            "title", "publication_date", "publication_year",
            "publication_type", "publisher", "venue", "language",
        ]
        changed = {}
        for idx, col in enumerate(columns, start=1):
            old_value = row[idx]
            new_value = item.get(col)
            if new_value is None:
                continue
            if col == "publication_type" and new_value == "":
                continue
            if str(old_value) != str(new_value):
                self.cur.execute(
                    """
                    INSERT INTO detected_changes (doi, field_name, old_value, new_value, detected_at)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        item["doi"], col, str(old_value) if old_value is not None else None,
                        str(new_value), datetime.now(timezone.utc).isoformat(),
                    ),
                )
                changed[col] = new_value
        if changed:
            set_clause = ", ".join(f"{col} = %s" for col in changed)
            values = list(changed.values()) + [item["doi"]]
            self.cur.execute(f"UPDATE works SET {set_clause} WHERE doi = %s", values)
        self.conn.commit()

    def _process_source_record(self, item):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute(
            """
            INSERT INTO source_records (
                source, source_record_id, doi, retrieved_at, raw_metadata
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (source, source_record_id) DO NOTHING
            """,
            (
                item["source"],
                item["source_record_id"],
                item["doi"],
                item["retrieved_at"],
                json.dumps(item["raw_metadata"]),
            ),
        )
        self.conn.commit()

    def _process_work_author(self, item):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute(
            "SELECT id FROM authors WHERE name = %s AND orcid IS NOT DISTINCT FROM %s",
            (item["author_name"], item["author_orcid"]),
        )
        row = self.cur.fetchone()
        if row is None:
            self.cur.execute(
                "INSERT INTO authors (name, orcid) VALUES (%s, %s) RETURNING id",
                (item["author_name"], item["author_orcid"]),
            )
            inserted = self.cur.fetchone()
            assert inserted is not None
            author_id = inserted[0]
        else:
            author_id = row[0]
        self.cur.execute(
            """
            INSERT INTO work_authors (doi, author_id, author_order)
            VALUES (%s, %s, %s)
            ON CONFLICT (doi, author_id, author_order) DO NOTHING
            """,
            (item["doi"], author_id, item["author_order"]),
        )
        self.conn.commit()

    def close_spider(self, spider):
        assert self.cur is not None
        assert self.conn is not None
        self.cur.execute(
            "UPDATE extraction_runs SET finished_at = %s, items_count = %s WHERE id = %s",
            (datetime.now(timezone.utc).isoformat(), self.items_count, self.run_id),
        )
        self.conn.commit()
        self._export_csv("works", "works.csv")
        self._export_csv("authors", "authors.csv")
        self._export_csv("work_authors", "work_authors.csv")
        self._export_csv("source_records", "source_records.csv")
        self._export_csv("detected_changes", "detected_changes.csv")
        self.cur.close()
        self.conn.close()

    def _export_csv(self, table, filename):
        df = pd.read_sql_query(f"SELECT * FROM {table}", self.conn)
        if "publication_year" in df.columns:
            df["publication_year"] = df["publication_year"].astype("Int64")
        for col in df.columns:
            df[col] = df[col].apply(
                lambda x: json.dumps(x) if isinstance(x, (dict, list)) else x
            )
        output_dir = Path(__file__).resolve().parent.parent / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_dir / filename, index=False, encoding="utf-8")