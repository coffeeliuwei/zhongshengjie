"""课堂章节留证。仅用 Python 标准库，数据库只在教师机上打开。"""
import argparse
import hashlib
import hmac
import json
import math
import threading
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from contextlib import closing, contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STAGES = ("brief", "draft", "decision", "final")
LIMIT = 1024 * 1024


def next_stage(completed):
    stages = tuple(completed)
    if stages != STAGES[:len(stages)]:
        raise ValueError("已封存的阶段顺序异常")
    return STAGES[len(stages)] if len(stages) < len(STAGES) else None


class CircuitOpen(Exception):
    def __init__(self, retry_after):
        self.retry_after = retry_after


class ModelCircuit:
    """每个模型独立计数；一轮故障恢复期间只允许一个探测请求。"""

    def __init__(self, threshold=3, cooldown=30, clock=time.monotonic):
        self.threshold = threshold
        self.cooldown = cooldown
        self.clock = clock
        self.lock = threading.Lock()
        self.failures = 0
        self.open_until = None
        self.probing = False
        self.generation = 0

    @contextmanager
    def attempt(self):
        with self.lock:
            if self.open_until is not None:
                remaining = self.open_until - self.clock()
                if self.probing or remaining > 0:
                    raise CircuitOpen(max(1, math.ceil(remaining)))
                self.probing = True
            generation = self.generation
        failed = False
        try:
            yield
        except Exception as exc:
            status = getattr(exc, "status_code", 0) or 0
            failed = isinstance(exc, (TimeoutError, ConnectionError)) or status == 429 or status >= 500
            raise
        finally:
            with self.lock:
                if generation == self.generation:
                    self.failures = self.failures + 1 if failed else 0
                    if failed and (self.probing or self.failures >= self.threshold):
                        self.open_until = self.clock() + self.cooldown
                        self.generation += 1
                    elif self.probing:
                        self.open_until = None
                        self.generation += 1
                    self.probing = False


