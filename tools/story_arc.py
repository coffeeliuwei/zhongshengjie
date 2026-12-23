"""Build a brief for the author. Plans are never facts or character knowledge."""
from pathlib import Path

from tools.chapter_recall import visible


def brief(root, chapters, plan, number):
    root = Path(root).resolve(strict=True)
    if type(number) is not int or number < 1:
        raise ValueError("章号无效")
    previous = {}
    seen = set()
    for row in chapters:
        n = row["章"]
        if type(n) is not int or n < 1 or n in seen:
            raise ValueError("章节编号错误或重复")
        seen.add(n)
        if n < number and visible(row, None):
            previous[n] = row["文件"]
    cache = {}

    def source(n):
        if n not in previous:
            raise ValueError(f"缺少第{n}章")
        if n not in cache:
            path = (root / previous[n]).resolve(strict=True)
            if root not in path.parents or path.suffix.lower() not in {".md", ".txt"}:
                raise ValueError("只读本书正文")
            cache[n] = path.read_text(encoding="utf-8-sig")
        return cache[n]

    def evidence(n, word):
        text = source(n)
        i = text.rfind(word)
        if i < 0:
            return None
        start = max(0, i - 48)
        return dict(章=n, 起=start, 原文=text[start:i+len(word)+48])

    beats = plan["章节"]
    if number > len(beats):
        raise ValueError("缺少本章设计")
    beat = beats[number-1]
    notes = [plan["性格"], beat["压力"], beat["时限"]]
    if any(not isinstance(s, str) or not s.strip() for s in notes):
        raise ValueError("须说明性格、压力与时间边界")
    if "日程" in plan:
        clock = plan["日程"]
        days, target = clock["各章日序"], clock["截止日"]
        if (not isinstance(days, list) or len(days) != len(beats)
                or type(target) is not int or target < 1
                or any(type(day) is not int or day < 1 for day in days)
                or days != sorted(days)):
            raise ValueError("主线日序须逐章填写正整数并按时间排列")
        event = clock["事件"]
        if not isinstance(event, str) or not event.strip():
            raise ValueError("日程须有事件名")
        today = days[number-1]
        delta = target - today
        when = f"还有{delta}天" if delta > 0 else ("就在今天" if delta == 0 else f"已过{-delta}天")
        notes.append(f"主线第{today}天，{event}定在第{target}天，{when}。"
                     "把背景中的相对日期换成以上日序，回忆或引用旧公告须标明时间。")
    hits, warnings = [], []
    for arc in plan["伏笔"]:
        start, due = arc["起"], arc["收"]
        word = arc["词"]
        if not isinstance(word, str) or not word.strip() or type(start) is not int or type(due) is not int or not 1 <= start < due <= len(beats):
            raise ValueError("伏笔须有关键词和先后有序的起收章号")
        echoes = arc.get("回响", [])
        if not isinstance(echoes, list) or any(type(i) is not int or not start < i < due for i in echoes):
            raise ValueError("回响须在埋设后、回收前")
        if number == start:
            warnings.append("用动作埋下"+word+"，先不解释")
        if number not in echoes and number != due:
            continue
        quote = arc.get("原句", word)
        if not isinstance(quote, str) or not quote.strip():
            raise ValueError("指定原句不能为空")
        if "原句" in arc and source(start).count(quote) != 1:
            warnings.append(f"第{start}章{word}指定原句缺失或不唯一，请复核")
            continue
        anchor = evidence(start, quote)
        if not anchor:
            warnings.append(f"第{start}章找不到{word}，先核对，禁止虚构前情")
            continue
        hits.append(anchor)
        for n in sorted(previous, reverse=True):
            if n <= start:
                break
            latest = evidence(n, word)
            if latest:
                hits.append(latest)
                break
        warnings.append(word + ("：用可见后果兑现，核查交接和知情范围" if number == due else "：让意义变化，别提前揭底"))
    return {"主笔提示": notes, "待核": warnings, "前文候选": hits}
