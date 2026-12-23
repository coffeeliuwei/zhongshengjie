---
name: zhongshengjie-novelist-shared
description: "众生界项目内使用。每次创作先统一时间、视角、人物知情范围和场景约束。只返回本书适用的规则。"
---

# zhongshengjie-novelist-shared

每次创作先统一时间、视角、人物知情范围和场景约束。只返回本书适用的规则。

读取 [项目工作流定义](../../../skills/novel/novelist-shared/SKILL.md)（从项目根目录读 `skills/novel/novelist-shared/SKILL.md`）。只处理当前任务，按主工作流分工返回结果。不在其他目录执行脚本。 忽略旧例中的私人路径、全局记忆和默认数据库。读取失败明确说明，不能假称已调用。
