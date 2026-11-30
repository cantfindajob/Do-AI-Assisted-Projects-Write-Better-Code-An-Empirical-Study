# RQ3 偏最小二乘回归复现说明

论文的 22 个单目标 PLS 模型由两份同名脚本生成。每个子目录包含该分析的原始十折脚本、输入工作簿、依赖清单和供比对的送审结果表。脚本只读取指定的输入工作簿。

| 子目录 | 因变量 | 输入工作簿 | 送审结果表 |
|---|---|---|---|
| RQ3.1 | C1–C16 可维护性问题密度，16 个模型 | `rq3.1_filtered_by_key.xlsx` | `Maintainability issue density pls-results pls_results_10fold.xlsx` |
| RQ3.2 | BLOCKER、CRITICAL、MAJOR、MINOR、INFO 问题密度及预估修复时间，6 个模型 | `rq3.2_filtered_by_key.xlsx` | `Severity issue density pls_results_10fold2.xlsx` |

## 运行命令

从解压后的复现包根目录运行。以下是 Windows PowerShell 命令，使用 Python 3.12 为两套历史依赖分别创建虚拟环境。两个命令均生成名为 `pls_results_10fold.xlsx` 的工作簿，各自保存在对应子目录，便于与送审表并排比较。

**RQ3.1 · 可维护性问题密度**

```powershell
cd RQ3.1
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe pls_analysis_10fold.py --input rq3.1_filtered_by_key.xlsx --output pls_results_10fold.xlsx --max-components 40 --seed 2026
cd ..
```

**RQ3.2 · 严重性问题密度和预估修复时间**

```powershell
cd RQ3.2
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe pls_analysis_10fold.py --input rq3.2_filtered_by_key.xlsx --output pls_results_10fold.xlsx --bootstrap 1000 --max-components 20 --seed 2026
cd ..
```

## 输入和模型

两个输入工作表均为 `rq3_encoded_english`。回归直接使用表中已有的 83 个预测变量，包括 9 个连续指标、10 个类别指示变量、32 个二阶交互项和 32 个三阶交互项。仓库标识与各因变量均排除在预测变量之外。预估修复时间对应输入列 `Remediation Time_minute`，输出预测值和误差沿用输入文件的存储尺度。

| 设置 | RQ3.1 | RQ3.2 |
|---|---|---|
| 输入规模与分组字段 | 4,666 条记录，4,613 个不同的 `key` | 4,653 条记录，4,613 个不同的 `repo name` |
| 训练折预处理 | 以训练折中位数填补 X，标准化 X 和 y | 检查有限值，标准化 X 和 y |
| 内层十折选成分 | 候选 1–40。计算十个验证折 MSE 的均值；以最小均值加该点的一个标准误为上限，选范围内最少的成分 | 候选 1–20。选择使合并内层验证记录的 MSE 最小的成分数，并列取较小值 |
| 最终全样本模型成分数 | C1–C16 均为 1 | 按上表目标顺序为 1、2、7、7、7、10 |
| 系数及推断 | 主表为输入尺度系数，标准化系数见 `Inference_Details`。固定最终成分数，使用十折删组 jackknife 计算近似双侧 p 值 | 主表为标准化系数。固定最终成分数，按仓库进行 1,000 次簇 bootstrap，使用 bootstrap 标准误计算正态近似双侧 p 值 |

外层十折为每条记录生成一次折外预测，内层十折仅使用当前外层训练集。候选数受训练数据有效秩限制。另在全样本上进行分组十折选参，再拟合用于报告系数和 VIP 的最终模型。同一仓库的记录在每次划分中始终位于同一折。主表的 R² 由所有外层折外预测合并计算。论文表 5 的展示阈值为原始 p < 0.001，复核表 5 时应读取数值 p 列；Excel 主表的显著性标记使用 p < 0.05。

## 从结果表核对

本次复核使用包内两份脚本对应的原始版本和上述两份输入，按各自历史软件版本完整运行了 22 个模型，包括 RQ3.2 每个目标的 1,000 次重抽样。逐单元格比较 RQ3.1 的 7 张表和 RQ3.2 的 8 张表，复跑与送审工作簿的单元格内容一致，数值最大绝对差为 0。输入工作簿的仓库标识及 102,574 个目标观测值也已与折外预测表逐行核对。

- RQ3.1 在 `Model_Summary` 查看全样本的 `Components` 和外层 `CV_R2`。在 `Tuning` 查看每个候选的平均 MSE、标准误和 1-SE 选择标记。`CV_Details` 保存 160 个外层目标–折组合，`OOF_Predictions` 保存逐条预测。
- RQ3.2 在“模型汇总”查看全样本的 `N_components` 和 `R2_OOF_10fold`。在“成分选择”查看全样本各候选的 MSE，在“各折评估”查看 60 个外层目标–折组合实际使用的成分数；逐条预测见“折外预测”。
- 此前附件中三个固定 3 成分的脚本使用其他输入路径与分析设置。复现本包两张结果表时，请使用各自子目录中的 `pls_analysis_10fold.py`。

## 输入文件指纹

| 工作簿 | SHA-256 |
|---|---|
| `rq3.1_filtered_by_key.xlsx` | `35d985baebf10aead7df88ababe70abe44e1805fc8eca33926fa2d3549223f55` |
| `rq3.2_filtered_by_key.xlsx` | `fa7fce7cfd004529aa1fe60a2263a24b6d821ca9d542499f6d589cb1b26da807` |
