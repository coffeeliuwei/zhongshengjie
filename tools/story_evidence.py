"""Local evidence index for extracted examples. No network, no Qdrant writes."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def clean(text):
    lines = (line.strip() for line in text.splitlines())
    return " ".join(line for line in lines if line and not re.search(
        r"https?://|www\.|请收藏本站|本书下载|^第[零一二三四五六七八九十百千万\d]+[章卷回节]", line, re.I))


def build(source, target):
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("需要 technique_all.json 数组")
    with target.open("xb"):
        pass
    with closing(sqlite3.connect(target)) as db, db:
        db.execute("CREATE TABLE evidence(book TEXT, rownum INTEGER, seq INTEGER, name TEXT, body TEXT, UNIQUE(book,body))")
        raw = 0
        for i, row in enumerate(data, 1):
            book = row.get("_novel_id") or next(iter(row.get("source_novels") or []), "")
            samples = row.get("examples") or []
            if not book or not isinstance(samples, list):
                continue
            for j, text in enumerate(samples, 1):
                raw += 1
                body = clean(text) if isinstance(text, str) else ""
                if len(body) >= 50:
                    db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?)",
                               (book, i, j, row.get("technique_name"), body))
        print("记录、样例、保留、书ID", len(data), raw,
              *db.execute("SELECT count(*),count(distinct book) FROM evidence").fetchone())


def find(path, terms, first=False, limit=3):
    terms = list(dict.fromkeys(t.strip() for t in terms if t.strip()))
    if not terms:
        raise ValueError("请输入关键词")
    score = "+".join("(instr(body,?)>0)" for _ in terms)
    sql = f"""WITH hits AS (SELECT *, {score} AS n FROM evidence
              WHERE (?=0 OR seq=1)), ranked AS (
              SELECT *, row_number() OVER(PARTITION BY book ORDER BY n DESC,rownum,seq) AS pos
              FROM hits WHERE n>=?)
              SELECT book,rownum,seq,name,n,body FROM ranked WHERE pos=1
              ORDER BY n DESC,rownum,seq LIMIT ?"""
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        return db.execute(sql, [*terms, int(first), min(2,len(terms)), limit]).fetchall()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("index", type=Path)
    p.add_argument("--build", type=Path)
    p.add_argument("--first", action="store_true")
    p.add_argument("terms", nargs="*")
    a = p.parse_args()
    if a.build:
        build(a.build, a.index)
    if a.terms:
        for hit in find(a.index, a.terms, a.first):
            print(*hit)
