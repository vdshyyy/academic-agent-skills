---
name: office-word
description: "通用中文 Word 文档（.docx）创建、学术排版与已有文档编辑（读取、修改、批注、修订、插图、三线表、原生 OMML 公式、GB/T 7714 参考文献 + 本机 Word COM 转 PDF 与逐页视觉质检）。Use when the user wants to create, read, edit, or manipulate Word documents (.docx), write course/lab reports, memos, letters, or general academic Word papers. Do NOT use for 数学建模竞赛完整论文成稿链路（含 Claim-Evidence 映射与 W1/W2 质检门禁，请转用 `math-writer`），also do NOT use for PDFs, spreadsheets, Google Docs, or general coding tasks."
license: MIT
---

# 中文 Word 文档创建、学术排版与无损编辑（原生 OMML + 跨平台视觉闭环）

> **边界分流**：普通课程/实验报告、论文草稿或毕业论文排版、日常文档及已有 `.docx` 的读取/修改/批注/修订 → 用本技能；**数模竞赛完整成稿链路**（Claim-Evidence 映射 + W1/W2 门禁）→ 转用 `math-writer`。

## 1. 环境前置检查与核心铁律（先读！）

| 组件 | 环境要求与检查 | 正确用法 |
|---|---|---|
| Node.js + `docx`/`temml`/`fast-xml-parser` | 检查本技能目录下 `node_modules/` 是否存在；**缺失时先执行 `cd <SKILLS_DIR>/office-word && npm install`** | 安装完成后通过脚本路径调用 `scripts/new_doc.js` 或 `scripts/convert_paper.js`，无需全局 `npm install -g docx` |
| Python 3.10+ + `pymupdf` / `lxml` | 用于 XML 校验、三线表/公式插入与 PDF 切页 PNG | 缺失时 `pip install pymupdf lxml python-docx` |
| Word 渲染引擎（双引擎自动路由） | **Windows 装有 Microsoft Word**：默认走原生 COM（100% 忠实于 Word 分页、OMML 公式与目录域刷新）；**macOS / Linux 或无 Word**：`scripts/word_render.py` 自动优雅降级至 LibreOffice (`soffice --headless`) + `pymupdf` | 统一调用 `scripts/word_render.py`，无需手动区分操作系统（可传 `--engine com|libreoffice|auto`） |

**三条铁律：**
1. **绝不污染全局技能目录**：严禁直接修改本技能目录下的 `scripts/new_doc.js` 或往技能目录写 `output.docx`。所有 Markdown 源稿、生成的 `.docx`、临时解包目录和预览图必须写在**用户当前工作区或本次任务目录**。
2. **公式一律走 Word 原生可编辑 OMML**：使用 `$...$`（行内）与 `$$ ... \tag{1} $$`（居中编号块），经 `temml → MathML → OMML` 渲染，严禁拿纯文本或图片凑合公式。
3. **交付前必须走完「XSD 校验 + Word 原生转 PDF + 逐页 PNG 视觉目检」**：确认无公式乱码、无三线表多框线/跨页碎裂、无图片与图注分页分离、目录与页码已刷新。

---

## 2. 按任务选路径（Quick Router）

设技能根目录 `$S = "<SKILLS_DIR>\office-word"`：

### 路径 A：从零写中文课程报告 / 学术论文（最推荐，零代码污染）
1. 在用户工作区写标准 Markdown（支持 `# 标题`、`## 摘要`、`关键词：`、`## 一、...` / `### 1.1 ...`、`**加粗**`、`` `代码` ``、上标引用 `[1]`、行内 `$...$`、单行或多行 `$$ ... \tag{1} $$`、**标准 Markdown 管道表格 `| 列1 | 列2 |`** 自动转国标三线表、`` ![图注](相对路径.png) `` 自动居中插图并绑定下方 `图 X-Y ...` 防分页、`## 参考文献` 下 `[1] ...` GB/T 7714 列表）。
2. 一行命令行直出规范 `.docx`（A4、2.5 cm 页边距、宋体小四正文、黑体标题、Cambria Math 英数、三线表、原生 OMML 公式、自动目录）：
   ```powershell
   node "$S\scripts\new_doc.js" "工作区\report.md" "工作区\report.docx"
   ```
3. 若需要高度定制的复杂版式（多栏、横屏页、封面页、复杂合并单元格），在用户工作区新建自己的 `.js`（通过 `require(path.join(SKILL_DIR, 'node_modules/docx'))` 复用依赖），参考 `references/docx_js_guide.md`。

### 路径 B：读取 / 修改 / 批注 / 修订已有 `.docx`（或 `.doc`）
- **旧版 `.doc` 先转 `.docx`**（通过 `word_render.py` 自动选择 Word COM 或 LibreOffice）：
  ```powershell
  python "$S\scripts\word_render.py" "old.doc" --to-docx "new.docx"
  ```
