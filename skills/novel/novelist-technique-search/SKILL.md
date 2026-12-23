---
name: novelist-technique-search
description: "技法检索技能 - 通过BGE-M3混合检索(Dense+Sparse+ColBERT)语义检索创作技法，支持维度/作家过滤。"
---

**章节任务**　需要写法参考且存在已授权的技法来源时检索。给来源和适用边界，不把书摘当本书事实。 以 [主工作流](../novel-workflow/SKILL.md) 的阶段和授权范围为准。下文的独立任务示例不改变章节顺序。不递归启动主流程。


中长篇使用技法卡前，先列出本场不能改的时间、物品和知情边界。卡片只提供写法。比如前文刚发现新刻痕，不能为了制造反差把它写成多年磨损。可以让人物先以为是刚搬椅子时刮的，再听到电话里的同一节奏。

**短篇复审**　短篇修改仅在鉴赏师明确提出技法缺口且提供原句时查询，直修、保留均不查询。用本机 tools/revision_trial.py 读取获准的独立卡库；无匹配不凑建议。不得将检索得分当作采纳理由。

**结构化书库**　作者指定了结构化库时优先读 [技法卡使用说明](../../../docs/技法卡.md)。先选一种写作难题，找场景词，用 tools/story_cards.py 的默认脱敏输出。禁止把私人正文、原始索引或 --local-text 的输出传到外部服务。仅凭两个词不能判断谁做了什么。请作者在本机核对，或由纯本地模型核对。没有证据时只能作为创作假设，回退到例段库，不把模板冒充作者经验。写手分别给出采用和不用该技法的处理，主笔选择后指出改动位置和副作用。

**只读检索顺序**　先确认作品允许使用的库，课堂只用本人练习库。远端助手或无法确认推理位置时，禁止读取私人片段或执行会把原文返回对话的查询，由作者本机运行后提供概括。仅在完全本地且作者已指定例段库时，用项目 Python 运行 `python tools/story_evidence.py "作者指定的索引文件" 人物词 动作词 物件词`，不猜路径。未指定时走授权的 HybridSearchManager.search_technique。看返回的 collection、source_file、examples，旧点无 examples 时只用 content。不同库的原始分不能当统一概率。无库就说明缺口，不擅自建库。

命中只是候选。读例段后用自己的话给主笔“人物面临什么压力 → 做了什么动作 → 读者因此知道什么”，带书 ID、记录号和例号或向量点 ID。先检查人物关系和因果是否适配，最多选两条。禁止把私人例段发给外部服务或整段放入作品。主笔对照原稿与候选稿，指出保留或舍弃的具体原因。详见 [本地例段检索](../../../docs/本地例段检索.md)。

**短篇模式**　短篇以创作难点作查询，优先返回一条相关命中及来源、适用条件和可能副作用。交主笔试写，并比较使用前后的具体句子。无关结果明确弃用，不编造命中。

**仅限《第十三张借书证》实训**　先核对课堂配置。查询失败给出真实错误和一项复查操作，不自行换库或重建。 不得猜测实测值或用课堂样书冒充自选实验。见[本机记录](../../../docs/实训一_自选书与本机记录.md)。

**实训一优先规则**　遇到《第十三张借书证》时，先读 docs/实训一_从网上找书到多智能体写作.md。项目技能名为 zhongshengjie- 加上 skills/novel 下的目录名。没有原生技能入口就直接读取对应 SKILL.md，注明顺序执行。只读练习资料，只由主助手经学生确认更新五份作业。不得套用下文作者项目的固定路径、私人记忆、全库同步、角色设定或自动归档。先确认临时参考、提案或入库范围，默认只参考。写作中途保存场景、末句、待定选择，返回后逐项核对，定稿后只给建议。


# [N18d 2026-04-19] P0-4 清理:已核验无死引用,纳入 N18 范围
# 技法检索技能 (BGE-M3 混合检索版)

## 功能说明

通过 BGE-M3 混合向量检索创作技法，实现：
- **三路混合检索**：Dense(语义) + Sparse(关键词) + ColBERT(精细匹配)
- **两阶段流程**：Dense+Sparse召回 → ColBERT重排
- **高精度匹配**：比单一Dense检索质量提升15-20%
- **多维度过滤**：按维度、作家过滤

---

## 技术架构

```
查询文本 → BGE-M3编码 → Dense向量 + Sparse向量 + ColBERT向量
                            ↓
                    Dense + Sparse 并行召回 (RRF融合)
                            ↓
                    ColBERT 重排 Top-K
                            ↓
                        返回结果
```

---

## 依赖安装

```bash
pip install qdrant-client FlagEmbedding
```

---

## 初始化向量数据库

仅维护者明确授权更新手工技法库时使用以下命令。普通检索、首次使用或零命中均不得自动同步。

```bash
# 在项目根目录下运行
python -m modules.knowledge_base.hybrid_sync_manager --sync technique
```

---

## 检索接口

### Python API

```python
from modules.knowledge_base.hybrid_search_manager import HybridSearchManager

search = HybridSearchManager()

# 混合检索（自动 Dense + Sparse + ColBERT）
results = search.search_technique(
    query="战斗代价描写",
    top_k=5
)

for result in results:
    print(f"技法: {result['name']}")
    print(f"维度: {result['dimension']}")
    print(f"作家: {result['writer']}")
    print(f"相似度: {result['score']:.4f}")
    print(f"内容: {result['content'][:200]}...")
```

