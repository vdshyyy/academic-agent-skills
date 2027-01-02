# 架构取舍与设计说明（Architecture & Design Trade-offs）

> 本文档正面回答开源评审与用户最常提出的 5 个架构疑问：**为什么有些地方看起来不像传统 Python SDK / Web 工程，而在 Agent Skills 场景下恰恰是刻意换取更高实用性的核心优势？** 同时坦诚列出每一项取舍的代价与我们用来兜底的工程护栏。

---

## 一、核心取舍对比总表

| 外观特征 | 传统软件包常见做法 | 本仓库刻意选择 | 为什么在 Agent Skills 场景下是优点 | 代价与我们的兜底护栏 |
|---|---|---|---|---|
| **1. 核心 CLI 为 1200–1500 行单文件**（`stat_suite.py` / `plot_cli.py` / `academic_diagrams.py`） | 拆分为 20+ 子模块 + `pyproject.toml` + `pip install -e .` | **单脚本零安装直跑** | Agent 与用户常按 profile **只拷贝单个技能**（如只装 `stat-viz`）或在任意工作目录直接 `python path/to/script.py`。拆包极易在跨目录、多虚拟环境或沙箱 Agent 下触发 `ModuleNotFoundError`；单文件实现 **100% 便携、零 `PYTHONPATH` 依赖**。 | 维护者阅读单个文件偏长 → 用 **40+ 项真值与红队回归单测 + 双平台 CI** 锁死行为边界，把工程复杂度留在维护侧、把零配置红利留给使用者。 |
| **2. 多引擎外部依赖栈**（Python + Node.js + Chrome/Edge + Office/LibreOffice） | 纯 Python 一把梭（`python-docx` + Matplotlib 画流程图） | **按学术交付质量选最稳引擎 + 分组解耦** | ① 纯 `python-docx` 无成熟 LaTeX→OMML 引擎，手拼 XML 极易缺宏或损坏 `.docx`；Node.js `temml + docx` 换来 `throwOnError: true` 硬拦截与 **300+ 原生可编辑 Word 公式**。<br>② Matplotlib 排复杂中文架构图/伪代码框极丑且字号不可控；HTML/SVG + 宿主自带 Chrome/Edge（免装驱动）换来 **A4 15 cm 物理字号自检**。<br>③ Windows 走 Office COM 才能 100% 忠实于评审电脑的 Word OMML 与目录域分页。 | 首次装全套步骤偏多 → 用 **`install_skills.py --profile`** 按需分组（仅做统计/画图**无需 Node.js 与 Office**），配零依赖 `doctor.py` 一键体检 + macOS/Linux LibreOffice 优雅降级。 |
| **3. `office-ppt-tpl` 不内置 21 套二进制 `.pptx` 模板** | 把 100+ MB 模板一起塞进 Git 仓库 | **只保留 MIT 引擎源码与版式说明** | ① 守住 **纯 MIT 开源合规红线**（不重新分发含非商用限制的第三方素材）；<br>② 仓库保持轻快可秒拉（免膨胀 100+ MB）；<br>③ 完整提供 `compute_capacity.py` + `build_pptx.py` + `render_slides.py` 适配用户自有 `.pptx`，零模板场景由 `office-ppt-free` 无缝兜底。 | 首次打开 `office-ppt-tpl` 模式 A 需先放自有 `.pptx` → README 与 `SKILL.md` 均显式写明边界，避免预期落差。 |
| **4. `viz_core.py` 与 `editorial_viz.py` 分层并存** | 强行合并为一个 2500 行超级文件 | **共享底座 + 杂志叙事皮肤层** | `viz_core.py` 是 5 大 `plot-*` 共享底座（顶刊栏宽、灰度线型、统一 6 套色板与缺字/美学机械 QA **单一事实源**）；`editorial_viz.py` 是《经济学人》杂志叙事风专用皮肤层（三段式彩色高亮版头、暖米白/暗黑卡片、长尾聚合），且字体解析与 QA 已全部代理回 `viz_core.py`，并非重复造轮子。 | 需同步维护两层接口 → `smoke_plot_templates.py --all` 每次 CI 全量跑 54 套模板并强制 `warns=0` 验收。 |
| **5. 数模四巨头流程门禁偏重**（`M1/P1/P2/W1/W2` + 冻结账本 + 进度快照） | 30 行轻提示词让 AI 自由发挥 | **单步轻用 + 长程重护栏分流** | **日常单步任务绝不走这套协议**（直接单调 `stat-clean` / `stat-test` / `plot-editorial` / `office-word`，各 50–100 行极轻）；只有 72 小时数模竞赛/长篇毕设才进入 `math-*`，而超长对话最致命的痛点就是**上下文压缩失忆、前后文数字打架、AI 编数**，冻结账本 + 进度快照 + 单门禁最多打回 1 轮恰是实战救命防线。 | 课程小作业可能嫌重 → 内置**三层规则分级**（`[科学红线]` / `[工程基线]` / `[视觉与篇幅可覆写]`），显式允许轻量课程报告跳过冗余门禁。 |

---

## 二、同样刻意保留的 2 项独立职责边界

1. **`math-shared/scripts/paper_tools/equations.py` vs `office-word/scripts/new_doc.js`**
   - 常规从 Markdown 撰写中文 Word 论文一律走主力 `office-word`（`new_doc.js` + `temml`）；
   - `equations.py` **专司 Pandoc LaTeX → Word OMML 双向转换及 `.conversion.json` 哈希核验**，解决“已有完整 LaTeX 主稿需同步交付 Word 初稿”的场景，二者职责互补不混用。
2. **`skills/math-shared/assets/` 的 7 份算法参考手册**
   - 刻意以独立只读 Markdown 存放于 `assets/` 并由 `算法索引.md` 按需路由，不塞进任何 `SKILL.md`，日常零常驻上下文 Token 消耗；建模或编程需要查某类算法细节时才加载单份文件。

---

## 三、为什么不急于把 `new_doc.js` 重写为第三方 Markdown AST 引擎？

- 当前 `new_doc.js` 面向的是**学术论文受控 Markdown 子集**（标题层级、摘要/关键词、三线表、块级/行内 OMML 公式、GB/T 7714 文献、代码块、引用、有序/无序列表与货币 `$` 保护），已经在 CI 中通过：
  - 全部红队边界单测（含管道表内 `|y_i - \hat{y}_i|` 绝对值公式、加粗包公式、货币 `$100`、离线 OOXML XSD）；
  - 12,700+ 中文字、**303 个原生 Word OMML 公式**的实战 PDE 完整论文端到端验收。
- 在当前稳定链路下仓促重写解析器反而容易引入公式定界符与中文题注的新回归；待后续大版本（`v4.0`）若需支持复杂嵌套表格或脚注语法，再作为独立架构专项平滑迁移。
