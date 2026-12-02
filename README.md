# AI 辅助开发的项目能写出更好的代码吗？

本文是论文《AI 辅助开发的项目能写出更好的代码吗？》的**补充材料**。

本研究基于 SonarQube 静态分析，对 **AI 辅助开发**与**人工编写**的开源项目进行可维护性问题密度和严重性对比，涵盖 **4 种编程语言**（Java、JavaScript、TypeScript、Python）、**4 种项目规模**（小型、中小型、中型、大型）、**16 个可维护性类别**（C1–C16）以及 **5 个严重性级别**（Blocker、Critical、Major、Minor、Info）。

## 仓库结构

```text
Do-AI-Assisted-Projects-Write-Better-Code/
├── dataset/
│   ├── filtered_merged_repository.xlsx          # 经 PDP 方法过滤后的最终仓库清单
│   ├── AI与Human项目数量统计.xlsx                # 按语言和规模统计两组项目数
│   ├── 两组项目的样本特征.xlsx                    # AI 与人工两组的样本概况
│   └── pdp过滤/
│       ├── 爬取特征脚本.py                        # 爬取仓库的 106 列特征用于训练
│       ├── train.py                              # PDP 模型训练代码
│       └── pre.py                                # PDP 模型预测代码
│
├── RQ1 experimental results/
│   ├── [规模]/[规模]-[语言] result/             # 共 16 个文件夹（4 规模 × 4 语言）
│   │   ├── AI_*Maintainability issue density.xlsx
│   │   ├── Human_*Maintainability issue density.xlsx
│   │   └── 2022_Human_*Maintainability issue density.xlsx   # 2022 年人工基线
│   ├── 4633个Maintainability issues corresponding to each project_filtered.xlsx
│   ├── holm校正p值/                              # Holm 校正结果、绘图数据和图 2
│   ├── Academic_Mann_Whitney1.png                # AI 与人工对比的 Cliff's Delta 值
│   ├── maintainability_heatmap.png               # 可维护性密度热力图
│   ├── project_all_rules_.xlsx                   # 4 种语言用到的 SonarQube 规则
│   ├── sonarqube_Default_maintainability_rules.xlsx  # 详细规则名称
│   └── *.xlsx                                    # 中间合并数据表
│
├── RQ2 experimental results/
│   ├── [规模]/[规模]-[语言] result/             # 共 16 个文件夹（4 规模 × 4 语言）
│   │   ├── AI_Issue Density by Severity.xlsx     # 每个项目的 5 个严重性级别
│   │   └── Human_Issue Density by Severity.xlsx
│   ├── 四种语言四种规模下的严重程度的平均密度.xlsx
│   ├── remediation_time.xlsx                     # 每个仓库的预估修复时间
│   ├── rq2总表.xlsx                               # 4 规模 × 4 语言的平均修复时间
│   └── *.png                                     # 严重性 / 修复时间图表
│
├── RQ3 experimental results/
│   ├── RQ3.1/                                   # C1–C16 可维护性问题密度
│   ├── RQ3.2/                                   # 五级严重性问题密度和预估修复时间
│   └── README.md                                # 运行命令和结果表核对方法
│
└── README.md
```

## 数据集说明

位于 `dataset/` 目录下。

| 文件 | 说明 |
|---|---|
| `filtered_merged_repository.xlsx` | 经 PDP（公共开发项目，Public Development Projects）方法过滤后得到的最终仓库清单。可按 `CodeType`、`ProjectScale` 和 `Language` 筛选各组的具体项目。 |
| [AI与Human项目数量统计.xlsx](dataset/AI%E4%B8%8EHuman%E9%A1%B9%E7%9B%AE%E6%95%B0%E9%87%8F%E7%BB%9F%E8%AE%A1.xlsx) | 按语言列出 AI 辅助开发与人工编写两组在四种项目规模下的仓库数及合计。 |
| [两组项目的样本特征.xlsx](dataset/%E4%B8%A4%E7%BB%84%E9%A1%B9%E7%9B%AE%E7%9A%84%E6%A0%B7%E6%9C%AC%E7%89%B9%E5%BE%81.xlsx) | 并列汇总 AI 辅助开发与人工编写两组的样本特征。 |
| `pdp过滤/爬取特征脚本.py` | 爬取脚本，用于采集模型训练所需的 **106 列仓库特征**。 |
| `pdp过滤/train.py` | PDP 分类模型的训练代码。 |
| `pdp过滤/pre.py` | 预测代码，应用训练好的 PDP 模型识别公共开发项目。 |

## RQ1 —— 可维护性问题密度

位于 `RQ1 experimental results/` 目录下。RQ1 对比 AI 辅助开发与人工编写项目在 16 个可维护性类别（C1–C16）上的问题密度。