def digest(data):
    return hashlib.sha256(data).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS runs
        (id TEXT PRIMARY KEY, student TEXT, writer TEXT, reviewer TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS events
        (run TEXT, stage TEXT, received INTEGER, hash TEXT, body BLOB,
         PRIMARY KEY(run,stage))""")
    db.execute("""CREATE TABLE IF NOT EXISTS strict_runs
        (run TEXT PRIMARY KEY, model TEXT NOT NULL, workflow TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS requests
        (run TEXT, stage TEXT, hash TEXT, PRIMARY KEY(run,stage))""")
    return db


def issue(db, student, model=None):
    run, writer, reviewer = (secrets.token_urlsafe(24) for _ in range(3))
    with db:
        db.execute("INSERT INTO runs VALUES (?,?,?,?)",
                   (run, student, digest(writer.encode()), digest(reviewer.encode())))
        if model:
            skill = Path(__file__).resolve().parents[1] / "skills/novel/novel-workflow/SKILL.md"
            db.execute("INSERT INTO strict_runs VALUES (?,?,?)", (run, model, skill.read_text(encoding="utf8")))
    return run, writer, reviewer


def record(db, run, stage, token, body):
    if stage not in STAGES or not 0 < len(body) <= LIMIT:
        raise ValueError("阶段或文件大小无效")
    if not body.decode("utf-8-sig").strip():
        raise ValueError("内容为空")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT writer,reviewer FROM runs WHERE id=?", (run,)).fetchone()
        if not row or not hmac.compare_digest(row[stage == "decision"], digest(token.encode())):
            raise PermissionError("凭证无效")
        events = dict(db.execute("SELECT stage,hash FROM events WHERE run=? ORDER BY rowid", (run,)))
        fingerprint = digest(body)
        if stage in events:
            if events[stage] != fingerprint:
                raise ValueError("该阶段已经封存，请联系老师重新开一次运行")
        elif next_stage(events) != stage:
            raise ValueError("请先完成前一阶段")
        else:
            db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                       (run, stage, int(time.time()), fingerprint, body))
        return fingerprint


def model_write(model, workflow, stage, history, context):
    from openai import APIConnectionError, OpenAI
    instruction = {
        "draft": "根据已确认需求和场景准备材料生成章节初稿，附上针对原句的鉴赏建议，等待学生确认。",
        "final": "依据初稿和学生封存的决定完成改写与复核。仅输出最终小说正文。",
    }[stage]
    messages = [{"role": "system", "content": workflow + "\n本次课堂节点：" + instruction},
                {"role": "user", "content": json.dumps({"已封存阶段": history,
                 "本节点材料": context}, ensure_ascii=False)}]
    try:
        with OpenAI(timeout=120, max_retries=0) as client:
            reply = client.chat.completions.create(model=model, messages=messages)
    except APIConnectionError as exc:
        raise ConnectionError("模型服务连接失败") from exc
    content = reply.choices[0].message.content
    if reply.choices[0].finish_reason != "stop" or not content or not content.strip():
        raise ValueError("模型输出未完整结束，本阶段未封存")
    return content.encode("utf8")


def receive(db, run, stage, token, body, generate=model_write, circuit_for=None):
    strict = db.execute("SELECT model,workflow FROM strict_runs WHERE run=?", (run,)).fetchone()
    if not strict or stage not in ("draft", "final"):
        return record(db, run, stage, token, body).encode()
    writer = db.execute("SELECT writer FROM runs WHERE id=?", (run,)).fetchone()[0]
    if not hmac.compare_digest(writer, digest(token.encode())):
        raise PermissionError("凭证无效")
    history = dict(db.execute("SELECT stage,body FROM events WHERE run=? ORDER BY rowid", (run,)))
    request_hash = digest(body)
    def existing():
        row = db.execute("""SELECT requests.hash,events.body FROM requests JOIN events USING(run,stage)
                            WHERE run=? AND stage=?""", (run, stage)).fetchone()
        if row and row[0] != request_hash:
            raise ValueError("本阶段已使用其他材料生成")
        return row[1] if row else None
    saved = existing()
    if saved is not None:
        return saved
    if next_stage(history) != stage:
        raise ValueError("前置阶段尚未完成")
    context = body.decode("utf-8-sig")
    if not context.strip():
        raise ValueError("内容为空")
    with circuit_for(strict[0]).attempt() if circuit_for else nullcontext():
        output = generate(*strict, stage, {k:v.decode("utf-8-sig") for k,v in history.items()}, context)
    with db:
        db.execute("BEGIN IMMEDIATE")
        saved = existing()
        if saved is not None:
            return saved
        if not 0 < len(output) <= LIMIT:
            raise ValueError("输出长度无效")
        db.execute("INSERT INTO requests VALUES (?,?,?)", (run, stage, request_hash))
        db.execute("INSERT INTO events VALUES (?,?,?,?,?)", (run, stage, int(time.time()), digest(output), output))
    return output


class ClassroomServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.circuits = {}
        self.circuits_lock = threading.Lock()

    def circuit_for(self, model):
        with self.circuits_lock:
            if model not in self.circuits:
                self.circuits[model] = ModelCircuit()
            return self.circuits[model]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            _, run, stage = self.path.split("/")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= LIMIT:
                raise ValueError("文件应在 1 MiB 以内")
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("文件传输中断")
            with closing(connect(self.server.database)) as db:
                result = receive(db, run, stage, self.headers.get("Authorization", "").removeprefix("Bearer "), data, circuit_for=self.server.circuit_for)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(result)
        except CircuitOpen as exc:
            self.send_response(503)
            self.send_header("Retry-After", str(exc.retry_after))
            self.end_headers()
        except (ValueError, PermissionError) as exc:
            self.send_error(403 if isinstance(exc, PermissionError) else 400, explain=str(exc))
        except Exception:
            self.send_error(503, explain="教师端处理失败，请检查模型配置后重试")


def verify(db, run, file):
    student = db.execute("SELECT student FROM runs WHERE id=?", (run,)).fetchone()
    events = db.execute("SELECT stage,received,hash FROM events WHERE run=? ORDER BY rowid", (run,)).fetchall()
    ok = [e[0] for e in events] == list(STAGES) and events[-1][2] == digest(file.read_bytes())
    strict = db.execute("SELECT model FROM strict_runs WHERE run=?", (run,)).fetchone()
    return {"生成来源核验通过": bool(ok and strict), "教师端模型": strict[0] if strict else None, "学生": student[0] if student else None, "运行编号": run, "阶段记录": events, "核验通过": ok}


def main():
    import getpass
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default="classroom.sqlite3")
    subs = p.add_subparsers(dest="cmd", required=True)
    issuing = subs.add_parser("issue")
    issuing.add_argument("student")
    issuing.add_argument("--model", help="严格考核，使用教师端模型生成初稿和定稿")
    server = subs.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    put = subs.add_parser("send")
    put.add_argument("url")
    put.add_argument("run")
    put.add_argument("stage", choices=STAGES)
    put.add_argument("file", type=Path)
    put.add_argument("--output", type=Path, help="将教师端返回的原始文本存为本机文件")
    check = subs.add_parser("verify")
    check.add_argument("run")
    check.add_argument("file", type=Path)
    subs.add_parser("list")
    args = p.parse_args()
    if args.cmd == "send":
        import os
        token = (os.environ.get("ZSJ_WRITER_TOKEN") if args.stage != "decision" else None) or getpass.getpass("输入本阶段凭证：")
        request = urllib.request.Request(f"{args.url.rstrip('/')}/{args.run}/{args.stage}",
                                         args.file.read_bytes(), {"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(request, timeout=150) as response:
                data = response.read()
                if args.output:
                    args.output.write_bytes(data)
                    print(digest(data))
                else:
                    print(data.decode())
        except urllib.error.HTTPError as exc:
            if exc.code == 503 and exc.headers.get("Retry-After"):
                raise SystemExit(f"模型暂不可用，请在 {exc.headers['Retry-After']} 秒后重试原文件")
            raise SystemExit(f"提交失败 HTTP {exc.code}，请核对阶段顺序、凭证和文件")
        return
    if args.cmd == "serve":
        with ClassroomServer((args.host, args.port), Handler) as service:
            service.database = args.db
            service.serve_forever()
        return
    with closing(connect(args.db)) as db:
        if args.cmd == "issue":
            run, writer, reviewer = issue(db, args.student, args.model)
            print(f"运行编号 {run}\n工作流凭证 {writer}\n学生确认凭证 {reviewer}")
        elif args.cmd == "verify":
            result = verify(db, args.run, args.file)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["核验通过"] else 1
        else:
            for row in db.execute("""SELECT student,id,COUNT(stage) FROM runs
                    LEFT JOIN events ON runs.id=events.run GROUP BY id ORDER BY student"""):
                print(*row, sep="\t")


if __name__ == "__main__":
    raise SystemExit(main())
