# 提交说明（实验装置图与技术路线图）

## 提交内容

| 材料 | 位置 |
|---|---|
| Skill 本体 | `SKILL.md` |
| 可执行脚本 | `scripts/routefig.py` + `scripts/diagramlib/`（11 个模块） |
| 方法与规范 | `references/SPEC.md`、`EXTRACTION.md`、`CHECKS.md`、`EXPORT.md`、`TROUBLESHOOTING.md` |
| 词表与样式 | `assets/lexicon.json`、`assets/style_presets.json` |
| 最小调用示例 | `examples/example_case/`（示例输入，非正式案例）、`examples/example_spec.json`（人工校正后的 spec）、`examples/EXAMPLE_OUT/`（示例输出） |
| GitHub | `GITHUB_URL.txt` → https://github.com/laker528/experimental-setup-route-figure |

## 方法

材料 → 结构化中间表示 → 确定性布局 → 单次绘制 → 三个导出 → 校验 → 结果。

1. `ingest`：清点输入（case.json、task.md、PDF 页面、表格、图像、已有 SVG），建立证据登记表 `S1..Sn`（含 locator）。
2. `init-spec`：按材料语句草拟实体、连接、步骤、阶段，每条都带证据号；草稿的缺口写入 `extract_report.json` 的 `gaps`，由使用者按 `references/EXTRACTION.md` 复核。
3. `plan`：先算几何并报告画布、盒坐标、越界与文本溢出，绘图前即可发现结构错误。
4. `all`：同一份几何指令集渲染为分层 SVG（活文本、`data-src` 溯源）、矢量 PDF（嵌入字体子集）、300 dpi PNG（写入 pHYs），再跑语义/几何/导出三类校验，写出 `result.json`、`source_map.csv`、`figure_checks.json`、`figure_manifest.json`、`README_FIGURE.md`、`caption.txt`。
5. `edit`：按元素 id 改文字/属性，重导出并给出几何哈希前后对比，用于"保留来源的修改"。

关键设计决定：

- **箭头是填充多边形**，不是 SVG marker：MuPDF 等转换器会静默丢弃 marker，导致"抑制""方向"类信息在 PDF 里消失。
- **图例从使用中派生**，不是手写：介质/单元类型的实际使用集合与图例条目双向校验（缺条目 = error，多余条目 = warn）。
- **字体先验证再使用**：发现字体后用 fontTools 检查图中每个字符是否在 cmap 内，缺字直接判 error，避免"导出后中文变方框"。
- **画布不留白边**：内容按请求宽度等比缩放并把 viewBox 撑到视口比例，避免栅格化出现黑边或空白带。
- **未说明的方向不补**：材料没写方向就记为 `unknown`（点线）并进入 `unknowns[]`，校验会检查每条虚线都有解释。

## 已验证的行为

| 场景 | 结果 |
|---|---|
| 装置流程（8 单元、7 连接、中文标签、参数标注） | `status: success`，0 error 0 warn；PDF 152.4×79.2 mm、4 个嵌入字体、248 字符文本层 |
| 编号工艺（11 步、分支、回流、终止） | 通过；`step_order_vs_source` 报出 1 条"末步回到早期来源"的警告 |
| 技术路线（3 阶段、里程碑、依赖） | 通过；0 error 0 warn |
| 示例案例（自动草拟 + 人工校正 spec） | 通过；`examples/EXAMPLE_OUT/` |
| 缺陷 spec（未声明端点、缺来源、编号跳号、前向依赖） | 4 条 error + 5 条 warn，逐项给出可执行修复 |
| 无 CJK 字体（强制 Latin 字体） | `cjk_font_missing`、`missing_glyphs` 判 error |
| 源文件编辑 | `geometry_preserved: true`，PDF/PNG 重导出成功 |

## 限制（如实记录）

- 不做数据分析、统计与拟合；不判断实验方案本身的科学合理性。
- 设备图形是示意图元（罐、泵、塔、换热器、阀、仪表、钢瓶、烧瓶、过滤器、离心机、炉），不是照片级渲染。
- 布局确定性优先于美观：内容过密时整幅等比缩小并在校验中记录 `auto_scaled_down`。
- 扫描版 PDF 无文本层时需要外部 OCR；`ingest` 会说明解析失败，而不是猜内容。
- `init-spec` 的草稿只做模式匹配，连接方向、介质、阶段顺序须按材料复核（这正是 `gaps` 的用途）。

## 复现

```bash
python3 scripts/routefig.py doctor
python3 scripts/routefig.py all --case examples/example_case/case.json \
  --spec examples/example_spec.json --out /tmp/example_out
```

同一 spec + 同一版本给出同一 SVG（SHA256 见 `figure_manifest.json`）。
