"""单本课堂实验。项目清洗器 + 本地稠密向量，仅使用新建的课堂集合。"""
import argparse
import re
from contextlib import closing
from pathlib import Path
import uuid

from core.config_loader import get_model_path, get_qdrant_url
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer
from tools.case_builder import CaseBuilder


def read_book(reader, path):
    if path.suffix.lower() == ".epub":
        from ebooklib import epub
        from bs4 import BeautifulSoup

        # 保留章节里的段落边界，避免整章合成一条记录。
        book = epub.read_epub(str(path), options={"ignore_ncx": True})
        paragraphs = []
        for item_id, _ in book.spine:
            item = book.get_item_with_id(item_id)
            if item and hasattr(item, "get_body_content"):
                soup = BeautifulSoup(item.get_body_content(), "html.parser")
                paragraphs.extend(p.get_text(strip=True) for p in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p"]))
        if any(paragraphs):
            return "\n\n".join(paragraphs)
    return reader._read_novel(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--url", required=True, help="已确认属于自己的本机课堂实例")
    parser.add_argument("--query", action="append", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"http://(127\.0\.0\.1|localhost):[0-9]+", args.url) or args.url != get_qdrant_url().rstrip("/"):
        parser.error("仅允许与项目实际地址一致的本机实例")
    if args.file.suffix.lower() not in (".txt", ".epub") or args.file.stat().st_size > 2000000:
        parser.error("请选择本人有权使用的小型 TXT 或 EPUB，最大 2 MB")
    reader = CaseBuilder(case_library_dir=Path(".classroom-books"))
    raw = read_book(reader, args.file)
    if not raw:
        parser.error("读取失败，请检查文件格式与编码")
    parts = reader._split_paragraphs(raw)[:12]
    print("原文字数", len(raw), "本轮选用段落", len(parts))
    if not parts:
        parser.error("无合格段落，请检查空行、中文比例和段落长度")
    model = SentenceTransformer(str(get_model_path()), device="cpu", local_files_only=True)
    vectors = model.encode(parts + args.query, normalize_embeddings=True)
    print("向量形状", vectors.shape)
    if vectors.shape[1] != 1024:
        parser.error("请检查 BGE-M3 路径")
    name = "classroom_book_" + uuid.uuid4().hex[:12]
    with closing(QdrantClient(url=args.url, timeout=15)) as db:
        db.create_collection(name, vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE))
        print("课堂集合", name, "写入前", db.count(name).count)
        points = [models.PointStruct(id=i, vector=vectors[i].tolist(),
                  payload=dict(source=args.file.name, text=t)) for i, t in enumerate(parts)]
        db.upsert(name, points, wait=True)
        count = db.count(name).count
        print("写入后", count)
        if count != len(parts):
            raise RuntimeError("实际点数与段落数不一致")
        for q, vector in zip(args.query, vectors[len(parts):]):
            print("查询", q)
            for hit in db.query_points(name, query=vector.tolist(), limit=2, with_payload=True).points:
                print(round(hit.score, 3), hit.payload["source"], hit.id, hit.payload["text"])


if __name__ == "__main__":
    main()
