"""
tools/sync_extracted_to_qdrant.py
将 E:\\novel_extracted\\{dim}\\{dim}_all.json 向量化并同步到 Qdrant

复用已有集合，按内容标识合并写入。

用法:
    python tools/sync_extracted_to_qdrant.py                     # 同步全部8个维度
    python tools/sync_extracted_to_qdrant.py --dim author_style_v1
    python tools/sync_extracted_to_qdrant.py --dry-run           # 不实际写入，只统计条数
    python tools/sync_extracted_to_qdrant.py --skip-existing     # 按稳定标识重新合并
"""

import json
import uuid
import os
import sys
import argparse
import time
from concurrent.futures import ThreadPoolExecutor, Future
from pathlib import Path
from typing import List, Dict, Optional

# 防止系统代理拦截对本地 Qdrant 的请求
os.environ.setdefault("no_proxy", "localhost,127.0.0.1")
os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config_loader import get_config, get_device, get_model_path, get_qdrant_url

_cfg = get_config()
EXTRACTED_OUTPUT_DIR = Path(
    _cfg.get("extractor", {}).get("output_dir", str(PROJECT_ROOT / ".novel-extractor/output"))
)
QDRANT_URL = get_qdrant_url()
VECTOR_SIZE = _cfg.get("model", {}).get("vector_size", 1024)
EMBED_BATCH_SIZE = _cfg.get("model", {}).get("batch_size", 20)
HF_CACHE = _cfg.get("model", {}).get("hf_cache_dir", str(PROJECT_ROOT / ".cache" / "hf"))
MODEL_NAME = _cfg.get("model", {}).get("embedding", {}).get("name", "BAAI/bge-m3")
MODEL_PATH = str(get_model_path())

# 每次 upsert 到 Qdrant 的批次大小（可被 --upsert-batch 覆盖）
UPSERT_BATCH = 500


# ==================== embedding 文本生成函数 ====================


def _text_author_style(item: Dict) -> str:
    return f"{item.get('style_pattern', '')}。{item.get('description', '')}"


def _text_character_relation(item: Dict) -> str:
    c1 = item.get("character1", "")
    c2 = item.get("character2", "")
    cnt = item.get("cooccurrence_count", 0)
    return f"{c1} 与 {c2} 共现{cnt}次"


def _text_dialogue_style(item: Dict) -> str:
    return f"{item.get('faction', '')}风格：{item.get('style_summary', '')}"


def _text_emotion_arc(item: Dict) -> str:
    return f"{item.get('arc_type', '')}：{item.get('description', '')}"


def _text_foreshadow_pair(item: Dict) -> str:
    return f"{item.get('relation_type', '')}：{item.get('description', '')}"


def _text_power_cost(item: Dict) -> str:
    cats = item.get("cost_categories", [])
    cats_str = "、".join(str(c) for c in cats[:5]) if cats else ""
    return f"{item.get('power_type', '')}体系代价：{cats_str}"


def _text_power_vocabulary(item: Dict) -> str:
    return f"{item.get('term', '')}（{item.get('category', '')}，{item.get('power_type', '')}体系）"


def _text_worldview_element(item: Dict) -> str:
    return f"{item.get('element_name', '')}（{item.get('element_type', '')}）"


# ==================== 维度配置表 ====================

SYNC_DIMENSIONS: Dict[str, Dict] = {
    "author_style_v1": {
        "source_dir": "author_style",
        "name": "作者风格指纹",
        "text_fn": _text_author_style,
    },
    "character_relation_v1": {
        "source_dir": "character_relation",
        "name": "人物关系网络",
        "text_fn": _text_character_relation,
    },
    "dialogue_style_v1": {
        "source_dir": "dialogue_style",
        "name": "势力对话风格",
        "text_fn": _text_dialogue_style,
    },
    "emotion_arc_v1": {
        "source_dir": "emotion_arc",
        "name": "情感弧线",
        "text_fn": _text_emotion_arc,
    },
    "foreshadow_pair_v1": {
        "source_dir": "foreshadow_pair",
        "name": "伏笔配对",
        "text_fn": _text_foreshadow_pair,
    },
    "power_cost_v1": {
        "source_dir": "power_cost",
        "name": "力量体系代价",
        "text_fn": _text_power_cost,
    },
    "power_vocabulary_v1": {
        "source_dir": "power_vocabulary",
        "name": "力量词汇库",
        "text_fn": _text_power_vocabulary,
    },
    "worldview_element_v1": {
        "source_dir": "worldview_element",
        "name": "世界观元素",
        "text_fn": _text_worldview_element,
    },
}


