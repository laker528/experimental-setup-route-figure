# 固定床催化剂评价装置流程示意图

- 案例：`EXAMPLE-APPARATUS-0001`
- 图型：apparatus
- 状态：**success**
- 生成时间：2026-12-10T16:28:38+0800

## 图面内容

| 元素 | 类型 | 标签 | 来源 |
|---|---|---|---|
| `T101` | unit | 原料罐 T-101 | S1, S2 |
| `P101` | unit | 进料泵 P-101 | S1, S2 |
| `E101` | unit | 预热器 E-101 | S1 |
| `R101` | unit | 固定床反应器 R-101 | S1, S2 |
| `E102` | unit | 冷凝器 E-102 | S1 |
| `V101` | unit | 气液分离器 V-101 | S1, S2 |
| `V102` | sink | 尾气吸收瓶 V-102 | S1, S2 |
| `PRD` | sink | 液相产品 | S1 |

| 编号 | 步骤 | 来源 |
|---|---|---|
| 1 | 称取硝酸镍 5.0 g 溶于 50 mL 去离子水 | S3 |
| 2 | 加入 γ-Al2O3 载体 20 g，室温搅拌 2 h | S3 |
| 3 | 110 °C 干燥 12 h | S3 |
| 4 | 500 °C 焙烧 4 h | S3 |
| 5 | 压片、筛分至 40–60 目 | S3 |
| 6 | 装填 2.0 g 于 R-101 | S3 |
| 7 | 300 °C 氢气还原 2 h | S3 |
| 8 | 切换原料气评价 24 h | S3 |

| 连接 | 起点 → 终点 | 介质/语义 | 标注 | 来源 |
|---|---|---|---|---|
| `c1` | T101 → P101 | 泵入 | - | S1 |
| `c2` | P101 → E101 | 送入 | 2.0 mL/min | S1, S2 |
| `c3` | E101 → R101 | 进入 | 180 °C | S1 |
| `c4` | R101 → E102 | 采出 | 320 °C | S1 |
| `c5` | E102 → V101 | 流入 | 25 °C | S1 |
| `c6` | V101 → PRD | 收集 | - | S1 |
| `c7` | V101 → V102 | 吸收后排放 | 尾气 | S1 |

## 校验

错误 0 项，警告 0 项，通过 8 项。完整清单见 `figure_checks.json`。

## 导出检查

- SVG：96 个图元，图层 arrowheads, background, labels, legend, nodes, pipes, title
- PDF：cairosvg；页面 [152.4, 79.2] mm；嵌入字体 4 个（UDSWBX+MicrosoftYaHei-Bold, BFZDWE+MicrosoftYaHei-Bold, JDNFCI+MicrosoftYaHei）；文本层 284
- PNG：cairosvg；[1800, 936] px；300.0 dpi

## 材料未说明之处

- `u1` 尾气吸收液组成未说明（apparatus_note 只写“碱液吸收”，未给出浓度与用量）
- `u2` R-101 床层压降未给出（材料未提供压降数据，图中不予标注）

## 复现

```bash
python3 scripts/routefig.py all --case /input/case.json \
  --spec spec.json --out <output-dir>
```

同一 `spec.json` + 同一脚本版本应给出同一张图（SVG 的 SHA256 记录在 `figure_manifest.json`）。