- **读取纯文本 / 结构**：用 Python `python-docx` 或 `python "$S\scripts\office\unpack.py" input.docx unpacked/` 读 `word/document.xml`。
- **无损修改 / 加批注 / 加修订 / 插三线表 / 插公式**：
  1. 解包：`python "$S\scripts\office\unpack.py" input.docx unpacked/`
  2. 按需编辑 XML（详查 `references/xml_editing_ref.md`），或直接调用内置插槽脚本：
     - 插国标三线表：`python "$S\scripts\table.py" unpacked/ "1-1" "表标题" --headers "列1,列2" --rows "a,b;c,d" --anchor "锚文本"`
     - 插编号 OMML 公式：`python "$S\scripts\formula.py" unpacked/ "E=mc^2" 1 --anchor "锚文本"`
     - 加批注：`python "$S\scripts\comment.py" ...`
  3. 打包：`python "$S\scripts\office\pack.py" unpacked/ output.docx --original input.docx`
- **一键接受全部修订生成干净终稿**：
  ```powershell
  python "$S\scripts\word_render.py" "redlined.docx" --accept-changes "clean.docx"
  ```

---

## 3. 交付前强制质检闭环（Validation + Visual QA）

每次生成或修改 `.docx` 后，按顺序跑完这两步：

```powershell
# 1) OOXML / XSD 严格结构校验（必须 PASSED）
python "$S\scripts\office\validate.py" "工作区\report.docx"

# 2) 本机 Word 自动刷新目录/页码/SEQ域 -> 导出原生 PDF -> PyMuPDF 切页高清 PNG
python "$S\scripts\word_render.py" "工作区\report.docx" --out-dir "工作区\_preview" --dpi 150 --save-updated
```

- 参数 `--save-updated` 会把 Word 刷新好的真实目录页码和域结果回存到 `.docx` 里，用户双击打开 Word 直接就是完整目录，不再显示空目录。
- 随后用 `read_file` **逐页检查** `_preview/page_01.png`, `page_02.png`, ...：
  - 检查标题层级与中英文字体混排（中文黑体/宋体，英数 Cambria Math）；
  - 检查行内与独立 OMML 公式无乱码、无右侧溢出、编号右对齐；
  - 检查三线表仅顶粗/表头下细/底粗三道线，无多余中间横线或竖线，无单行被截断；
  - 检查插入的 `plot-*` / `plot-diagram` 科研图清晰饱满，与图注处于同一页；
  - 检查无大块异常空白页或孤立残行。
- 确认无误后，清理临时 `_preview/` 目录（或按需保留 PDF 一并交付）。

---

## 4. 与本机绘图技能的无缝衔接
- **插入统计图 / 流程图**：优先用 `plot-editorial` / `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network` / `plot-diagram` 输出 **300 DPI 白底 PNG**（183 mm 双栏宽度）。
- 在 Markdown 中直接写（示例路径）：
  ```text
  ![算法整体框架图](figs/framework.png)
  图 1-1 算法整体框架图
  ```
  `new_doc.js` 会自动按 A4 可印宽度（最大 ~14.0 cm）等比居中插入，并开启 `keepNext` 绑定下方图注，避免图与图注分页分离。

---

## 5. 按需参考分卷（不要一次性全读，遇到具体问题再按需查阅）
- **手写 `docx-js` 复杂排版代码（样式、页眉页脚、目录、SEQ 域、多级列表）** → `references/docx_js_guide.md`
- **已有 `.docx` 无损 XML 编辑、修订（Tracked Changes）与批注（Comments）规范** → `references/xml_editing_ref.md`
- **中文学术 Word 排版 11 大经典踩坑与底层修复细节** → `references/md_to_word_pitfalls.md`
- **OMML 公式零静默降级红线**：`scripts/new_doc.js` 与 `scripts/convert_paper.js` 默认均启用 `temml(..., { throwOnError: true })` 并校验 `<merror>`，遇到任意公式解析失败将列出全部错误公式并**以非 0 退出码中止构建**（仅显式传 `--allow-formula-fallback` 时放行）。编写自定义渲染脚本时同样必须遵守此红线，且**严禁对非算符符号（如 `\mathbb{E}`、`\mathcal{F}`）强加 `\nolimits`**（仅对 `\max/\min/\sup/\inf/\lim/\sum/\prod` 等真实大算符使用）。
- **Word 原生可编辑三线学术伪代码框（Algorithm 1 + OMML 公式 + 右对齐 ▷ 注释）** → 需插入算法迭代步骤时，直接用 `docx` 三线表（顶线 1.5pt、标题底线 0.75pt、底线 1.5pt，无竖线）+ 三列（行号右对齐 / 缩进伪代码含加粗关键字与原生 OMML 公式 / 注释右对齐 `▷` 深海青 `#264653`）构建；或需要高清独立图时调用 `../plot-diagram/SKILL.md` 的 `pseudocode` 引擎。
