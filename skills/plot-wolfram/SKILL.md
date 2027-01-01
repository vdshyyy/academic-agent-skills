---
name: plot-wolfram
description: 仅在 Python/matplotlib 难以绘制或容易画错、效果差的数学图形场景下，调用本机 Mathematica / Wolfram 语言导出论文级 PNG/SVG/PDF：含奇点/渐近线/分段间断的解析函数、复杂隐函数与隐曲面、复杂 3D 曲面、ODE 相图与矢量/流场、或需结合符号计算（求导/求解/解析极值交点）同步标注的图。常规数学图与数据图默认优先用 Python（matplotlib / plot-editorial / plot-sci / plot-ml / plot-multivar / plot-network）。Invoke ONLY when (1) 用户明确指定用 Mathematica / Wolfram，或 (2) 目标数学图属于上述 Python 难画或易失真情形。Do NOT use for 普通光滑 2D 函数曲线、常规多曲线对比、统计数据图或常规热力图。
---

# plot-wolfram — 用 Mathematica 画 Python 难画好的数学图

> **定位与触发前提**：默认先用 Python（matplotlib / `plot-*` 绘图家族），因为启动快、可控性强。**只有当 Python 很难画、容易采样失真或效果明显不好**（奇点/渐近线、复杂隐函数/隐曲面、高精 3D 曲面、ODE 相图与流场、符号求解联动标注），或用户明确点名 Mathematica / Wolfram 时，才切换到本 skill。

一条 `Plot` 就能出图，但**默认样式是教科书草图**，直接贴进报告会被看出来是应付。本技能负责将解析数学图调校到论文级，并规避常见编码与命令行坑。

---

## 一、环境配置与避坑指南（必读，不设易报错）

### 三个常见坑

| 坑 | 现象 | 处理 |
|---|---|---|
| 注册表内核路径失效 | 系统注册表指向旧目录，实际安装路径在 `<PATH_TO_MATHEMATICA>` | 手动设置下方 `WOLFRAMSCRIPT_KERNELPATH` |
| 内核路径未配置 | `A wolfram.exe location could not be determined` | 设 `WOLFRAMSCRIPT_KERNELPATH` 指向 `wolfram.exe` / `WolframKernel` |
| **路径含空格** | `Failed to open file at path: ...`（被截断） | 脚本与输出放**无空格目录**（如系统临时目录或 `<ASCII_TEMP_DIR>`） |

`Documents/My Project/`、`Program Files/` 都含空格。**建议放无空格纯 ASCII 临时目录（记作 `<ASCII_TEMP_DIR>`）下**。

### 通用调用方式

```powershell
# Windows PowerShell 示例（macOS/Linux 用 export WOLFRAMSCRIPT_KERNELPATH=...）
$env:WOLFRAMSCRIPT_KERNELPATH = '<PATH_TO_MATHEMATICA>/wolfram.exe'
wolframscript -file "<ASCII_TEMP_DIR>/plot.wls"
```

Wolfram 脚本后缀 `.wls`，UTF-8 无 BOM 保存。

### 批量画图的正确姿势

内核启动一次 2–4 秒，**一个脚本画完所有图**，不要一个图调一次：

```mathematica
outDir = "<ASCII_TEMP_DIR>/";
plots = <| "p1" -> Plot[Sin[x], {x, 0, 6 Pi}],
           "p2" -> Plot3D[x^2 + y^2, {x, -2, 2}, {y, -2, 2}] |>;
Do[Export[outDir <> k <> ".png", v, ImageResolution -> 220], {k, Keys[plots]}, {v, {plots[k]}}];
```

---

## 二、论文级样式预设

**没给这些参数，出来的图不能进正文。** 把这一段当模板抄：

```mathematica
(* 统一 viz-shared A 撞色鲜明配色常量，与 plot-* / plot-diagram 视觉同源 *)
colBlue   = RGBColor["#002EA6"];  (* 克莱因蓝 · 主曲线 *)
colOrange = RGBColor["#F26D13"];  (* 爱马仕橙 · 对比/拐点高亮 *)
colTeal   = RGBColor["#01847F"];  (* 马尔斯绿 · 第三曲线/正向 *)
colRed    = RGBColor["#B3392F"];  (* 石榴红   · 渐近线/临界线 *)
colViolet = RGBColor["#6966B6"];  (* 鸢尾紫   · 辅助曲线 *)
colInk    = RGBColor["#161B22"];  (* 深墨字   *)

paperStyle = {
   Frame -> True,
   FrameStyle -> Directive[colInk, Thickness[0.002]],
   FrameLabel -> {Style["x", 14], Style["f(x)", 14]},
   PlotLabel -> Style["标题", 16, Bold, colInk],
   BaseStyle -> {FontFamily -> "Times", FontSize -> 12},
   ImageSize -> 700,
   GridLines -> Automatic,
   GridLinesStyle -> Directive[RGBColor["#E5E7EB"]],
   PlotRangePadding -> Scaled[.02]
};
```

