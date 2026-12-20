"""在课堂个人实例中预览、改名、选取或取消短素材。"""
import argparse
import json
from pathlib import Path

from core.config_loader import get_qdrant_url
from core.conversation.intent_router import IntentRouter

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("texts", type=Path, nargs="+")
    args = ap.parse_args()
    folder = ROOT / ".course"
    marker = folder / "library/instance.json"
    if not marker.exists():
        ap.error("先完成个人小书实验")
    cfg = json.loads(marker.read_text(encoding="utf8"))
    if cfg["url"] != get_qdrant_url().rstrip("/"):
        ap.error("请检查个人实例")
    from qdrant_client import QdrantClient
    from contextlib import closing
    with closing(QdrantClient(url=cfg["url"])) as db:
        if not db.collection_exists(cfg["collection"]):
            ap.error("找不到本组练习集合，请核对端口和卷")
    paths = []
    for path in args.texts:
        path = path.resolve()
        if (not path.is_relative_to(folder / "books") or path.suffix.lower() != ".txt"
                or not path.is_file() or path.stat().st_size > 6000):
            ap.error("只用 .course/books 中的小段 TXT，每份不超过 6000 字节")
        paths.append(str(path))
    print("目标", cfg["url"], ROOT / "创作技法")
    router = IntentRouter()
    result = router.route("extract_technique_from_file", {"file_paths": paths}, "")
    print(result.message)
    if not result.data.get("candidates_count"):
        return
    while True:
        cmd = input("输入 修改第2个为剪角伏笔 / 确认第2个 / 全部拒绝（回车退出） ").strip()
        if not cmd:
            return
        action = "modify_technique" if cmd.startswith("修改") else "confirm_technique"
        reply = router.route(action, {}, cmd)
        print(reply.message)
        if action == "confirm_technique" and reply.success:
            return


if __name__ == "__main__":
    main()
