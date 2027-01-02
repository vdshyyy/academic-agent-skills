# 参考资料导航

本目录采用渐进式加载。先确定当前阶段，只读取对应角色入口；遇到具体任务再读取一份或少量参考文件。

## 根目录

- `SKILL_ROOT`：本仓库根目录，只读。
- `PROJECT_ROOT`：用户项目目录，所有产物写入这里。

任何参考文档中的相对路径均以其所属 `SKILL.md` 目录为基准。角色文档通过 `../../..` 回到 `SKILL_ROOT`。

## 三角色

| 阶段 | 入口 | 固定交付物 |
|---|---|---|
| 建模分析 | `roles/建模手/SKILL.md` | `题目分析报告.md`、`术语表格.md` |
| 代码实现 | `roles/编程手/SKILL.md` | Python/MATLAB 代码、结果表格、三类各至少 3 张且覆盖全部子问题的候选图、至少 1 幅总体建模流程图、复现清单 |
| 论文撰写 | `roles/论文手/SKILL.md` | 默认交付 `完整论文.docx`；用户显式要求时同时交付 LaTeX 源码项目与编译 PDF |

## 按任务加载

| 任务 | 读取 |
|---|---|
| 选模型 | `roles/建模手/references/建模设计理论.md` |
| 查具体算法 | `算法索引.md`，再读取一个匹配的 `../assets/*.md` |
| Python/MATLAB 实现 | `roles/编程手/references/工作流程.md` |
| MATLAB 工具箱与出图 | `roles/编程手/references/MATLAB规范.md` |
| 科研绘图与审美避坑 | `../../plot-editorial/SKILL.md` 与 `../../plot-editorial/references/pitfalls_and_qa.md` |
| 独立视觉终检 | `../../plot-inspector/SKILL.md` |
| Subagent 调度与阶段质检 | `Subagent调度.md` |
| 真实竞赛、截止时间与最终提交 | `交付与截止时间协议.md` |
| 论文结构 | `roles/论文手/references/章节模板.md` |
| Word 格式 | `roles/论文手/references/论文格式规范.md` |
| LaTeX 格式 | `roles/论文手/references/LaTeX格式规范.md` |

## 工具与架构分工说明

| 工具 | 入口 | 职责边界 |
|---|---|---|
| 科研可视化与流程图 | `../../plot-editorial/SKILL.md` / `../../plot-sci/SKILL.md` / `../../plot-ml/SKILL.md` / `../../plot-diagram/SKILL.md` | 常规/顶刊/ML/多元/网络/学术图 |
| 独立视觉审校 | `../../plot-inspector/SKILL.md` | 跨场景多模态读图终检 |
| 双引擎论文搜索 | `../tools/paper_search/GUIDE.md` | OpenAlex + AnySearch 文献核验（静默子工具，非独立顶层 Skill） |
| Word 原生排版与校验 | `../../office-word/SKILL.md` 与 `../scripts/paper_tools/paper_format.py` | 常规 Markdown → Word 与格式校验 |
| LaTeX 编译与 LaTeX→Word 转换 | `../tools/latex/GUIDE.md` 与 `../scripts/paper_tools/equations.py` | `equations.py` **仅用于 Pandoc LaTeX→Word 双向转换与哈希核验**；常规 Word 写作一律走 `office-word` |

> **按需加载设计说明**：`../assets/` 下的 7 份大部头算法参考手册刻意独立于 `SKILL.md` 存放，仅在建模或编程阶段查具体算法时按需读取，日常零常驻上下文 Token 占用；核心脚本采用单文件零安装直跑设计，降低跨环境部署门槛。

外部论文只在确有需要时搜索和读取，并保留来源。