| 文件 | 说明 |
|---|---|
| `[规模]/[语言] result/` | **共 16 个文件夹（4 规模 × 4 语言）**；每个文件夹包含 AI、人工以及 2022 年人工基线三组的各项目可维护性问题密度表。 |
| `4633个Maintainability issues corresponding to each project_filtered.xlsx` | 全部 **4633 个可维护性问题**及其所属仓库，并标注每个问题对应的可维护性类别（C1–C16）。 |
| `Academic_Mann_Whitney1.png` | AI 与人工在各可维护性类别上对比的 **Cliff's Delta** 效应量。 |
| `maintainability_heatmap.png` | AI 与人工在各项目规模、各语言下可维护性问题密度的热力图。 |
| `project_all_rules_.xlsx` | **Java、JavaScript、TypeScript、Python** 四种语言用到的 SonarQube 可维护性规则，并映射到 C1–C16 类别。 |
| `sonarqube_Default_maintainability_rules.xlsx` | SonarQube 默认可维护性规则的详细名称与说明。 |
| `mann_whitney_16_files_merged.xlsx` | 16 个类别文件的 Mann–Whitney U 检验合并结果。 |
| [RQ1_Holm_校正结果.xlsx](RQ1%20experimental%20results/holm%E6%A0%A1%E6%AD%A3p%E5%80%BC/RQ1_Holm_%E6%A0%A1%E6%AD%A3%E7%BB%93%E6%9E%9C.xlsx) | Mann–Whitney U 检验的 Holm 多重比较校正结果，含汇总表和逐项结果表。 |
| [RQ1_Fig2_绘图数据.csv](RQ1%20experimental%20results/holm%E6%A0%A1%E6%AD%A3p%E5%80%BC/RQ1_Fig2_%E7%BB%98%E5%9B%BE%E6%95%B0%E6%8D%AE.csv) | 图 2 的逐项数据，包括语言、项目规模、可维护性类别、Cliff’s delta、原始 p 值和 Holm 校正后的 p 值。 |
| [RQ1_Fig2_Holm.png](RQ1%20experimental%20results/holm%E6%A0%A1%E6%AD%A3p%E5%80%BC/RQ1_Fig2_Holm.png) | 图 2 展示各组效应量，并按 Holm 校正结果标记显著性。 |
| `各组平均可维护性问题类别密度.xlsx` | 各对比组的平均可维护性类别密度。 |
| `merged_repository_with_ncloc.xlsx` | 仓库元数据与 NLOC（代码行数）的合并表。 |
| `merged_repository_with_sonar_keys_filtered.xlsx` | 过滤后仓库与其 SonarQube 项目 Key 的合并表。 |

## RQ2 —— 问题严重性与修复时间

位于 `RQ2 experimental results/` 目录下。RQ2 对比两组项目的可维护性问题严重性密度及预估修复时间。

| 文件 | 说明 |
|---|---|
| `[规模]/[语言] result/` | **共 16 个文件夹（4 规模 × 4 语言）**；每个文件夹包含按 **5 个严重性级别**划分的 AI 与人工问题密度表。 |
| `remediation_time.xlsx` | 每个仓库的预估修复（补救）时间。 |
| `rq2总表.xlsx` | **4 规模 × 4 语言平均修复时间**的汇总表。 |
| [四种语言四种规模下的严重程度的平均密度.xlsx](RQ2%20experimental%20results/%E5%9B%9B%E7%A7%8D%E8%AF%AD%E8%A8%80%E5%9B%9B%E7%A7%8D%E8%A7%84%E6%A8%A1%E4%B8%8B%E7%9A%84%E4%B8%A5%E9%87%8D%E7%A8%8B%E5%BA%A6%E7%9A%84%E5%B9%B3%E5%9D%87%E5%AF%86%E5%BA%A6.xlsx) | 按四种语言和四种项目规模汇总各严重性级别的平均问题密度。 |
| `matrix_plot_bold.png` | 各严重性级别问题密度的矩阵图。 |
| `repair_time_comparison_academic.png` | AI 与人工两组修复时间的对比图。 |

## RQ3 —— PLS 预测分析

位于 `RQ3 experimental results/` 目录下。RQ3 采用偏最小二乘（PLS）回归结合 10 折交叉验证，预测可维护性密度、严重性密度与修复时间。

每个子目录都包含分析脚本、依赖清单、输入数据和对应的十折交叉验证结果。运行命令及结果表的字段说明见[RQ3 复现说明](RQ3%20experimental%20results/README.md)。

| 实验 | 预测目标 | 代码与依赖 | 输入数据 | 十折交叉验证结果 |
|---|---|---|---|---|
| [RQ3.1](RQ3%20experimental%20results/RQ3.1/) | C1–C16 各类别的问题密度（16 个模型） | [pls_analysis_10fold.py](RQ3%20experimental%20results/RQ3.1/pls_analysis_10fold.py)、[requirements.txt](RQ3%20experimental%20results/RQ3.1/requirements.txt) | [rq3.1_filtered_by_key.xlsx](RQ3%20experimental%20results/RQ3.1/rq3.1_filtered_by_key.xlsx) | [Maintainability issue density pls-results pls_results_10fold.xlsx](RQ3%20experimental%20results/RQ3.1/Maintainability%20issue%20density%20pls-results%20pls_results_10fold.xlsx) |
| [RQ3.2](RQ3%20experimental%20results/RQ3.2/) | 五个严重性级别的问题密度及预估修复时间（6 个模型） | [pls_analysis_10fold.py](RQ3%20experimental%20results/RQ3.2/pls_analysis_10fold.py)、[requirements.txt](RQ3%20experimental%20results/RQ3.2/requirements.txt) | [rq3.2_filtered_by_key.xlsx](RQ3%20experimental%20results/RQ3.2/rq3.2_filtered_by_key.xlsx) | [Severity issue density pls_results_10fold2.xlsx](RQ3%20experimental%20results/RQ3.2/Severity%20issue%20density%20pls_results_10fold2.xlsx) |