### 按维度过滤

```python
results = search.search_technique(
    query="代价设计",
    dimension="战斗冲突维度",
    top_k=5
)
```

### 禁用重排（更快，但精度略低）

```python
results = search.search_technique(
    query="血脉体系",
    top_k=10,
    use_rerank=False  # 仅 Dense + Sparse
)
```

### 切换权重预设

```python
# 通用场景（默认）
search.set_weight_preset("general")  # dense=0.2, sparse=0.4, colbert=0.4

# 偏语义场景
search.set_weight_preset("semantic")  # dense=0.5, sparse=0.2, colbert=0.3

# 偏精确匹配
search.set_weight_preset("exact")  # dense=0.2, sparse=0.6, colbert=0.2

# 仅Dense（最快）
search.set_weight_preset("dense_only")  # dense=1.0
```

---

## 命令行使用

```bash
# 检索技法
python -m modules.knowledge_base.hybrid_search_manager \
    --query "战斗代价描写" \
    --type technique \
    --top-k 5

# 按维度过滤
python -m modules.knowledge_base.hybrid_search_manager \
    --query "代价设计" \
    --type technique \
    --dimension "战斗冲突维度"

# 禁用重排
python -m modules.knowledge_base.hybrid_search_manager \
    --query "血脉体系" \
    --type technique \
    --no-rerank

# 显示统计
python -m modules.knowledge_base.hybrid_search_manager --stats
```

---

## 返回数据结构

```python
{
    "id": 123,
    "name": "历史纵深构建",
    "dimension": "世界观维度",
    "writer": "苍澜",
    "source_file": "02-世界观维度.md",
    "source_title": "世界观维度技法",
    "content": "技法完整内容...",
    "word_count": 1500,
    "score": 0.85  # 相似度分数，越高越相关
}
```

---

## 与旧版对比

| 特性 | 旧版 (ChromaDB) | 新版 (BGE-M3 + Qdrant) |
|------|-----------------|------------------------|
| 检索模式 | 单一Dense | Dense + Sparse + ColBERT |
| 嵌入模型 | MiniLM (384维) | BGE-M3 (1024维) |
| 向量库 | ChromaDB | Qdrant |
| 质量提升 | baseline | +15-20% |
| 多语言支持 | 一般 | 优秀 (100+语言) |

---

## Collection 配置

新 Collection 名称：
- `novel_settings_v2` - 小说设定
- `writing_techniques_v2` - 手工与对话技法
- `writing_techniques_batch_v1` - 批量提炼的电子书技法
- `case_library_v2` - 标杆案例

向量配置：
```python
{
    "dense": VectorParams(size=1024, distance=COSINE),
    "colbert": VectorParams(size=1024, multivector_config=MAX_SIM),
    "sparse": SparseVectorParams()
}
```

---

## 集成示例

### Generator 阶段

```python
def generator_with_technique(task_type: str, content_hint: str):
    from modules.knowledge_base.hybrid_search_manager import HybridSearchManager
    
    search = HybridSearchManager()
    
    results = search.search_technique(
        query=f"{task_type} {content_hint}",
        dimension=task_type_to_dimension(task_type),
        top_k=3
    )
    
    return results

def task_type_to_dimension(task_type: str) -> str:
    mapping = {
        "世界观设定": "世界观维度",
        "势力构建": "世界观维度",
        "血脉体系": "世界观维度",
        "伏笔埋设": "剧情维度",
        "悬念设计": "剧情维度",
        "人物出场": "人物维度",
        "战斗场景": "战斗冲突维度",
        "氛围渲染": "氛围意境维度",
    }
    return mapping.get(task_type, None)
```

### Evaluator 阶段

```python
def evaluator_with_technique(scene_type: str, dimensions: List[str]):
    from modules.knowledge_base.hybrid_search_manager import HybridSearchManager
    
    search = HybridSearchManager()
    
    techniques = []
    for dim in dimensions:
        results = search.search_technique(
            query=f"{scene_type} {dim}",
            dimension=dim,
            top_k=2
        )
        techniques.extend(results)
    
    return techniques
```

---

## 维护

### 更新技法笔记后

```bash
# 仅供授权维护，不作为检索步骤
python -m modules.knowledge_base.hybrid_sync_manager --sync technique
```

### 查看检索统计

```bash
python -m modules.knowledge_base.hybrid_search_manager --stats
```

---

## 文件说明

```
项目根目录/
├── .vectorstore/
│   └── bge_m3_config.py              # BGE-M3 配置
└── modules/knowledge_base/
    ├── hybrid_sync_manager.py        # 混合同步管理器
    └── hybrid_search_manager.py      # 混合检索管理器
```

---

## 性能优化建议

| 场景 | 推荐配置 |
|------|----------|
| 快速检索 | `use_rerank=False` + `preset="dense_only"` |
| 高质量检索 | `use_rerank=True` + `preset="general"` |
| 精确匹配 | `use_rerank=True` + `preset="exact"` |
| 大批量查询 | 先 Dense 召回，批量 ColBERT 重排 |