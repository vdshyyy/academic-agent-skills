# `plot-wolfram` 论文级样式预设与图型配方

> 本文件由 `../SKILL.md` 下沉，按需查阅。所有配色常量与 `viz-shared` A 撞色鲜明色板保持视觉同源。

## 一、论文级样式预设（必带，杜绝教科书草图）

```mathematica
(* 统一 viz-shared A 撞色鲜明配色常量 *)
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

导出参数：单栏 `ImageSize -> 700`、双栏 `1000`；论文印刷 `ImageResolution -> 220`（PPT 用 `150`）；缩放矢量用 `pdf`/`svg`。

## 二、批量绘图模板（单次启动内核画完全部图）

```mathematica
outDir = "<ASCII_TEMP_DIR>/";
plots = <|
  "p1" -> Plot[Sin[x], {x, 0, 6 Pi}, Evaluate[paperStyle]],
  "p2" -> Plot3D[x^2 + y^2, {x, -2, 2}, {y, -2, 2}, ColorFunction -> "TemperatureMap", Mesh -> None, ImageSize -> 700]
|>;
Do[Export[outDir <> k <> ".png", plots[k], ImageResolution -> 220], {k, Keys[plots]}];
```

## 三、常用解析数学图型配方

### 多曲线 + 数学图例（必包 `HoldForm`）
```mathematica
Plot[{Sin[x] Exp[-x/3], Exp[-x/3], -Exp[-x/3]}, {x, 0, 12},
  PlotLegends -> Placed[{HoldForm[Sin[x] Exp[-x/3]], "envelope"}, {Right, Top}],
  PlotStyle -> {Directive[Thick, colBlue], Directive[Dashed, Gray], Directive[Dashed, Gray]},
  Evaluate[paperStyle]]
```

### 隐函数 / 复杂等值面
```mathematica
ContourPlot[x^3 + y^3 - 3 x y == 0, {x, -3, 3}, {y, -3, 3},
  ContourStyle -> Directive[Thick, colBlue], Evaluate[paperStyle]]
```

### 3D 曲面 / 密度图 / 矢量场
```mathematica
Plot3D[Sin[x] Cos[y], {x, -Pi, Pi}, {y, -Pi, Pi},
  ColorFunction -> "TemperatureMap", Mesh -> None, AxesLabel -> {"x", "y", "z"}, ImageSize -> 700]

DensityPlot[Sin[x] Cos[y], {x, -3, 3}, {y, -3, 3},
  ColorFunction -> "Viridis", PlotLegends -> Automatic, Frame -> True, ImageSize -> 700]

VectorPlot[{y, -x}, {x, -3, 3}, {y, -3, 3}, VectorPoints -> 15, Frame -> True, ImageSize -> 700]
```

### 参数方程 / 极坐标 / ODE 相图
```mathematica
ParametricPlot[{Sin[3 t], Cos[2 t]}, {t, 0, 2 Pi}, Evaluate[paperStyle]]
PolarPlot[1 + Cos[θ], {θ, 0, 2 Pi}, Frame -> True, ImageSize -> 700]

sol = NDSolve[{x'[t] == x[t] - x[t] y[t], y'[t] == x[t] y[t] - y[t],
               x[0] == 1, y[0] == 0.5}, {x, y}, {t, 0, 20}];
ParametricPlot[Evaluate[{x[t], y[t]} /. sol], {t, 0, 20},
  FrameLabel -> {"x", "y"}, Evaluate[paperStyle]]
```

### 符号求导极值 + 同步标注
```mathematica
pts = {x, x^3 - 3 x} /. Solve[D[x^3 - 3 x, x] == 0, x];
p = Plot[x^3 - 3 x, {x, -2.5, 2.5}, Evaluate[paperStyle]];
Show[p, Graphics[{colOrange, PointSize[0.02], Point[pts]}]]
```

## 四、中文标签与 Windows 编码防乱码

1. 显式设中文字体：`BaseStyle -> {FontFamily -> "SimSun", FontSize -> 12}`（或 `"Microsoft YaHei"` / `"SimHei"`）。
2. Windows 下 `wolframscript -file` 对无 BOM UTF-8 脚本按 ANSI 解析，中文须转为 Wolfram Unicode 转义 `\:xxxx`：

```python
def wl_str(s: str) -> str:
    return "".join(f"\\:{ord(ch):04x}" if ord(ch) > 127 else ch for ch in s)
```
```mathematica
FrameLabel -> {Style["\:65f6\:95f4 t", 14], Style["\:4f4d\:79fb s", 14]}
```
