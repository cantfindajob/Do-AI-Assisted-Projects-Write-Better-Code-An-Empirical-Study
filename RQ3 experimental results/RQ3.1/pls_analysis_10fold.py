#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 C1–C16 分别建立 PLS1，仓库分组嵌套十折 CV，导出 83×16 行。

安装：python -m pip install numpy pandas scipy scikit-learn openpyxl threadpoolctl
运行：python pls_analysis_10fold.py --input "rq3.1_filtered_by_key.xlsx" --output "pls_results_10fold.xlsx"
默认候选成分数 1–40；按各训练集的矩阵秩进一步限制，1-SE 规则选择。
结果是观察性关联。完整 dummy 和交互项共线，单个系数非独立因果效应。
"""
from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
import scipy
from scipy.stats import t as student_t
import sklearn
from sklearn.cross_decomposition import PLSRegression
from sklearn.impute import SimpleImputer
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.utils import get_column_letter

TARGETS = [f'C{i}' for i in range(1, 17)]
CONTINUOUS = ['Repository Age (Days)', 'Contributor Count', 'Commit Frequency',
              'Average PR Size', 'Single-author Ratio', 'Cyclomatic Complexity',
              'Duplicate Code Ratio (%)', 'Lines per Function', 'Comment Density (%)']
SCALES = ['Medium', 'MedSmall', 'Large', 'Small']
LANGUAGES = ['java', 'js', 'py', 'ts']
CODES = ['AI', 'Human']


def expected_features():
    """严格使用原文件已有的 83 列，不混入目标、仓库标识或其他特征。"""
    return (CONTINUOUS + [f'CodeType_{a}' for a in CODES]
            + [f'ProjectScale_{b}' for b in SCALES]
            + [f'Language_{c}' for c in LANGUAGES]
            + [f'Code_x_Scale_{a}_x_{b}' for a in CODES for b in SCALES]
            + [f'Code_x_Language_{a}_x_{c}' for a in CODES for c in LANGUAGES]
            + [f'Scale_x_Language_{b}_x_{c}' for b in SCALES for c in LANGUAGES]
            + [f'Code_x_Scale_x_Language_{a}_x_{b}_x_{c}'
               for a in CODES for b in SCALES for c in LANGUAGES])


def display_name(name):
    prefixes = [('Code_x_Scale_x_Language_', '代码×项目×语言_'),
                ('Code_x_Scale_', '代码×项目_'),
                ('Code_x_Language_', '代码×语言_'),
                ('Scale_x_Language_', '项目×语言_'),
                ('CodeType_', '代码类型_'), ('ProjectScale_', '项目分组_'),
                ('Language_', '语言_')]
    for prefix, label in prefixes:
        if name.startswith(prefix):
            tail = name[len(prefix):].replace('_x_', '×')
            for en, cn in [('MedSmall', '中小型'), ('Medium', '中型'),
                           ('Large', '大型'), ('Small', '小型')]:
                tail = tail.replace(en, cn)
            return label + tail
    return name


def splits(groups, seed):
    if len(np.unique(groups)) < 10:
        raise ValueError('十折分组验证至少需要 10 个不同仓库。')
    # 先拆分仓库，再映射回观测行；兼容较旧 sklearn，分组数尽可能均衡。
    unique = np.unique(groups)
    cv = KFold(n_splits=10, shuffle=True, random_state=seed)
    result = []
    for _, test_groups in cv.split(unique):
        held_out = np.isin(groups, unique[test_groups])
        result.append((np.flatnonzero(~held_out), np.flatnonzero(held_out)))
    for train, test in result:
        assert not set(groups[train]).intersection(groups[test])
    return result


def fit_path(X, y, max_components):
    """只用训练数据填补、标准化，拟合一次得到嵌套 PLS 成分路径。"""
    imputer = SimpleImputer(strategy='median', keep_empty_features=True)
    Xi = imputer.fit_transform(X)
    scaler = StandardScaler().fit(Xi)
    Z = scaler.transform(Xi)
    rank = int(np.linalg.matrix_rank(Z))
    cap = min(max_components, rank, len(y) - 1)
    if cap < 1 or np.std(y) == 0:
        raise ValueError('训练集特征或目标无变异，无法估计 PLS。')
    ym, ys = float(np.mean(y)), float(np.std(y))
    yz = (y - ym) / ys
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='y residual is constant.*')
        model = PLSRegression(n_components=cap, scale=False, max_iter=1000, tol=1e-8)
        model.fit(Z, yz)
    # 由于单响应 PLS 的前 k 个成分不受后续成分影响，可共享一条拟合路径。
    increments = model.x_rotations_ * model.y_loadings_.reshape(1, -1)
    path = np.cumsum(increments, axis=1)
    return dict(imputer=imputer, scaler=scaler, model=model, path=path,
                ym=ym, ys=ys, cap=cap, rank=rank)


def predict_path(fit, X):
    Z = fit['scaler'].transform(fit['imputer'].transform(X))
    return fit['ym'] + fit['ys'] * (Z @ fit['path'])


def coefficients(fit, k):
    standardized = fit['path'][:, k - 1]
    original = standardized * fit['ys'] / fit['scaler'].scale_
    intercept = fit['ym'] - fit['scaler'].mean_ @ original
    return original, standardized, float(intercept)


def vip(fit, k):
    model = fit['model']
    T, W = model.x_scores_[:, :k], model.x_weights_[:, :k]
    q = model.y_loadings_.ravel()[:k]
    ss = np.sum(T * T, axis=0) * q * q
    norm = np.sum(W * W, axis=0)
    norm[norm == 0] = 1
    if ss.sum() <= 0:
        return np.full(W.shape[0], np.nan)
    return np.sqrt(W.shape[0] * ((W * W / norm) @ ss) / ss.sum())


def tune(X, y, groups, seed, max_components):
    fold_paths, fold_losses = [], []
    for train, test in splits(groups, seed):
        f = fit_path(X[train], y[train], max_components)
        pred = predict_path(f, X[test])
        fold_paths.append(f)
        fold_losses.append(np.mean((pred - y[test, None]) ** 2, axis=0))
    cap = min(f['cap'] for f in fold_paths)
    losses = np.stack([v[:cap] for v in fold_losses])
    mse = losses.mean(axis=0)
    se = losses.std(axis=0, ddof=1) / np.sqrt(10)
    best = int(np.argmin(mse))
    selected = int(np.flatnonzero(mse <= mse[best] + se[best])[0]) + 1
    return selected, mse, se, fold_paths, best + 1


def bh(p):
    p = np.asarray(p, dtype=float)
    good = np.flatnonzero(np.isfinite(p))
    out = np.full_like(p, np.nan)
    order = good[np.argsort(p[good])]
    if len(order):
        adjusted = p[order] * len(order) / np.arange(1, len(order) + 1)
        out[order] = np.minimum(1, np.minimum.accumulate(adjusted[::-1])[::-1])
    return out


def clean(value):
    if value is None or (isinstance(value, (float, np.floating)) and not np.isfinite(value)):
        return None
    if isinstance(value, np.generic):
        return value.item()
    return value


def write_excel(tables, path):
    wb = Workbook()
    wb.remove(wb.active)
    for name, frame in tables.items():
        ws = wb.create_sheet(name)
        ws.append(list(frame.columns))
        for record in frame.itertuples(index=False, name=None):
            ws.append([('Yes' if v else 'No') if isinstance(v, (bool, np.bool_)) else clean(v) for v in record])
        ws.freeze_panes = 'C2' if name in ('PLS_Results', 'Inference_Details') else 'A2'
        ws.auto_filter.ref = ws.dimensions
        ws.sheet_view.showGridLines = True  # 对齐截图的普通表格布局
        for row in ws:
            for cell in row:
                cell.font = Font(name='Microsoft YaHei', size=10)
                cell.alignment = Alignment(vertical='center')
                if isinstance(cell.value, float):
                    cell.number_format = '0.000000'
        for cell in ws[1]:
            cell.font = Font(name='Microsoft YaHei', size=10, bold=True)
            cell.fill = PatternFill('solid', fgColor='E9EFF5')
            cell.alignment = Alignment(vertical='center', wrap_text=True)
        ws.row_dimensions[1].height = 32
        for i, column in enumerate(frame.columns, 1):
            values = [str(column)] + [str(v) for v in frame.iloc[:100, i - 1] if pd.notna(v)]
            width = max(len(v) + sum(ord(c) > 127 for c in v) for v in values) + 2
            ws.column_dimensions[get_column_letter(i)].width = min(max(width, 14), 52)
        for i, column in enumerate(frame.columns, 1):
            if column in ('p_value', 'FDR_within_target', 'FDR_global', 'Jackknife_SE'):
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = '0.000E+00'
            elif column.endswith('_Fold'):
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = '0'
        ws.print_title_rows = '1:1'
    main = wb['PLS_Results']
    for col, width in {'A':10, 'B':44, 'C':19, 'D':17, 'E':17, 'F':15, 'G':16, 'H':17}.items():
        main.column_dimensions[col].width = width
    main.conditional_formatting.add(f'G2:G{main.max_row}', CellIsRule(
        operator='equal', formula=['"Yes"'], fill=PatternFill('solid', fgColor='E2F0D9')))
    method = wb['Methodology']
    method.column_dimensions['A'].width = 29
    method.column_dimensions['B'].width = 110
    for row in method.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical='center')
        method.row_dimensions[row[0].row].height = 46
    summary_ws = wb['Model_Summary']
    summary_ws.column_dimensions['Q'].width = 85
    for row in summary_ws.iter_rows(min_row=2):
        row[16].alignment = Alignment(wrap_text=True, vertical='center')
        summary_ws.row_dimensions[row[0].row].height = 46
    for sheet_name, columns in [('Inference_Details', ['B', 'C']), ('OOF_Predictions', ['B', 'C'])]:
        ws = wb[sheet_name]
        for col in columns:
            for cell in ws[col][1:]:
                cell.alignment = Alignment(wrap_text=True, vertical='center')
                text_width = len(str(cell.value)) + sum(ord(c) > 127 for c in str(cell.value))
                lines = max(1, int(np.ceil(text_width / max(1, ws.column_dimensions[col].width - 2))))
                ws.row_dimensions[cell.row].height = max(ws.row_dimensions[cell.row].height or 15, 15 * lines)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    check = load_workbook(path, read_only=True, data_only=True)
    assert check['PLS_Results'].max_row == 1329
    assert check['PLS_Results'].max_column == 8
    check.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('pls_results_10fold.xlsx'))
    parser.add_argument('--sheet', default=None)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--max-components', type=int, default=40)
    parser.add_argument('--json', type=Path, help='可选：导出机器可读中间结果')
    args = parser.parse_args()
    if args.max_components < 1:
        parser.error('--max-components 至少为 1')
    df = pd.read_excel(args.input, sheet_name=args.sheet or 0)
    features = expected_features()
    assert len(features) == 83 and len(set(features)) == 83
    required = features + TARGETS + ['key']
    missing = [c for c in required if c not in df]
    if missing:
        raise ValueError(f'缺少列：{missing}')
    if df['key'].isna().any():
        raise ValueError('仓库 key 有空值，无法确保分组无泄漏。')
    Xall = df[features].apply(pd.to_numeric, errors='raise').to_numpy(float)
    Xall[~np.isfinite(Xall)] = np.nan
    groupsall = df['key'].astype(str).to_numpy()
    detail, summary, folds, tuning, inference = [], [], [], [], []
    predictions = df[['repo name', 'key']].copy() if 'repo name' in df else df[['key']].copy()
    predictions.insert(0, 'Source_Excel_Row', np.arange(len(df)) + 2)
    names = [display_name(f) for f in features]
    with threadpool_limits(limits=1):
        for target in TARGETS:
            yall = pd.to_numeric(df[target], errors='raise').to_numpy(float)
            valid = np.isfinite(yall)
            X, y, groups = Xall[valid], yall[valid], groupsall[valid]
            outer = splits(groups, args.seed)
            oof, baseline = np.full(len(y), np.nan), np.full(len(y), np.nan)
            fold_id = np.zeros(len(y), dtype=int)
            for number, (train, test) in enumerate(outer, 1):
                k, mse, se, _, minimum = tune(X[train], y[train], groups[train],
                                              args.seed + number, args.max_components)
                f = fit_path(X[train], y[train], k)
                pred = predict_path(f, X[test])[:, k - 1]
                oof[test], baseline[test], fold_id[test] = pred, y[train].mean(), number
                folds.append([target, number, len(train), len(test), len(np.unique(groups[train])),
                              len(np.unique(groups[test])), k, r2_score(y[test], pred),
                              np.sqrt(mean_squared_error(y[test], pred)), mean_absolute_error(y[test], pred)])
                for j in range(len(mse)):
                    tuning.append([target, f'Outer_{number}_inner', j + 1, mse[j], se[j],
                                   j + 1 == k, j + 1 == minimum])
            assert np.isfinite(oof).all()
            k, mse, se, jack_fits, minimum = tune(X, y, groups, args.seed, args.max_components)
            for j in range(len(mse)):
                tuning.append([target, 'Full_data_CV', j + 1, mse[j], se[j], j + 1 == k, j + 1 == minimum])
            f = fit_path(X, y, k)
            beta, beta_std, intercept = coefficients(f, k)
            importance = vip(f, k)
            # 相同成分数、相同原始单位下的十折 delete-group jackknife。
            # 不能直接对十个高度重叠的训练集系数做普通独立样本 t 检验。
            jack = np.stack([coefficients(j, k)[0] for j in jack_fits])
            sd = np.sqrt(9 / 10 * np.sum((jack - jack.mean(axis=0)) ** 2, axis=0))
            tstat = np.divide(beta, sd, out=np.full(83, np.nan), where=sd > 1e-15)
            pvalue = 2 * student_t.sf(np.abs(tstat), df=9)
            qvalue = bh(pvalue)
            crit = student_t.ppf(0.975, df=9)
            cv_r2 = r2_score(y, oof)
            train_r2 = r2_score(y, predict_path(f, X)[:, k - 1])
            q2 = 1 - np.sum((y - oof) ** 2) / np.sum((y - baseline) ** 2)
            for i, source in enumerate(features):
                sig = 'Yes' if pvalue[i] < 0.05 else ('No' if np.isfinite(pvalue[i]) else 'Unavailable')
                detail.append([target, names[i], beta[i], tstat[i], pvalue[i], importance[i], sig, cv_r2])
                inference.append([target, names[i], source, beta_std[i], sd[i], beta[i] - crit * sd[i],
                                  beta[i] + crit * sd[i], qvalue[i], None,
                                  bool(importance[i] >= 1 and qvalue[i] < 0.05)])
            associated = np.flatnonzero((importance >= 1) & (qvalue < 0.05))
            associated = associated[np.argsort(importance[associated])[::-1]]
            top = '；'.join(f'{names[i]} ({"+" if beta[i] > 0 else "−"})' for i in associated[:3])
            summary.append([target, len(y), len(df) - len(y), len(np.unique(groups)), 83, f['rank'], k,
                            train_r2, cv_r2, q2, np.sqrt(mean_squared_error(y, oof)),
                            mean_absolute_error(y, oof), intercept,
                            int(np.sum(pvalue < .05)), int(np.sum(qvalue < .05)), len(associated),
                            top or '无满足 VIP≥1 且类别内 FDR<0.05 的特征'])
            predictions[f'{target}_Actual'] = yall
            for suffix, values in [('OOF', oof), ('Fold', fold_id)]:
                predictions[f'{target}_{suffix}'] = np.nan
                predictions.loc[valid, f'{target}_{suffix}'] = values
            print(f'{target}: n={len(y)}, components={k}, CV_R2={cv_r2:.6f}, important_FDR={len(associated)}', flush=True)
    all_q = bh([row[4] for row in detail])
    for i, q in enumerate(all_q):
        inference[i][8] = q
    methods = [
        ['Source', f'{args.input.name}; sheet={args.sheet or pd.ExcelFile(args.input).sheet_names[0]}'],
        ['模型', 'C1–C16 分别拟合 PLS1（单目标），每个目标完整保留 83 个特征。'],
        ['83 特征组成', '9 连续指标 + 10 分类 dummy + 32 二阶交互 + 32 三阶交互；使用原文件已有列。'],
        ['预处理', '训练折内中位数填补、X 与 y 标准化；验证折只使用训练折参数。目标缺失行按目标单独剔除。'],
        ['原始尺度', '不逆推文件生成前的变换。文件中连续变量和密度似已缩放；原始单位均指输入工作簿存储尺度。'],
        ['仓库分组', f'按 key 分组：{len(df)} 行、{len(np.unique(groupsall))} 个仓库；同一 key 不跨训练与验证折。'],
        ['交叉验证', '外层 10 折评价预测性能；每个外层训练集内再做 10 折选择成分数，防止调参泄漏。'],
        ['选择成分数', f'候选 1–{args.max_components}，不超过训练矩阵秩及样本数−1。选择 MSE 最小值加其标准误范围内的最少成分（1-SE）。'],
        ['1-SE 标准误', '10 个折 MSE 的样本标准差 / sqrt(10)。这是调参启发规则，不是模型性能的正式置信区间。'],
        ['最终模型', '全样本另做 10 折选择最终成分数，再拟合全样本。主表系数及 VIP 来自该最终模型。'],
        ['Coefficient', '输入工作簿尺度上的回归系数：y_hat = Intercept + sum(X_j × Coefficient_j)。截距见 Model_Summary。'],
        ['Standardized_Coefficient', 'X、y 均按全样本标准差标准化的系数，见 Inference_Details，用于尺度不同特征间比较。'],
        ['R_squared', '主表统一为外层 10 折拼接 OOF 预测的 R²：1−SSE/SST；同一目标重复 83 次。不是单个特征的 R²。'],
        ['Train_R2 / Q2', 'Train_R2 为全样本拟合 R²；CV_Q2_vs_mean 以各外层训练折均值为预测基线。负值表示未优于对应基线。'],
        ['VIP', 'VIP_j = sqrt(p × sum_a(SSY_a × w_ja² / ||w_a||²) / sum_a SSY_a)，SSY_a = ||t_a||² q_a²。VIP≥1 为常用筛选阈值。'],
        ['t_stat / p_value', '十折 delete-group jackknife 近似：SE²=(9/10)×sum((beta_(-fold)−mean(beta_(-fold)))²)，t=beta/SE，双侧 t(9) p 值。'],
        ['Jackknife 限制', '留一折拟合固定最终成分数，系数先还原至共同输入尺度。p 值及区间仅为探索性近似，未计入调参不确定性。'],
        ['Significant', 'Yes 表示未校正 p_value<0.05；不等同于 VIP≥1。SE 近零时 t、p 留空并标记 Unavailable。'],
        ['多重检验', 'Inference_Details 提供类别内 83 次检验的 BH FDR，以及全部 1328 次检验的全局 BH FDR。'],
        ['筛选相关因素', 'Model_Summary 依据 VIP≥1 且类别内 FDR<0.05 筛选并按 VIP 排序。正式跨类别发现可再要求全局 FDR<0.05。'],
        ['共线性与解释', '完整 dummy 与交互项线性依赖。保留全部 83 项满足输出要求，但单个系数依赖编码和标准化；不是独立边际效应或因果影响。'],
        ['预测限制', 'PLS 为线性模型，预测可能超出密度范围；未截断，以免掩盖泛化误差。未剔除极端值或对目标作额外变换。'],
        ['输入特征缺失数', int(np.isnan(Xall).sum())],
        ['随机种子', args.seed],
        ['软件', f'Python {platform.python_version()}; numpy {np.__version__}; pandas {pd.__version__}; scipy {scipy.__version__}; sklearn {sklearn.__version__}'],
        ['PLS 文档', 'https://scikit-learn.org/stable/modules/generated/sklearn.cross_decomposition.PLSRegression.html'],
        ['Jackknife 文档', 'https://search.r-project.org/CRAN/refmans/pls/html/jack.test.html'],
        ['Jackknife 方差', 'https://search.r-project.org/CRAN/refmans/pls/html/var.jack.html'],
        ['复现', 'python pls_analysis_10fold.py --input "rq3.1_filtered_by_key.xlsx" --output "pls_results_10fold.xlsx"'],
    ]
    tables = {
        'PLS_Results': pd.DataFrame(detail, columns=['Target', 'Feature', 'Coefficient', 't_stat', 'p_value', 'VIP', 'Significant', 'R_squared']),
        'Model_Summary': pd.DataFrame(summary, columns=['Target', 'N', 'Missing_Y', 'Repositories', 'Features', 'Centered_X_Rank', 'Components', 'Train_R2', 'CV_R2', 'CV_Q2_vs_mean', 'CV_RMSE', 'CV_MAE', 'Intercept', 'P_lt_005_Count', 'FDR_lt_005_Count', 'VIP_FDR_Count', 'Top_Associated_Features']),
        'CV_Details': pd.DataFrame(folds, columns=['Target', 'Fold', 'Train_N', 'Test_N', 'Train_Repositories', 'Test_Repositories', 'Components', 'R2', 'RMSE', 'MAE']),
        'OOF_Predictions': predictions,
        'Inference_Details': pd.DataFrame(inference, columns=['Target', 'Feature', 'Source_Feature', 'Standardized_Coefficient', 'Jackknife_SE', 'Approx_CI95_Lower', 'Approx_CI95_Upper', 'FDR_within_target', 'FDR_global', 'VIP_and_FDR']),
        'Tuning': pd.DataFrame(tuning, columns=['Target', 'Scope', 'Components', 'Mean_CV_MSE', 'SE_CV_MSE', 'Selected_1SE', 'Minimum_MSE']),
        'Methodology': pd.DataFrame(methods, columns=['Item', 'Description']),
    }
    assert len(tables['PLS_Results']) == 1328
    assert tables['PLS_Results'].groupby('Target').size().eq(83).all()
    write_excel(tables, args.output)
    if args.json:
        payload = {name: [list(frame.columns)] + [[clean(v) for v in row]
                   for row in frame.itertuples(index=False, name=None)] for name, frame in tables.items()}
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    print(f'已保存：{args.output.resolve()}', flush=True)


if __name__ == '__main__':
    main()
