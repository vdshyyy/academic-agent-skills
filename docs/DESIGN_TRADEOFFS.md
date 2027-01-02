# 架构取舍与设计说明（Architecture & Design Trade-offs）

> 本文档正面回答开源评审与用户最常提出的 8 个架构疑问：**为什么有些地方看起来不像传统 Python SDK / Web 工程，而在 Agent Skills 场景下恰恰是刻意换取更高实用性的核心优势？** 同时坦诚列出每一项取舍的代价与我们用来兜底的工程护栏。

---

## 一、核心取舍对比总表

| 外观特征 | 传统软件包常见做法 | 本仓库刻意选择 | 为什么在 Agent Skills 场景下是优点 | 代价与我们的兜底护栏 |
|---|---|---|---|---|
| **1. 核心 CLI 为 1200–1500 行单文件**（`stat_suite.py` / `plot_cli.py` / `academic_diagrams.py`） | 拆分为 20+ 子模块 + `pyproject.toml` + `pip install -e .` | **脚本直接运行** | Agent 与用户常按 profile **只拷贝单个技能**（如只装 `stat-viz`）或在任意工作目录直接 `python path/to/script.py`。拆包极易在跨目录、多虚拟环境或沙箱 Agent 下触发 `ModuleNotFoundError`；保留脚本入口，统计与预测模块通过同级目录复用 `regression_design.py` 和 `workbench_io.py`。 | 维护者阅读单个文件偏长 → 用 **40+ 项真值与红队回归单测 + 双平台 CI** 锁死行为边界，把工程复杂度留在维护侧、把零配置红利留给使用者。 |
| **2. 多引擎外部依赖栈**（Python + Node.js + Chrome/Edge + Office/LibreOffice） | 纯 Python 一把梭（`python-docx` + Matplotlib 画流程图） | **按学术交付质量选最稳引擎 + 分组解耦** | ① 纯 `python-docx` 无成熟 LaTeX→OMML 引擎，手拼 XML 极易缺宏或损坏 `.docx`；Node.js `temml + docx` 换来 `throwOnError: true` 硬拦截与 **300+ 原生可编辑 Word 公式**。<br>② Matplotlib 排复杂中文架构图/伪代码框极丑且字号不可控；HTML/SVG + 宿主自带 Chrome/Edge（免装驱动）换来 **A4 15 cm 物理字号自检**。<br>③ Windows 走 Office COM 才能 100% 忠实于评审电脑的 Word OMML 与目录域分页。 | 首次装全套步骤偏多 → 用 **`install_skills.py --profile`** 按需分组（仅做统计/画图**无需 Node.js 与 Office**），配零依赖 `doctor.py` 一键体检 + macOS/Linux LibreOffice 优雅降级。 |
| **3. 视觉成图画廊内嵌 Git 仓库（~14 MB 中约 ~10 MB 为实拍 PNG）** | 外部图床托管或独立 `assets` 分支引用 URL | **把高审美成图画廊直接留在仓库内** | 本套件核心招牌之一是 54 套离线科研绘图与真实竞赛成图审美。画廊随仓库版本化存放可保证 **零外链失效、离线可看、fork 完整呈现**；配合 `README` 推荐的 `git clone --depth=1`，浅克隆仅需数秒即可完成。 | 工作区静态图片体积占比高于纯代码库 → 严格经 PNG 压缩瘦身且只在新增重大模板/示例时更新，避免日常高频覆盖膨胀历史。 |
| **4. `viz_core.py` 与 `editorial_viz.py` 分层并存** | 强行合并为一个 2500 行超级文件 | **共享底座 + 杂志叙事皮肤层** | `viz_core.py` 是 5 大 `plot-*` 共享底座（顶刊栏宽、灰度线型、统一 6 套色板与缺字/美学机械 QA **单一事实源**）；`editorial_viz.py` 是《经济学人》杂志叙事风专用皮肤层（三段式彩色高亮版头、暖米白/暗黑卡片、长尾聚合），且字体解析与 QA 已全部代理回 `viz_core.py`，并非重复造轮子。 | 需同步维护两层接口 → `smoke_plot_templates.py --all` 每次 CI 全量跑 54 套模板并强制 `warns=0` 验收。 |
| **5. 数模四巨头流程门禁偏重**（`M1/P1/P2/W1/W2` + 冻结账本 + 进度快照） | 30 行轻提示词让 AI 自由发挥 | **单步轻用 + 长程重护栏分流** | **日常单步任务绝不走这套协议**（直接单调 `stat-clean` / `stat-test` / `plot-editorial` / `office-word`，各 50–100 行极轻）；只有 72 小时数模竞赛/长篇毕设才进入 `math-*`，而超长对话最致命的痛点就是**上下文压缩失忆、前后文数字打架、AI 编数**，冻结账本 + 进度快照 + 单门禁最多打回 1 轮恰是实战救命防线。 | 课程小作业可能嫌重 → 内置**三层规则分级**（`[科学红线]` / `[工程基线]` / `[视觉与篇幅可覆写]`），显式允许轻量课程报告跳过冗余门禁。 |
| **6. 面向中文统计学/数模与 Windows Word COM 深度打磨（并精简移除 PPT 模块）** | 做成“中英全能 + Word/PPT/PDF 全家桶”大杂烩 | **聚焦核心四件套（18+2）：统计 + 科研绘图 + 中文 Word 论文 + 数模** | ① 把精力集中在最硬核、最容易出差异化的中文统计学与科研工作流：`office-word`（`new_doc.js`）专为中文论文结构（`## 摘要`、中文层级编号、GB/T 7714、中文三线表与原生 OMML 公式）和 Windows 原生 Word COM 分页/目录域深度调优；② 英文论文（如美赛 MCM/ICM）另有 `math-shared` LaTeX 链路承接；③ 主动移除开源版受模板素材版权限制而体验割裂的 PPT 模块，确保留在仓库里的 18 个活跃技能 **100% 纯 MIT 且零残缺开箱可用**。 | macOS/Linux 无 Word COM，且 `new_doc.js` 不自动识别英文 `## Abstract` → `word_render.py` 自动优雅降级至 LibreOffice + PyMuPDF；英文稿件推荐走 `math-shared` LaTeX 模板。 |
| **7. `stat_suite.py` 不硬塞 LMM/GLMM、贝叶斯 MCMC、高维统计或经管面板/DID/IV** | 试图做一个覆盖全学科统计软件的超级黑盒命令行 | **只把“标准化、高复现、易踩前提坑”的 10 大基础与时序诊断锁进 CLI** | ① `stat_suite.py` 聚焦统计学本科/实证最高频且口径标准的 10 大检验（含双检平稳性 `ts-diag`），每一条都能做严格解析真值对拍与退化门禁；② 随机斜率 LMM、贝叶斯先验/似然与 $\hat{R}$/ESS 诊断、高维惩罚或复杂计量因果识别高度依赖具体问题手工建模，**硬塞成死板命令行黑盒既违背统计学精神又极易产生误用**。 | 进阶模型需在项目脚本中按需编写 → 上下游仍可无缝复用 `stat-clean` 防泄漏审计、`plot-diagram`（DAG/MCMC 伪代码框）、`plot-*` 出版图与 `audit_paper.py` 数值冻结核验。 |
| **8. `new_doc.js` 不试图一键套用各高校自定义 `.docx` 毕设封面/奇偶页眉/复杂合并表头母版** | 写庞杂的母版样式逆向引擎强行覆盖所有高校 Word 模板 | **受控 Markdown 直出规范核心章节 + 路径 B 无损局部编辑** | 全国数百所高校的毕设母版在封面字体、奇偶页眉、多级合并表头与装订线规则上各不相同；强行用通用脚本硬改第三方复杂 `.docx` 母版极易破坏样式继承或引出 XML 兼容灾难。正确分工是：`new_doc.js` 秒出带原生 OMML 公式与国标三线表的核心实证章节，终稿再按校方母版贴入封面/页眉或用路径 B（`unpack/pack`）局部无损修改。 | 正式毕设终稿需在学校官方模板里做最后一步合装 → 换来常规课程论文、实证报告与数模竞赛论文 **100% 稳定零崩坏、离线 OOXML XSD 全通过**的极高下限。 |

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


## v4.0 研究流程的边界

- `stat-ml` 采用固定模型和共享折次，避免把调参优势混入模型比较。需要超参数优化时，在开发集内建立内层选择流程，最终测试集继续隔离。线性 SHAP 是在编码后空间的干预式分解，不能挪给其他模型。
- `stat-survey` 将筛查和剔除分开。题本、计分方向与维度须有外部依据。因子分析以连续近似为前提，复杂抽样设计、有序分类专用估计和跨群等值性需另行建模。
- `stat-research` 可以复核附件、切分和预测指标。原始数据指纹按文件字节比较，即使只是重新保存 CSV 也需重新确认来源。不同文件可能包含相同受试者，识别策略也需要人工评判。
