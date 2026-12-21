"""Build private, traceable writing prompts from story_evidence, without changing sources."""
import argparse
import html
import re
import sqlite3
from contextlib import closing
from pathlib import Path

# The two observed signals are evidence. The proposed interpretation is a hypothesis.
RULES = {
    "人物": ("沉默|不语|没说话|没有回答|欲言又止", "低头|抬手|攥|握|递|转身|避开|低下头",
           "人物不肯直说时，让手上的动作暴露态度", "读者能否从动作判断态度改变？", "动作可能只是日常习惯"),
    "悬念": ("钥匙|信封|纸条|照片|脚印|门锁|口袋", "不对|竟然|居然|不见|发现|原来|奇怪",
           "先给物品一个正常用途，再让异常改变判断", "前文有没有建立正常状态？", "只有意外，没有前文依据就不是伏笔"),
    "选择": ("签字|签名|答应|拒绝|同意|决定|选择", "犹豫|可是|但是|迟疑|代价|担心|失去",
           "让决定遭遇一种具体损失，再写取舍", "人物为何不能两全？", "转折词未必意味着两难"),
    "场景": ("车门|座位|椅子|窗外|空荡|空空|车厢", "独自|一个人|没人|无人|寂静|安静|只剩|孤独",
           "用预期出现却缺席的人或声音写孤独", "读者知道这里本来该有谁吗？", "安静不等于孤独"),
    "情绪": ("忘记|记忆|想不起|失忆|消失", "害怕|恐惧|发抖|惊恐|心慌|冷汗|颤抖|惊慌",
           "把失去记忆的威胁落实到身体反应", "反应发生在认知变化之后吗？", "恐惧也可能来自另一事件"),
    "回收": ("当初|先前|那时|之前|此前|曾经", "原来|这才|终于明白|恍然|才知道",
           "用现在的发现重新解释先前的细节", "两处指向同一事实吗？", "单段无法证明跨章回收"),
    "冲突": ("阻止|不许|不能|不准|拦住|挡住", "偏要|坚持|挣脱|反驳|推开|仍然|依旧",
           "把目标放在阻力前，让下一步行动升级冲突", "行动有没有改变双方处境？", "确认动作属于冲突双方"),
}
PATTERNS = {k: (re.compile(v[0]), re.compile(v[1])) for k,v in RULES.items()}


def normalized(text):
    text = " ".join(html.unescape(text).split())
    if text.count("（图）") >= 2 or len(re.findall(r"第[一二三四五六七八九十百千零0-9]+[章节回]", text)) >= 3:
        return ""
    return text


def candidates(text):
    for kind,(left,right) in PATTERNS.items():
        for a in left.finditer(text):
            b = right.search(text, a.end(), a.end()+90)
            if b:
                yield kind, a.group(), b.group(), a.start(), b.start()
                break


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)


def build(source, target):
    with closing(readonly(source)) as src:
        rows = src.execute("SELECT book,rownum,seq,body FROM evidence")
        with target.open("xb"):
            pass
        with closing(sqlite3.connect(target)) as out, out:
            out.execute("CREATE TABLE rules(kind PRIMARY KEY, method, test, risk)")
            out.executemany("INSERT INTO rules VALUES(?,?,?,?)",
                            ((k,*v[2:]) for k,v in RULES.items()))
            out.execute("CREATE TABLE cards(book,rownum,seq,body,kind,cue,reaction,start,finish)")
            out.executemany("INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?)",
                            ((*row[:3],text,*card) for row in rows
                             for text in [normalized(row[3])] for card in candidates(text)))
            out.execute("CREATE INDEX by_kind ON cards(kind,book)")
            print(out.execute("SELECT count(*),count(distinct book) FROM cards").fetchone())
            print(out.execute("SELECT kind,count(*) FROM cards GROUP BY kind").fetchall())


def search(db, kind, terms, limit=5):
    terms = list(dict.fromkeys(t for t in terms if t))
    if kind not in RULES or not terms:
        raise ValueError("请选择已有类型并提供场景词")
    score = "+".join("(instr(body,?)>0)" for _ in terms)
    sql = f"""WITH hits AS (SELECT *,{score} AS n FROM cards WHERE kind=?),
        ranked AS (SELECT *,row_number() OVER(PARTITION BY book ORDER BY n DESC,
        finish-start,rownum,seq) AS pos FROM hits WHERE n>0)
        SELECT book,rownum,seq,cue,reaction,method,test,risk,body FROM ranked JOIN rules USING(kind)
        WHERE pos=1 ORDER BY n DESC,finish-start,rownum,seq LIMIT ?"""
    return db.execute(sql, [*terms,kind,limit]).fetchall()


def rerank(rows, question, encoder):
    if not rows:
        return []
    query = encoder.encode([question], normalize_embeddings=True)[0]
    vectors = encoder.encode([r[-1] for r in rows], normalize_embeddings=True)
    return [row for _, row in sorted(zip(vectors @ query, rows),
                                     key=lambda x: -x[0])]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("db",type=Path)
    p.add_argument("--build",type=Path)
    p.add_argument("--kind",choices=RULES)
    p.add_argument("--words",nargs="+")
    p.add_argument("--local-text",action="store_true")
    p.add_argument("--model", type=Path)
    p.add_argument("--question")
    args = p.parse_args()
    if bool(args.model) != bool(args.question):
        p.error("--model 和 --question 需要同时提供")
    if args.build:
        build(args.build,args.db)
    elif args.kind and args.words:
        with closing(readonly(args.db)) as db:
            rows = search(db,args.kind,args.words,15 if args.model else 5)
            if rows and args.model:
                from sentence_transformers import SentenceTransformer
                model = SentenceTransformer(str(args.model.resolve()), local_files_only=True,
                                            device="cpu")
                rows = rerank(rows,args.question,model)[:5]
            if not rows:
                print("无匹配，请换场景词，不要假设已经找到例段。")
            for row in rows:
                print("待核实（请确认动作主体与因果）",*(row if args.local_text else row[:-1]),sep=" | ")
    else:
        p.error("需要 --build 或 --kind 与 --words")
