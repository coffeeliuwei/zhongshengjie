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


def prepare(file, folder, stats=None):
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
    if stats is not None:
        stats.update(原稿摘要=digest(raw)[:16], 清洗摘要=digest(clean)[:16],
                     原字数=len(raw), 清洗字数=len(clean), 合格段数=len(parts), 去重段数=len(unique))
    return digest(version + digest(json.dumps(unique))), unique


def ingest(db, name, model, file, folder, limit, prepared=None):
    from qdrant_client import models
    version, parts = prepared or prepare(file, folder)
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


def docker_facts(port, collection):
    """按端口定位本机课堂容器，仅读取指定字段。"""
    import subprocess

    def run(*args):
        return subprocess.run(["docker", *args], capture_output=True, text=True,
                              timeout=5, check=True).stdout.strip()

    facts = dict(Docker引擎="未核实", Docker映射="未核实", 数据挂载="未核实", 容器摘要="未核实")
    try:
        engine = run("version", "--format", "{{.Server.Version}}")
        if re.fullmatch(r"[0-9][0-9A-Za-z.+_-]{0,40}", engine):
            facts["Docker引擎"] = engine
        for row in run("ps", "--format", "{{.ID}} {{.Ports}}").splitlines():
            cid, _, ports = row.partition(" ")
            if not re.fullmatch("[a-f0-9]{12,64}", cid) or f":{port}->6333/tcp" not in ports:
                continue
            facts.update(Docker映射=f"{port}→6333", 容器摘要=digest(collection + cid)[:12])
            mount = run("inspect", "--format",
                        '{{range .Mounts}}{{if eq .Destination "/qdrant/storage"}}{{.Type}}{{end}}{{end}}', cid)
            facts["数据挂载"] = mount if mount in ("volume", "bind", "tmpfs") else "未核实"
            break
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return facts


def personal(db, name, model, file, folder, url, question):
    """只取自选书前十二个合格段，按版本限制查询，回读后才生成摘要。"""
    import platform
    from importlib.metadata import version as package_version
    from qdrant_client import models

    if not question.strip() or len(question) > 80 or not question.isprintable():
        raise ValueError("请给出 1～80 字的一行检索问题")
    if file.resolve().parent != (folder.parent / "books").resolve() or file.is_symlink():
        raise ValueError("请把节选放进 .course/books 后再试")
    previous = folder / "personal.json"
    if previous.exists():
        previous.replace(folder / "personal.previous.json")
    stats = {}
    version, parts = prepare(file, folder, stats)
    samples = ROOT / "docs/安装样例/真实书摘"
    raw = file.read_text(encoding="utf-8-sig") if file.suffix.lower() == ".txt" else ""
    if any(digest(re.sub(r"\s+", "", sample.read_text(encoding="utf-8-sig"))) ==
           digest(re.sub(r"\s+", "", raw)) for sample in samples.glob("*.txt")):
        raise ValueError("这是随仓库提供的样书，请另选章节")
    ids = [point_id(version, i) for i in range(min(12, len(parts)))]
    before = len(db.retrieve(name, ids=ids, with_payload=False))
    ingest(db, name, model, file, folder, 12, prepared=(version, parts))
    matches = db.retrieve(name, ids=ids, with_payload=True)
    if {str(point.id): point.payload.get("text") for point in matches} != dict(zip(ids, parts)):
        raise RuntimeError("该版本回读原文不符，请检查练习库")
    vector = model.encode(question, normalize_embeddings=True).tolist()
    hits = db.query_points(name, query=vector, limit=1, with_payload=True,
        query_filter=models.Filter(must=[models.HasIdCondition(has_id=ids)])).points
    if not hits:
        raise RuntimeError("自选书没有命中，请检查集合")
    hit = hits[0]
    index = ids.index(str(hit.id))
    if hit.payload.get("version") != version or hit.payload.get("text") != parts[index]:
        raise RuntimeError("检索版本与原文不一致")
    port = int(url.rsplit(":", 1)[1])
    env = dict(Python=platform.python_version(), 系统=platform.system(),
               Qdrant客户端=package_version("qdrant-client"), Qdrant服务端=db.info().version,
               主机端口=port, 向量维数=len(vector), 练习库=name[-12:], **docker_facts(port, name))
    stats.update(版本=version[:16], 本批原有=before, 新增=len(ids)-before, 回读=len(matches),
                 问题=question, 段号=index+1, 相似度=round(hit.score, 4),
                 命中=" ".join(parts[index].split())[:60], 练习库=name[-12:])
    print("本批原有", before, "新增", len(ids) - before, "已回读", len(matches))
    print("问题", question)
    print("命中", file.name, "第", index+1, "段，相似度", stats["相似度"])
    print(stats["命中"])
    print("下次打包将附带本次环境与检索摘要，勿含个人信息。")
    store(folder / "personal.json", {"环境": env, "自选书": stats})
    print("只读复查本机库：python -m tools.book_lab --url", url, "--verify")


