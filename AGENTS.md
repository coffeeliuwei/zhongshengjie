# 众生界 Codex 协作规范

**实训一提交**　五份必交。技术实践 50 分、命题创作 20 分、[05 自由创作](docs/实训一_自由创作.md) 30 分。先让学生自己提出另一个故事，05 为同一部小说连续至少 30 章，合并在 05 一个文件里，走中长篇接力流程，不能把命题稿换名充数。加载 skills/novel/novel-workflow/SKILL.md 和 skills/novel/course-long.md。在对话中引导学生，助手调用工具，学生亲自确认，不能代填或伪造。

**实训一命题小说要求**　按[三章写作要求](docs/一阶段实训考核_第十三张借书证.md#story)逐章衔接。02 与 04 各保留完整三章。04 正文共 3000～4500 字，每章至少 800 字。核对 03 的三处引文与跨章复核。

**实训一本机记录**　先读 [自选书与本机记录](docs/实训一_自选书与本机记录.md)。正式作业须由学生亲自从网上下载电子书并注明公开下载页面，样书只跟练。提醒本人按第 2～7 次课分别截六张图，放在五份原稿旁的 images 目录，使用相对路径，严禁代造截图。使用 tools.book_lab --personal 生成实测摘要，不手填或伪造 personal.json。没运行就说明卡点，打包后读回 ZIP，提醒核对命中和定稿对应句。

**实训一优先规则**　遇到《第十三张借书证》时，先读 docs/实训一_从网上找书到多智能体写作.md。项目技能名为 zhongshengjie- 加上 skills/novel 下的目录名。课堂请求匹配项目技能时，先用 Skill 工具加载对应入口，再用 Read 直接读取原文。尤其是“临时参考”“分析片段技法”“借鉴悬念”也要先调用 zhongshengjie-novel-inspiration-ingest，只做分析，不自动归档。工具不可用时才直接读规则，说明未调用技能。只读练习资料，只由主助手经学生确认更新五份作业。不得套用下文作者项目的固定路径、私人记忆、全库同步、角色设定或自动归档。先确认临时参考、提案或入库范围，默认只参考。写作中途保存场景、末句、待定选择，返回后逐项核对，定稿后只给建议。


## 《第十三张借书证》写作派工

学生说“按项目写”时先用 skill 加载 zhongshengjie-novel-workflow 和 zhongshengjie-novelist-shared，并读入口指向的原文。默认比较两位写手，学生点名或指定数量时以学生要求为准。仅问安装、知识库或单纯查资料时无需派工。

每位写手单独发起一次 task，传入相同的场景和证据。任务里明确写“先用 skill 加载自己的 zhongshengjie-novelist-英文名 与 zhongshengjie-novelist-shared，再只读对应 skills/novel 下两份 SKILL.md，按专长试写。返回两份规则的实际路径和候选。禁止改文件或读私人资料”。把英文名替换为苍澜 canglan、玄一 xuanyi、墨言 moyan、剑尘 jianchen、云溪 yunxi 中对应的一项。不要把禁止写文件误写成禁止读取技能。

核对独立返回、工具调用和规则来源，未加载的补派一次。无法查看子任务轨迹就标注未核验。只有文件读取时标明手动读规则，不能派工时按技能顺序试写。合稿说明采纳的两处细节。要求鉴赏、评估时分别加载 novelist-connoisseur、novelist-evaluator 的项目技能并读原文。

## 开始开发

- 在当前仓库根目录工作。先检查 Git 分支、暂存区和未跟踪文件。沿用本项目在 `master` 上开发的约定，创建分支、提交和推送由作者决定。沟通、文档和提交说明使用中文。
- 从 [README.md](README.md) 了解项目，从 [docs/PROJECT_SKELETON.md](docs/PROJECT_SKELETON.md) 查看相关目录，再核对实际代码和测试。本机若有 `docs/系统架构.md` 和 `docs/opencode_dev_protocol_20260420.md`，查阅本次任务相关章节。这两份文档随原工作目录保存。发现差异时，指出文档与实现的具体位置。
- 将正文、设定、总大纲、章节大纲、创作技法、章节经验和工作流状态视为用户资产。修改前确认任务覆盖对应数据。保留已有审计报告、分析脚本和其他本地成果。

## 工作流和代码入口

| 用户任务 | 项目入口 |
| --- | --- |
| 收集、分析或落库用户提供的写作素材 | [信息储备工作流](skills/novel/novel-inspiration-ingest/SKILL.md) |
| 写作、续写或按场景审核章节 | [章节创作工作流](skills/novel/novel-workflow/SKILL.md) |
| 批量提炼外部小说库 | [批量提炼 CLI](tools/batch_extract.py) |

- Codex 项目技能位于 `.agents/skills/zhongshengjie-*/`，定义正文位于 `skills/novel/`。在本仓库按项目内定义执行。写手、鉴赏师和评估师按章节工作流规定的阶段及分工工作。纯工程任务按开发流程处理。
- CLI 入口为 `python -m core`。配置读取走 `core/config_loader.py`，对话路由在 `core/conversation/`，灵感引擎在 `core/inspiration/`，统一检索在 `core/retrieval/`，知识库的检索和同步实现在 `modules/knowledge_base/`。项目路径、向量服务、集合和设备按现有配置读取。
- 改动文件、导入、配置或 LSP 规则时核对实际引用与扫描边界。遇到可选依赖时，先检查导入保护和对应测试。

## 数据与交付

- 同步、重建或清理 Qdrant 前，确认任务授权、目标实例和集合。测试用临时数据目录或隔离集合。技法同步入口见 `modules/knowledge_base/hybrid_sync_manager.py`，旧的 `python -m core kb --sync technique` 已停用。
- 密钥由本机环境或私有配置提供。报告和日志仅记录配置项名称、检查结果和必要的脱敏信息。项目当前的本机路径通过 `config.json` 解析，避免在代码中新增硬编码路径。
- 使用现有 Python `python13` 环境。修改代码时先跑聚焦测试，再跑同域测试，最后按影响范围执行全量回归及结果判定。分阶段日志写入 `docs/m7_artifacts/`，记录退出码、通过数、跳过项和失败项。涉及数据库、模型和云端服务时，分别记录实际验证范围。
- `docs/PROJECT_SKELETON.md` 的自动更新取决于本机 Git 钩子和 `tools/gen_skeleton.py`。执行前核对其存在性和行为。云端实施计划中的部署进度以实际代码、部署记录或联调结果为准。
