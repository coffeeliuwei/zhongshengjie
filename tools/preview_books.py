"""Clean the tracked classroom excerpts offline, without touching the database."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".novel-extractor"))


def main():
    from run_clean import NovelCleanPipeline

    dest = ROOT / ".course/preview"
    if not (ROOT / ".course/original.json").is_file():
        raise SystemExit("先完成学生指导书第 5 步个人副本配置。")
    dest.mkdir(exist_ok=True)
    pipeline = NovelCleanPipeline(dest)
    for name in ("红楼.txt", "西游.txt"):
        source = ROOT / "docs/安装样例/真实书摘" / name
        r = pipeline.clean_single(source)
        print(name, r["status"], r["original_size"], "→", r["cleaned_size"], r["reason"])
        if r["status"] != "accepted":
            raise SystemExit(1)
    print(dest / "clean")


if __name__ == "__main__":
    main()