def verify_personal(db, name, folder):
    """按本机摘要精确回读，避免浏览器输出 1024 个浮点数。"""
    receipt = json.loads((folder / "personal.json").read_text(encoding="utf8"))
    stats = receipt["自选书"]
    prefix = stats["版本"]
    if not re.fullmatch("[0-9a-f]{16}", prefix) or stats["练习库"] != name[-12:]:
        raise ValueError("版本或练习库不匹配")
    versions = [f.stem for f in folder.glob(prefix + "*.json") if re.fullmatch("[0-9a-f]{64}", f.stem)]
    if len(versions) != 1:
        raise ValueError("没有唯一匹配的本机版本，请复查自选书")
    version = versions[0]
    segment = stats["段号"]
    rows = db.retrieve(name, ids=[point_id(version, segment - 1)], with_payload=True, with_vectors=False)
    if not rows:
        raise ValueError("未在当前数据库找到这条命中，请检查容器和数据卷")
    row = rows[0]
    item = row.payload
    excerpt = " ".join(item["text"].split())[:60]
    if (item["version"], item["segment"], excerpt) != (version, segment, stats["命中"]):
        raise ValueError("数据库内容与上次检索记录不一致")
    print("Qdrant", db.info().version, "集合", name, "当前点数", db.count(name).count)
    print("记录编号", row.id)
    print("书源", item["source"], "版本", prefix, "第", segment, "段")
    print("数据库实时回读", excerpt)
    print("上次查询", stats["问题"], "相似度", stats["相似度"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("books", type=Path, nargs="*")
    ap.add_argument("--url", required=True)
    ap.add_argument("--limit", type=int, default=12, help="每书最多段数，0 表示全部")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--query", action="append", default=[])
    ap.add_argument("--personal", metavar="问题", help="自选书实验，保存用于打包的实测摘要")
    ap.add_argument("--verify", action="store_true", help="只读复查上一次自选书命中")
    args = ap.parse_args()
    if args.verify and (args.apply or args.books or args.query or args.personal is not None):
        ap.error("--verify 只配合 --url 使用")
    if args.personal is not None and (not args.apply or len(args.books) != 1 or args.limit != 12 or args.query):
        ap.error("自选实验需要一本书、--apply 和 --personal 问题，使用默认段数")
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
    if not args.apply and not args.query and not args.verify:
        return
    from qdrant_client import QdrantClient, models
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
        if args.verify:
            try:
                verify_personal(db, name, folder)
            except (OSError, KeyError, ValueError, TypeError) as exc:
                ap.error(f"复查失败，先核对自选书实验和个人实例：{exc}")
            return 0
        from sentence_transformers import SentenceTransformer
        print(name, "原有点数", db.count(name).count)
        model = SentenceTransformer(str(get_model_path()), device="cpu", local_files_only=True)
        if args.personal is not None:
            try:
                personal(db, name, model, args.books[0], folder, url, args.personal)
            except Exception as exc:
                ap.error(f"实验失败，请核对摘要并重试：{exc}")
        elif args.apply:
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
