# python-pptx 做 PPT 的实操手册

工具是 `scripts/pptx_build.py`：喂一份 JSON，出一份 `.pptx`。
**不手写 OOXML、不拼 XML、不改模板文件。** 版式、字号、间距都由脚本算。

配合 `scripts/scan.py`：一个扫 AI 味，一个列形状。

---

## 基本节奏

```bash
# 1. 写 spec.json（整个稿子一次写完）
# 2. 生成
python scripts/pptx_build.py spec.json 输出.pptx

# 3. 核对结构：每页有哪些形状、有没有空文本框、漏页
python scripts/scan.py --shapes 输出.pptx

# 4. 扫文案：AI 词、反转句、标题带数字、字数分布、备注覆盖、占位符
python scripts/scan.py 输出.pptx

# 5. 改 spec → 重跑 → 再看
```

一次生成一整份，不要一页一页来。页数多了也不会超时。

---

## theme（写在 spec 顶层，全篇一次）

```json
"theme": {"name": "academic", "primary": "#306998", "accent": "#B45309"}
```

| 参数 | 取值 | 说明 |
|---|---|---|
| `name` | academic / slate / ink / paper / night / graphite | 预设：底色、线条色、面板色一起变 |
| `primary` | `#RRGGBB` | 标题、序号、主色块、左边条 |
| `accent` | `#RRGGBB` | 强调、卡片顶线、callout 竖条 |

`accent` 在白底上要做文字，**必须压暗**：亮黄 `#FFD43B` 只能当色块，做字看不清。
主题只有这六个预设；要别的风格就覆盖 `primary` / `accent` 两个色值。

---

## 页面字段

所有 kind 共用的字段：

| 字段 | 作用 |
|---|---|
| `kind` | 页型，必填 |
| `kicker` | 标题上方的小字（章节名），自动用 accent 色加粗 |
| `title` | 本页标题 |
| `callout` | 页脚一行注解，带 accent 竖条 |
| `notes` | 演讲者备注（脚本暂不写入，需要时用 python-pptx 补） |

### 各 kind 的字段

```json
{"kind":"cover",   "kicker","title","subtitle","meta"}
{"kind":"agenda",  "points":["..."]}                      // 每条一行，自动 01/02 编号
{"kind":"bullets", "points":[{"head","text"}]}            // 3–5 条
{"kind":"cards",   "cards":[{"head","text"}]}              // 2–6 张
{"kind":"process", "steps":[{"head","text"}]}             // 3–5 步，带序号和箭头
{"kind":"code",    "code","language","points":[{"head","text"}]}   // 8–16 行最好
{"kind":"table",   "data":[["表头1","表头2"],["值","值"]]}  // 首行当表头
{"kind":"compare", "left":{"head","points":[]}, "right":{"head","points":[]}}
{"kind":"stats",   "stats":[{"value","unit","label"}]}     // 2–4 个
{"kind":"grid",    "rows":[[part,part],[part]], "edges":[]}
{"kind":"canvas",  "items":[part]}
{"kind":"summary", "points":[{"head","text"}]}             // 2–4 条，第一条放大
{"kind":"timeline","steps":[{"when","head","text"}]}
{"kind":"quote",   "text","by"}
{"kind":"closing", "title","subtitle"}
```

**`compare` 的颜色语义**：左边是 primary（推荐做法），右边是 accent（警告）。别放反。

文字里 `**加粗**` 会渲染成强调色加粗。目前不支持 `$...$` 公式——公式请先在 Word 里排好，截图贴进来。

---

## grid：不写坐标的排版

`rows` 是二维数组，每行按份数等分。part 的 `span` 控制相对宽度（默认 1）。

```json
{"kind":"grid","title":"四种容器","rows":[
  [{"type":"card","head":"list","text":"有序、可变"},
   {"type":"card","head":"tuple","text":"有序、不可变"}],
  [{"type":"card","head":"dict","text":"键值对"},
   {"type":"card","head":"set","text":"去重、无序"}]
]}
```

**支持的 part 类型**（只有这些）：

