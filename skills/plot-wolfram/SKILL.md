---
name: plot-wolfram
description: 调用 Mathematica/WolframScript 绘制 Python 难画或易失真的解析数学图（PNG/SVG/PDF）：含奇点/渐近线/间断函数、复杂隐函数与隐曲面、复杂 3D 曲面、ODE 相图/矢量场及符号求导极值标注。Invoke ONLY when 用户指定 Mathematica/Wolfram 或图形属上述解析难题。Do NOT use for 常规光滑函数或统计数据图（优先 Python plot-*）。
---

# plot-wolfram — 用 Mathematica 画 Python 难画好的数学图

> **定位与触发前提**：默认先用 Python（`plot-editorial` / `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network`）。**只有当 Python 很难画、采样易失真**（奇点/渐近线、复杂隐函数/隐曲面、高精 3D 曲面、ODE 相图与矢量流场、符号求解联动标注），或用户明确指定 Mathematica / Wolfram 时，才切换到本 Skill。

## 一、Python vs Mathematica 快速路由

| 场景 | 首选引擎 |
|---|---|
| 奇点/渐近线/分段间断（`tan x`、`1/x`、分支割线） | **Mathematica**（符号级自动断点，不连假竖线） |
| 复杂隐函数/隐曲面、高精 3D 曲面、ODE 相图/流场 | **Mathematica**（自适应网格原生支持） |
| 符号计算联动（求导/求解精确极值交点并同步标注） | **Mathematica** |
| 普通光滑 2D 曲线、常规热力图、统计数据图（CSV/Excel） | **Python**（`plot-*` 系列） |

## 二、跨平台调用与核心避坑

1. **脚本与输出目录严禁含空格**（`wolframscript` 参数易截断）：统一放无空格纯 ASCII 临时目录（记作 `<ASCII_TEMP_DIR>`），脚本后缀 `.wls`（UTF-8 无 BOM）。
2. **一次启动画完全部图**：内核启动耗时 2–4 秒，禁止一图一调；坚持用 `wolframscript -file`，**不要用 `WolframKernel -run`**（非交互终端易挂起）。
3. **环境变量与执行命令**：

```bash
# macOS / Linux
export WOLFRAMSCRIPT_KERNELPATH="/path/to/WolframKernel"
wolframscript -file "<ASCII_TEMP_DIR>/plot.wls"

# Windows PowerShell
# $env:WOLFRAMSCRIPT_KERNELPATH = '<PATH_TO_MATHEMATICA>/wolfram.exe'
# wolframscript -file "<ASCII_TEMP_DIR>/plot.wls"
```

## 三、论文级输出铁律

- **禁止裸 `Plot` 草图**：必须套用论文级样式（`Frame -> True`、`ImageSize -> 700`（单栏）/ `1000`（双栏）、`ImageResolution -> 220`、`viz-shared` A 撞色鲜明色板常量与 Times/宋体字体）。
- **图例数学式必包 `HoldForm[...]`**，防渲染成字面量字符串。
- **中文防乱码**：显式设 `FontFamily -> "SimSun"` / `"Microsoft YaHei"`；Windows 下 `.wls` 内中文统一写 Wolfram 转义 `\:xxxx`。

## 四、常见故障速查

| 现象 | 处理 |
|---|---|
| `wolfram.exe location could not be determined` | 设置 `WOLFRAMSCRIPT_KERNELPATH` 指向真实内核可执行文件 |
| `Failed to open file at path` | 脚本/输出路径含空格，改用无空格 `<ASCII_TEMP_DIR>` |
| 中文变方块或乱码 | 设中文字体 + Windows `.wls` 用 `\:xxxx` 转义 |
| 导出空白或糊图 | 确认导出变量已赋值，并同时设 `ImageSize` 与 `ImageResolution` |

## 五、按需查阅（Progressive Disclosure）

- 完整 `paperStyle` 论文样式模板、批量绘图、10 类解析图型代码（隐函数/3D/ODE 相图/符号求导标注）与中文转义函数 → 见 [`references/wolfram_recipes.md`](references/wolfram_recipes.md)。