# ==================== 核心函数 ====================


def load_model():
    """加载 BGE-M3 模型（FlagEmbedding）"""
    import os

    os.environ["HF_HOME"] = str(HF_CACHE)
    os.environ["TRANSFORMERS_CACHE"] = str(HF_CACHE)

    from FlagEmbedding import BGEM3FlagModel

    model_path = MODEL_PATH if MODEL_PATH else MODEL_NAME
    device = get_device()
    print(f"[模型] 加载 {model_path} ...")
    model = BGEM3FlagModel(model_path, use_fp16=True, device=device)
    print("[模型] 加载完成")
    return model


def embed_batch(model, texts: List[str]) -> List[List[float]]:
    """批量向量化，返回 dense 向量列表"""
    result = model.encode(texts, batch_size=EMBED_BATCH_SIZE, max_length=512)
    return result["dense_vecs"].tolist()


def ensure_collection(client, collection_name: str) -> bool:
    """复用已有集合或新建（仅 dense 1024维 Cosine）"""
    from qdrant_client.models import VectorParams, Distance, OptimizersConfigDiff

    existing = [c.name for c in client.get_collections().collections]
    if collection_name in existing:
        return False
    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        optimizers_config=OptimizersConfigDiff(indexing_threshold=0),
    )
    print(f"  [创建] collection: {collection_name}（上传期间禁用 HNSW 索引）")
    return True


def _make_payload(item: Dict, embed_text: str) -> Dict:
    """构造 payload，去掉超过500字符的列表字段"""
    payload = {}
    for k, v in item.items():
        if isinstance(v, list):
            if len(json.dumps(v, ensure_ascii=False)) > 500:
                continue
        payload[k] = v
    payload["_embed_text"] = embed_text
    return payload


def sync_dimension(
    client, model, dim_id: str, config: Dict,
    dry_run: bool = False, skip_existing: bool = False,
    upsert_batch: int = UPSERT_BATCH, embed_batch: int = EMBED_BATCH_SIZE,
    max_length: int = 512,
) -> int:
    """同步单个维度，返回已同步条数"""
    source_file = (
        EXTRACTED_OUTPUT_DIR / config["source_dir"] / f"{config['source_dir']}_all.json"
    )

    print(f"\n{'=' * 60}")
    print(f"[同步] {config['name']}  →  {dim_id}")
    print(f"{'=' * 60}")

    if not source_file.exists():
        print(f"  [跳过] 文件不存在: {source_file}")
        return 0

    print(f"  [加载] {source_file}")
    with open(source_file, encoding="utf-8") as f:
        items: List[Dict] = json.load(f)
    total = len(items)
    print(f"  [数据] {total} 条")

    if dry_run:
        print(f"  [DRY-RUN] 预计写入 {total} 条，跳过实际操作")
        return total

    created = ensure_collection(client, dim_id)


    text_fn = config["text_fn"]
    synced = 0
    t0 = time.time()

    from qdrant_client.models import PointStruct

    def _make_texts(batch_items):
        texts = []
        for item in batch_items:
            text = text_fn(item).strip()
            if not text:
                for v in item.values():
                    if isinstance(v, str) and v.strip():
                        text = v[:512]
                        break
            texts.append(text[:512])
        return texts

    def _upsert_with_retry(pts, retries=5, backoff=5):
        """遇到 502/网络错误时自动重试，避免 Qdrant 瞬间抖动导致全程崩溃"""
        for attempt in range(retries):
            try:
                client.upsert(collection_name=dim_id, points=pts, wait=True)
                ids = {point.id for point in pts}
                read = client.retrieve(dim_id, ids=list(ids), with_payload=False, with_vectors=False)
                if {str(point.id) for point in read} != ids:
                    raise RuntimeError("写入后编号核对失败")
                return
            except Exception as e:
                if attempt == retries - 1:
                    raise
                wait = backoff * (attempt + 1)
                print(f"\n  [重试] upsert 失败({e.__class__.__name__})，{wait}s 后重试({attempt+1}/{retries})...")
                time.sleep(wait)

    # 流水线：GPU 算第 N+1 批 embedding 的同时，后台线程上传第 N 批到 Qdrant
    pending_future: Optional[Future] = None
    pending_count = 0

    with ThreadPoolExecutor(max_workers=1) as executor:
        for batch_start in range(0, total, upsert_batch):
            batch = items[batch_start : batch_start + upsert_batch]
            texts = _make_texts(batch)

            result = model.encode(texts, batch_size=embed_batch, max_length=max_length)
            vecs = result["dense_vecs"].tolist()

            if len(vecs) != len(batch):
                raise RuntimeError("编码数量不符，停止本批")
            points = [
                PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, dim_id + json.dumps(item, sort_keys=True, ensure_ascii=False))),
                    vector=vec,
                    payload=_make_payload(item, texts[i]),
                )
                for i, (item, vec) in enumerate(zip(batch, vecs))
            ]

            # 等上一批 upsert 完成后再提交新批（避免 Qdrant 被大量并发压垮）
            if pending_future is not None:
                pending_future.result()
                synced += pending_count
                elapsed = time.time() - t0
                speed = synced / elapsed if elapsed > 0 else 0
                eta = (total - synced) / speed if speed > 0 else 0
                print(
                    f"  [{synced:>6}/{total}] {synced / total * 100:5.1f}%"
                    f"  速度:{speed:.0f}条/s  剩余:{eta / 60:.1f}min",
                    end="\r",
                    flush=True,
                )

            pending_future = executor.submit(_upsert_with_retry, points)
            pending_count = len(batch)

        # 等最后一批完成
        if pending_future is not None:
            pending_future.result()
            synced += pending_count

    # 恢复默认 indexing_threshold，触发 Qdrant 后台构建 HNSW 索引
    from qdrant_client.models import OptimizersConfigDiff
    print(f"\n  [索引] 触发 HNSW 构建（后台异步，不阻塞下一维度）...")
    if created:
        client.update_collection(collection_name=dim_id, optimizer_config=OptimizersConfigDiff(indexing_threshold=20000))

    elapsed = time.time() - t0
    print(f"  [完成] {synced} 条  耗时:{elapsed / 60:.1f}min")
    return synced