| type | 字段 | 长什么样 |
|---|---|---|
| `text` | text | 普通正文 |
| `heading` | text | 小块标题，primary 加粗 |
| `card` / `panel` | head, text | 有底色和左边条的卡片，**高度跟着内容收缩** |
| `stat` | value, label | 大数字 + 说明 |
| `callout` | text | accent 描边的提示块 |
| `bullets` | points[] | 小圆点列表 |
| `node` | id, text | 链路图节点（配 edges） |
| `icon` | text | 色块里的短符号/字母 |
| `image` | path | 本地图片路径，等比放进格子 |
| `space` | — | 空占位 |

不带 `type` 的字符串会当成 `text` 处理。

**链路图**用 `node` + `edges`：

```json
{"kind":"grid","title":"四层链路","rows":[[
  {"type":"node","id":"pc","text":"朋友的电脑"},
  {"type":"node","id":"nat","text":"路由器 NAT"},
  {"type":"node","id":"fw","text":"防火墙"},
  {"type":"node","id":"sv","text":"服务端"}]],
 "edges":[{"from":"pc","to":"nat","label":"连接"},
          {"from":"nat","to":"fw","label":"映射"},
          {"from":"fw","to":"sv","label":"放行"}]}
```

edges 只在同一行节点之间才画得准；跨行复杂链路直接用 `canvas`。

---

## canvas：精确坐标（只在 grid 排不出来时用）

设计坐标 **960×540**，脚本等比映射到页面。标题占顶部，内容区建议 `x 48–912、y 130–494`。

```json
{"kind":"canvas","title":"...","items":[
  {"type":"text","box":[48,150,300,60],"text":"说明文字","size":13,"align":"center"},
  {"type":"node","id":"a","box":[48,260,150,70],"text":"A"},
  {"type":"node","id":"b","box":[280,260,150,70],"text":"B"},
  {"type":"edge","from":"a","to":"b","label":"调用"}
]}
```

`text` 的 `box` 是外框，**文字溢出不看 box 宽**——"Windows 防火墙"塞进 150 宽的框会盖住旁边的字。
节点按 150×70 画，间隔 ≥ 50，同行同高。画完必须转图看。

---

## 预览：把每页转成图片

脚本不负责渲染。有 PowerPoint 的机器上，用 COM 导出最快：

```python
import win32com.client, os
app = win32com.client.Dispatch("PowerPoint.Application")
pres = app.Presentations.Open(r"输出.pptx", ReadOnly=True, WithWindow=False)
for i in range(1, pres.Slides.Count + 1):
    pres.Slides(i).Export(os.path.join(r"png", f"p{i}.png"), "PNG", 1600, 900)
pres.Close()
try: app.Quit()
except Exception: pass
```

没有 PowerPoint 就用 LibreOffice：`soffice --headless --convert-to pdf 输出.pptx`，再切图。

---

## 改稿

**改 `spec.json` 再重跑**，不要直接改 pptx——下次重跑会把你的手改覆盖掉。

只有用户明确要求动一两处文字时，才定点改：

```python
from pptx import Presentation
prs = Presentation("输出.pptx")
for sh in prs.slides[4].shapes:
    if sh.name == "Title" and sh.has_text_frame:
        sh.text_frame.paragraphs[0].runs[0].text = "新标题"
prs.save("输出.pptx")
```

脚本给关键形状起了固定名字：`Kicker` / `Title` / `Callout` / `PageNumber`。
`scan.py` 靠 `Title` 和 `Callout` 识别标题与注解，改稿时别把这些名字改掉。

---

## 故障

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError: pptx` | `pip install python-pptx` |
| `未知 kind: xxx` | kind 拼错，或用了上表之外的页型 |
| 文字压到框外 | 文案太长。**删字，不要缩字号**（脚本已自动压到 9pt） |
| 页面下半截空 | 内容太薄——换 kind、加一页、或补 callout / 图 |
| 卡片里字少显得空 | 卡片高度会自动贴合；还空说明该换 `bullets` |
| 图片没出来 | `path` 写相对路径时，相对的是**运行命令的目录**，不是 spec 所在目录 |
| 导出的图是空白 | PowerPoint 没开完就 Export 了，等一下重试，或改用 `WithWindow=True` |
