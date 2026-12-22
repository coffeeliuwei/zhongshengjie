"""Evidence windows from one author's explicitly selected prior chapters."""
import argparse
import hashlib
import json
import re
from pathlib import Path

WRITERS = {
    "苍澜": ("canglan", "用制度或职责限制行动", "权限 职责 规章 禁令"),
    "剑尘": ("jianchen", "写清行动阻力和道具去向", "交给 交还 拿走 放下 取出"),
    "墨言": ("moyan", "用选择表现人物的底线与代价", "拒绝 决定 承诺 失去"),
    "玄一": ("xuanyi", "用证据区分猜测与确认，回应旧线索", "线索 谎称 原因 证据"),
    "云溪": ("yunxi", "用可感细节承接场景，不补造过去", "声音 气味 颜色 光线"),
}


DEFAULT_TOPICS = {
    "钥匙 开柜 交接 交还": "钥匙 交给 保管",
    "暗号 敲击 椅背 线索": "暗号 痕迹",
    "承诺 答应 约定": "承诺 答应 约定",
    "身份 真相 说谎": "身份 谎称 证据",
    "签名 落款 代签": "代签 签名 落款",
}


def cues(writer, profile):
    return (profile or {}).get("偏好", {}).get(writer, WRITERS[writer][2]).split()


def plan(writer, scene, profile=None):
    """Use current scene only, never a future outline or the answer key."""
    hints = cues(writer, profile)
    topics = (profile or {}).get("主题", DEFAULT_TOPICS)
    found = {}
    for keys, words in topics.items():
        if any(key in scene for key in keys.split()):
            found.update(dict.fromkeys(words.split()))
    for keys in topics:
        for word in keys.split():
            if len(word) >= 2 and word in scene:
                found[word] = None
    return sorted(found, key=lambda t: (t not in scene, t not in hints))[:8]


def visible(row, view):
    if view is None and "可见角色" not in row:
        return True
    readers = row.get("可见角色", [])
    if not isinstance(readers, list) or any(not isinstance(r, str) or not r.strip() for r in readers):
        raise ValueError("可见角色必须是名单数组")
    return view is not None and view in readers


def recall(root, chapters, before, writer, terms, budget=480, recent=2, *, view=None, profile=None):
    """Only search older chapters. Terms are priority ordered by the current scene."""
    if writer not in WRITERS or type(before) is not int or before < 1:
        raise ValueError("检查写手和目标章号")
    if type(budget) is not int or budget < 0 or type(recent) is not int or recent < 0:
        raise ValueError("预算和近期章数须为非负整数")
    if not isinstance(terms, list) or any(not isinstance(t, str) or not t.strip() for t in terms):
        raise ValueError("检索词须为非空字符串列表")
    root = Path(root).resolve(strict=True)
    terms = list(dict.fromkeys(t.strip() for t in terms))
    if not terms or not budget:
        return []
    hints = cues(writer, profile)
    candidates = []
    seen = set()
    for row in chapters:
        n = row["章"]
        if type(n) is not int or n < 1 or n in seen:
            raise ValueError("章号须为唯一正整数")
        seen.add(n)
        if n >= before - recent or not visible(row, view):
            continue
        path = (root / row["文件"]).resolve(strict=True)
        if root not in path.parents or path.suffix.lower() not in {".md", ".txt"}:
            raise ValueError("仅允许本书目录内的正文")
        raw = path.read_bytes()
        body = raw.decode("utf-8-sig")
        digest = hashlib.sha256(raw).hexdigest()
        for term in terms:
            for hit in re.finditer(re.escape(term), body):
                start = max(0, hit.start()-55)
                stop = min(len(body), hit.end()+88)
                quote = body[start:stop]
                matches = [t for t in terms if t in quote]
                rank = (len(matches), sum(t in quote for t in hints), -terms.index(term))
                candidates.append((rank, dict(章=n, 起=start, 止=stop, 原文=quote,
                                               命中=matches, sha256=digest)))
    # Cover distinct queries before adding other witnesses to the same fact.
    result, covered, used = [], set(), set()
    candidates.sort(key=lambda x: x[0], reverse=True)
    for fresh in (True, False):
        for _, item in candidates:
            if item["章"] in used or len(item["原文"]) > budget:
                continue
            if fresh and not set(item["命中"]) - covered:
                continue
            result.append(item)
            budget -= len(item["原文"])
            covered.update(item["命中"])
            used.add(item["章"])
            if len(result) == 3:
                return result
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("notes", type=Path)
    parser.add_argument("before", type=int)
    parser.add_argument("writer", choices=WRITERS)
    parser.add_argument("terms", nargs="+")
    parser.add_argument("--view")
    parser.add_argument("--recent", type=int, default=2)
    parser.add_argument("--budget", type=int, default=480)
    args = parser.parse_args()
    rows = json.loads(args.notes.read_text(encoding="utf-8-sig"))
    print(json.dumps(recall(args.notes.parent, rows, args.before, args.writer,
                            args.terms, args.budget, args.recent, view=args.view), ensure_ascii=False, indent=2))
