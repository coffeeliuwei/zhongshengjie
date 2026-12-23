"""在课堂个人实例中预览、改名、选取或取消短素材。"""
import argparse
import json
import hashlib
import re
from pathlib import Path

from core.config_loader import get_qdrant_url
from core.conversation.intent_router import IntentRouter

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("texts", type=Path, nargs="+")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="列出候选后退出，不写入")
    mode.add_argument("--select", type=int, help="只确认一个已预览编号")
    ap.add_argument("--token", help="本次预览标识")
    ap.add_argument("--title", help="给选中的候选起名")
    args = ap.parse_args()
    if args.select is None and (args.token or args.title):
        ap.error("改名和标识只能与 --select 一起用")
    if args.title is not None and not re.fullmatch(r"[一-鿿A-Za-z0-9]{1,30}", args.title):
        ap.error("名称请用 1 至 30 个汉字、字母或数字")
    folder = ROOT / ".course"
    marker = folder / "library/instance.json"
    if not marker.exists():
        ap.error("先完成个人小书实验")
    cfg = json.loads(marker.read_text(encoding="utf8"))
    if (cfg["url"] != get_qdrant_url().rstrip("/")
            or not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+", cfg["url"])
            or not re.fullmatch(r"book_lab_[0-9a-f]{32}", cfg["collection"])):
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
        if args.select is not None:
            ap.error("当前没有候选，请重新预览")
        return
    if args.preview or args.select is not None:
        data = [cfg["url"], cfg["collection"], result.message,
                *[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths]]
        token = hashlib.sha256(json.dumps(data).encode()).hexdigest()[:20]
        if args.preview:
            print("预览标识", token, "未写入")
            return
        if args.token != token or not 1 <= args.select <= result.data["candidates_count"]:
            ap.error("请重新预览并核对来源、顺序、编号与标识。未写入")
        if args.title:
            change = router.route("modify_technique", {}, f"修改第{args.select}个为{args.title}")
            print(change.message)
            if not change.success:
                ap.error("改名未完成，未确认")
        reply = router.route("confirm_technique", {}, f"确认第{args.select}个")
        print(reply.message)
        if not reply.success:
            ap.error("确认未完成，请检查文件和向量回读结果")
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
