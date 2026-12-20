"""Clean the tracked classroom excerpts offline, without touching the database."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".novel-extractor"))


def main():
    from run_clean import NovelCleanPipeline

    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    dest = ROOT / ".classroom-books/preview"
    dest.mkdir(exist_ok=True, parents=True)
    pipeline = NovelCleanPipeline(dest)
    sources = [args.file.resolve()] if args.file else [
        ROOT / "docs/安装样例/真实书摘" / name for name in ("红楼.txt", "西游.txt")
    ]
    for source in sources:
        if (not source.is_file() or source.suffix.lower() != ".txt"
                or source.stat().st_size > 8_000_000 or source.is_relative_to(dest.resolve())):
            parser.error("请选择输出目录外、8 MB 以内的 TXT 练习副本")
        name = source.name
        r = pipeline.clean_single(source)
        print(name, r["status"], r["original_size"], "→", r["cleaned_size"], r["reason"])
        if r["status"] != "accepted":
            raise SystemExit(1)
    print(dest / "clean")


if __name__ == "__main__":
    main()