def main():
    parser = argparse.ArgumentParser(
        description="将 novel_extracted _all.json 同步到 Qdrant"
    )
    parser.add_argument(
        "--dim",
        choices=list(SYNC_DIMENSIONS.keys()),
        help="只同步指定维度（不指定则同步全部8个）",
    )
    parser.add_argument("--dry-run", action="store_true", help="不实际写入，只统计条数")
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="兼容旧命令，按内容标识合并",
    )
    parser.add_argument(
        "--upsert-batch",
        type=int,
        default=UPSERT_BATCH,
        help=f"每批 upsert 条数（默认 {UPSERT_BATCH}）",
    )
    parser.add_argument(
        "--embed-batch",
        type=int,
        default=EMBED_BATCH_SIZE,
        help=f"embedding 推理 batch size（默认 {EMBED_BATCH_SIZE}，GPU 够用可调大如 64）",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=512,
        help="tokenizer 最大序列长度（默认 512；短文本维度如 power_vocabulary 建议用 128，速度约快 3~5x）",
    )
    args = parser.parse_args()

    from qdrant_client import QdrantClient

    print(f"[连接] Qdrant: {QDRANT_URL}")
    client = QdrantClient(url=QDRANT_URL, timeout=60)

    try:
        client.get_collections()
        print("[连接] OK")
    except Exception as e:
        print(f"[错误] 无法连接 Qdrant: {e}")
        sys.exit(1)

    targets = {args.dim: SYNC_DIMENSIONS[args.dim]} if args.dim else SYNC_DIMENSIONS

    model = None if args.dry_run else load_model()

    total_synced = 0
    t_start = time.time()

    for dim_id, config in targets.items():
        count = sync_dimension(
            client, model, dim_id, config,
            dry_run=args.dry_run,
            skip_existing=args.skip_existing,
            upsert_batch=args.upsert_batch,
            embed_batch=args.embed_batch,
            max_length=args.max_length,
        )
        total_synced += count

    elapsed = time.time() - t_start
    print(f"\n{'=' * 60}")
    print(f"[DONE] 共同步 {total_synced} 条  总耗时 {elapsed / 3600:.1f}h")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
