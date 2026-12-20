"""Read-only inventory. Never starts inference or connects to Qdrant."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

EXT = {".txt", ".epub", ".docx", ".pdf", ".mobi"}


def inventory(roots, library, clean, batch):
    sources = sorted({p.resolve() for root in roots if root.is_dir()
                      for p in root.rglob("*") if p.suffix.lower() in EXT and p.is_file()})
    keys = Counter(p.stem.casefold() for p in sources)
    pending = []
    stages = Counter()
    for src in sources:
        converted = library / "converted" / (src.stem + ".txt")
        result = clean / converted.name
        if keys[src.stem.casefold()] > 1:
            stages["同名待核对"] += 1
        elif not converted.exists():
            if result.exists():
                stages["缺转换稿待核对"] += 1
            else:
                pending.append(src)
        elif src.stat().st_mtime > converted.stat().st_mtime:
            stages["源文件较新待核对"] += 1
        elif not result.is_file() or result.stat().st_mtime < converted.stat().st_mtime:
            stages["需检查清洗状态"] += 1
        else:
            stages["有清洗稿，待核对入库"] += 1
    return {"总书数": len(sources), "总字节": sum(p.stat().st_size for p in sources),
            "阶段": dict(stages), "待转换": len(pending),
            "下一批候选": [p.name for p in pending[:batch]],
            "本批原始字节": sum(p.stat().st_size for p in pending[:batch])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=20)
    args = parser.parse_args()
    if args.batch < 1:
        parser.error("批次至少为 1")
    from core.config_loader import get_case_library_dir, get_clean_dir, get_novel_sources
    roots = [Path(r) for r in get_novel_sources()]
    library = Path(get_case_library_dir())
    clean = Path(get_clean_dir())
    if not roots or not all(r.is_dir() for r in roots):
        parser.error("书源目录缺失，请检查 novel_sources.directories")
    report = inventory(roots, library, clean, args.batch)
    for label, path in [("转换", library), ("清洗", clean)]:
        while not path.exists() and path.parent != path:
            path = path.parent
        report[label + "盘可用字节"] = shutil.disk_usage(path).free
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("只按文件名与时间盘点，未核验内容和向量。原始字节不是空间峰值。")


if __name__ == "__main__":
    main()
