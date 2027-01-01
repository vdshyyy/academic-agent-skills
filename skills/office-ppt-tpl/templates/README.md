# Templates Directory

为保持 Git 仓库轻量（原始 21 套 `.pptx` 模板与大体积 `detail.json` 合计超过 115 MB）并尊重上游 `NOTICE.md` 的非商用视觉素材声明，本公开仓库仅保留全部 MIT 源码脚本、轻量版式索引（`INDEX.md` 与各子目录 `intro.md`）与工作流规范，未打包二进制 `.pptx` 模板与 `detail.json`。

**使用方式**：
1. 直接传入你自己现有的 `.pptx` 模板文件（本 Skill 原生支持任意用户自带 `.pptx`）；
2. 或按需从上游非商用模板库获取对应 `template.pptx` 放入对应子目录，并运行 `python scripts/compute_capacity.py` 生成本地 `detail.json` 即可。