导出：

```mathematica
Export["<ASCII_TEMP_DIR>/fig.png", p, ImageResolution -> 220]   (* 700px 宽 × 220dpi ≈ 2139px *)
```

| 参数 | 建议值 | 说明 |
|---|---|---|
| `ImageSize` | 700 | 单栏；双栏用 1000 |
| `ImageResolution` | 220 | 论文印刷够用；PPT 用 150 |
| `BaseStyle` 字体 | Times / 宋体 | 与正文一致 |
| `Frame` | True | 学术图用框不用轴线 |

**导出格式**：位图 `png`（够用）、矢量 `pdf` 或 `svg`（要放大不失真时用）。

---

## 三、常用图型

### 2D 单曲线

```mathematica
Plot[Sin[x] Exp[-x/3], {x, 0, 12},
  Frame -> True, FrameLabel -> {"x", "f(x)"}]
```

### 多曲线 + 图例

```mathematica
Plot[{Sin[x], Cos[x]}, {x, 0, 2 Pi},
  PlotLegends -> Placed[{"sin x", "cos x"}, {Right, Top}],
  PlotStyle -> {Directive[Thick, RGBColor[0.20, 0.35, 0.65]], Directive[Dashed, Gray]}]
```

**图例里要放数学式时**，必须 `HoldForm`，否则显示成字面量：

```mathematica
PlotLegends -> Placed[{HoldForm[Sin[x] Exp[-x/3]], "envelope"}, {Right, Top}]
```

### 3D 曲面

```mathematica
Plot3D[x^2 + y^2, {x, -2, 2}, {y, -2, 2},
  ColorFunction -> "TemperatureMap", Mesh -> None,
  AxesLabel -> {"x", "y", "z"}, ImageSize -> 700]
```

### 参数方程

```mathematica
ParametricPlot[{Sin[3 t], Cos[2 t]}, {t, 0, 2 Pi}, Frame -> True]
```

### 极坐标

```mathematica
PolarPlot[1 + Cos[θ], {θ, 0, 2 Pi}, Frame -> True]
```

### 隐函数

```mathematica
ContourPlot[x^2 + y^2 == 4, {x, -3, 3}, {y, -3, 3},
  ContourStyle -> Directive[Thick, Blue], Frame -> True]
```

### 密度图 / 热力图

```mathematica
DensityPlot[Sin[x] Cos[y], {x, -3, 3}, {y, -3, 3},
  ColorFunction -> "Viridis", PlotLegends -> Automatic]
```

### 矢量场

```mathematica
VectorPlot[{y, -x}, {x, -3, 3}, {y, -3, 3}, VectorPoints -> 15]
```

### 相图（常微分方程）

```mathematica
sol = NDSolve[{x'[t] == x[t] - x[t] y[t], y'[t] == x[t] y[t] - y[t],
               x[0] == 1, y[0] == 0.5}, {x, y}, {t, 0, 20}];
ParametricPlot[Evaluate[{x[t], y[t]} /. sol], {t, 0, 20},
  FrameLabel -> {"x", "y"}, Frame -> True]
```

### 带标注（极值点、交点）

```mathematica
p = Plot[x^3 - 3 x, {x, -2.5, 2.5}, Frame -> True];
Show[p, Graphics[{Red, PointSize[Large], Point[{x, x^3 - 3 x} /. {x -> 1}]}]]
```

求极值：

```mathematica
Solve[D[x^3 - 3 x, x] == 0, x]     (* → {{x -> -1}, {x -> 1}} *)
```

---

## 四、中文标签

中文标签需要注意两件事：**指定中文字体**（防方块 □□）和 **避免 Windows 编码乱码**（防 `é»å°¼...`）。

