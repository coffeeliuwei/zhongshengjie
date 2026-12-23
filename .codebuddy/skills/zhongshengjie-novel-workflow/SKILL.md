---
name: zhongshengjie-novel-workflow
description: "众生界项目内使用。独立短篇创作、短篇审稿、05 自由创作与长篇章节工作流 - 单入口自动执行全流程，硬性约束秒级检测，循环到通过阈值。基于Anthropic Harness设计，逐场景创作。"
---

# zhongshengjie-novel-workflow

从仓库根目录读取 [项目工作流定义](../../../skills/novel/novel-workflow/SKILL.md)（`skills/novel/novel-workflow/SKILL.md`），按当前任务相关的步骤、约束和阶段执行。其他写手及流程定义从同一目录加载。涉及工具命令时，使用当前助手会话和仓库提供的等效入口。

实训一 05 自由创作、30 章作业开书或续写，先读 skills/novel/novel-workflow/SKILL.md 开头的课堂分流，再完整读 skills/novel/course-long.md。按本轮实际阶段调用本机工具和相应角色技能，等待作者选择。不要展开无关的全库流程。

仅独立短篇先用 Read 读取原文前 12 行，再直接读 skills/novel/short-story.md，不必载入长篇阶段全文。入口不是原文。请从打开的项目根目录直接用 Read 读取 `skills/novel/novel-workflow/SKILL.md`。搜索没有结果时仍要尝试直接读取。若读取失败，请报告路径，不要用入口替代原文。
