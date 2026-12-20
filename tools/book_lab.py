"""Small, resumable book collection. Preview by default. No deletion or replacement."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import uuid
from pathlib import Path

from core.config_loader import get_model_path, get_qdrant_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".novel-extractor"))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def chunks(text):
    """Rejoin print line wraps, preserve paragraph boundaries and cap input length."""
    for block in re.split(r"\n\s*\n", text):
        block = re.sub(r"\n[ \t]*", "", block.strip())
        for pos in range(0, len(block), 480):
            yield block[pos:pos + 480]


def point_id(version, index):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"book-lab-v1/{version}/{index}"))


def store(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def prepare(file, folder):
    from run_clean import NovelCleanPipeline
    from tools.case_builder import CaseBuilder
    from tools.classroom_book import read_book

    if file.suffix.lower() not in (".txt", ".epub") or file.stat().st_size > 8_000_000:
        raise ValueError("实验请选 8 MB 以内的 TXT 或 EPUB")
    reader = CaseBuilder(case_library_dir=folder / "work")
    raw = read_book(reader, file)
    if not raw or not raw.strip():
        raise ValueError("未读到正文")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    version = digest(re.sub(r"\s+", "", raw))
    source = folder / "converted" / (version + ".txt")
    source.parent.mkdir(exist_ok=True)
    source.write_text(raw, encoding="utf8")
    result = NovelCleanPipeline(folder).clean_single(source)
    print(file.name, result["reason"], result["original_size"], "→", result["cleaned_size"],
          "保留率%", round(result["retention_rate"], 2), "评分", result["quality_score"])
    if result["status"] != "accepted":
        raise ValueError(result["reason"])
    clean = (folder / "clean" / source.name).read_text(encoding="utf8")
    parts = reader._split_paragraphs("\n\n".join(chunks(clean)))
    if not parts:
        raise ValueError("段落全被过滤，检查段长与空行")
    unique = list(dict.fromkeys(parts))
    print("合格段落", len(parts), "精确去重后", len(unique))
    return digest(version + digest(json.dumps(unique))), unique


def ingest(db, name, model, file, folder, limit):
    from qdrant_client import models
    version, parts = prepare(file, folder)
    state = folder / (version + ".json")
    report = {"book": file.name, "version": version, "total": len(parts), "completed": 0}
    chosen = parts[:limit] if limit else parts
    for i in range(0, len(chosen), 12):
        if shutil.disk_usage(folder).free < 512 * 1024 ** 2:
            raise RuntimeError("本地剩余空间不足 512 MiB，暂停")
        batch = {point_id(version, j): j for j in range(i, min(i + 12, len(chosen)))}
        seen = {str(p.id) for p in db.retrieve(name, ids=list(batch), with_payload=False)}
        missing = [uid for uid in batch if uid not in seen]
        if missing:
            vectors = model.encode([parts[batch[k]] for k in missing], normalize_embeddings=True)
            points = [models.PointStruct(id=k, vector=v.tolist(), payload={
                "source": file.name, "version": version, "segment": batch[k]+1,
                "text": parts[batch[k]]}) for k, v in zip(missing, vectors)]
            db.upsert(name, points, wait=True)
        if len(db.retrieve(name, ids=list(batch), with_payload=False)) != len(batch):
            raise RuntimeError("读回数量不符，重新运行以恢复")
        report["completed"] = i + len(batch)
        if state.exists():
            old = json.loads(state.read_text(encoding="utf8"))
            if old.get("completed", 0) > report["completed"]:
                prev = old["completed"]
                if db.retrieve(name, ids=[point_id(version, prev - 1)], with_payload=False):
                    report["completed"] = prev
        report["status"] = "已读回" if report["completed"] == len(parts) else "部分完成"
        store(state, report)
    print(file.name, report["status"], report["completed"], "/", len(parts))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("books", type=Path, nargs="*")
    ap.add_argument("--url", required=True)
    ap.add_argument("--limit", type=int, default=12, help="每书最多段数，0 表示全部")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--query", action="append", default=[])
    args = ap.parse_args()
    url = args.url
    folder = ROOT / ".course" / "library"
    if (not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", url)
            or url != get_qdrant_url().rstrip("/") or args.limit < 0):
        ap.error("请检查个人实例、端口和段落上限")
    if not (ROOT / ".course/original.json").is_file():
        ap.error("只在 course_setup 创建的课堂副本运行")
    print("目标", url, "每书段数上限", args.limit or "全部", "本地可用 MiB", shutil.disk_usage(ROOT).free // 2**20)
    for f in args.books:
        print(f.name, f.stat().st_size if f.is_file() else "未找到")
    if not args.apply and not args.query:
        return
    from qdrant_client import QdrantClient, models
    from sentence_transformers import SentenceTransformer
    folder.mkdir(exist_ok=True)
    marker = folder / "instance.json"
    db = QdrantClient(url=url, timeout=30)
    failed = False
    try:
        if marker.exists():
            conf = json.loads(marker.read_text(encoding="utf8"))
            if conf["url"] != url:
                ap.error("课堂实例地址已改变，停止")
        elif args.apply and args.books:
            conf = {"url": url, "collection": "book_lab_" + uuid.uuid4().hex}
            store(marker, conf)
        else:
            ap.error("请先导入小书")
        name = conf["collection"]
        if not re.fullmatch("book_lab_[0-9a-f]{32}", name):
            ap.error("无效课堂集合")
        if not db.collection_exists(name):
            if not args.apply or not args.books:
                ap.error("集合缺失，检查个人容器和卷")
            db.create_collection(name, vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE))
        print(name, "原有点数", db.count(name).count)
        model = SentenceTransformer(str(get_model_path()), device="cpu", local_files_only=True)
        if args.apply:
            for f in args.books:
                try:
                    ingest(db, name, model, f, folder, args.limit)
                except Exception as exc:
                    print("未完成", f.name, type(exc).__name__, str(exc)[:160])
                    failed = True
        print("当前点数", db.count(name).count)
        for q in args.query:
            print("问题", q)
            for hit in db.query_points(name, query=model.encode(q, normalize_embeddings=True).tolist(),
                                       limit=3, with_payload=True).points:
                p = hit.payload
                print(p["source"], "段", p["segment"], round(hit.score, 3), p["text"][:180])
    finally:
        db.close()
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