1. **显式指定中文字体**：`"SimSun"`（宋体）、`"SimHei"`（黑体）、`"Microsoft YaHei"`（微软雅黑）。
2. **Windows 下 `.wls` 里的中文统一写成 Wolfram Unicode 转义 `\:xxxx`**（4 位十六进制码点）：Windows 下 `wolframscript -file` 读取无 BOM 的 UTF-8 脚本时默认按本地 ANSI 编码解析，直接写中文会变成乱码。生成 `.wls` 前可用 Python 转换：

```python
def wl_str(s: str) -> str:
    return "".join(f"\\:{ord(ch):04x}" if ord(ch) > 127 else ch for ch in s)
```

示例：

```mathematica
BaseStyle -> {FontFamily -> "SimSun", FontSize -> 12},
FrameLabel -> {Style["\:65f6\:95f4 t", 14], Style["\:4f4d\:79fb s", 14]}
```

---

## 五、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `A wolfram.exe location could not be determined` | 没设内核路径 | `$env:WOLFRAMSCRIPT_KERNELPATH = '<PATH_TO_MATHEMATICA>/wolfram.exe'` |
| `Failed to open file at path: ...\my folder` | 路径含空格被截断 | 换无空格目录或用双引号包裹 |
| 图例显示成 `e^{-x/3}` 字面量 | 数学式没包 `HoldForm` | `HoldForm[...]` |
| 中文变方块 | 没设中文字体 | `BaseStyle -> {FontFamily -> "SimSun"}` |
| 中文变乱码（如 `é»å°¼...`） | Windows 下 `wolframscript -file` 未按 UTF-8 解析无 BOM `.wls` | 脚本内中文改写为 Wolfram 转义 `\:xxxx`（见第四节） |
| 图太小/糊 | 没设 `ImageSize` 和 `ImageResolution` | 两个都要设 |
| 导出是空白 | 变量名拼错，`Export` 导出了未赋值的符号 | 先 `Print[p]` 确认 |
| 内核卡住不返回 | 用 `WolframKernel.exe -run` 直接跑会等输入 | 坚持用 `wolframscript -file` |

**不要用 `WolframKernel.exe -run "..."`** —— 在非交互终端下容易挂起等待输入，始终坚持用 `wolframscript -file`。

---

## 六、完整跑通的例子

```mathematica
(* 保存为 <ASCII_TEMP_DIR>\demo.wls，UTF-8 无 BOM *)
p = Plot[{Sin[x] Exp[-x/3], Exp[-x/3], -Exp[-x/3]}, {x, 0, 12},
   Frame -> True,
   FrameLabel -> {Style["x", 14], Style["f(x)", 14]},
   PlotLabel -> Style["Damped oscillation", 16, Bold],
   PlotLegends -> Placed[{HoldForm[Sin[x] Exp[-x/3]], "envelope"}, {Right, Top}],
   PlotStyle -> {Directive[Thick, RGBColor[0.20, 0.35, 0.65]],
                 Directive[Dashed, Gray], Directive[Dashed, Gray]},
   GridLines -> Automatic, GridLinesStyle -> Directive[GrayLevel[0.92]],
   ImageSize -> 700, BaseStyle -> {FontFamily -> "Times", FontSize -> 12}];

Export["<ASCII_TEMP_DIR>/demo.png", p, ImageResolution -> 220];
Print["ok"];
```

```powershell
$env:WOLFRAMSCRIPT_KERNELPATH = '<PATH_TO_MATHEMATICA>/wolfram.exe'
wolframscript -file "<ASCII_TEMP_DIR>\demo.wls"
```

产物：`<ASCII_TEMP_DIR>\demo.png`，700px 宽、220 dpi（约 2139×1403）。

---

## 七、和 Python 怎么选（Python 优先，难点切 Mathematica）

| 场景 | 用哪个 |
|---|---|
| 奇点/渐近线/分段间断函数（`tan x`、`1/x`、分支割线） | **Mathematica**（符号级自动断点，Python 采样易连错竖线） |
| 复杂隐函数/隐曲面、高精 3D 曲面、ODE 相图/流场 | **Mathematica**（自适应网格、原生支持） |
| 符号计算联动（求导/求解精确极值、交点并标注到图上） | **Mathematica** |
| 普通光滑 2D 函数曲线、多曲线对比、常规热力图、反复调参 | **Python / matplotlib**（快、易微调） |
| 统计数据图（CSV/Excel 数据） | **Python**（`plot-editorial` / `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network`） |

一句话：**Python 好画的绝不启 Mathematica 内核；Python 难画或画不准的数学对象，果断切本 skill。**
