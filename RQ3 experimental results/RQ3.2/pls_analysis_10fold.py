"""83 特征、6 个目标的 PLS1 回归，按仓库分组的嵌套 10 折验证。

安装：python -m pip install numpy pandas scipy scikit-learn openpyxl threadpoolctl
运行：python pls_analysis_10fold.py --input "rq3.2_filtered_by_key.xlsx" --output "pls_results_10fold.xlsx"
默认每目标1000次仓库簇bootstrap；可用 --bootstrap / --max-components 调整。
"""
import argparse
import hashlib
import platform
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.stats import norm
from sklearn.cross_decomposition import PLSRegression
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule

TARGETS = {
    'BLOCKER issue density': 'BLOCKER密度',
    'CRITICAL issue density': 'CRITICAL密度',
    'MAJOR issue density': 'MAJOR密度',
    'MINOR issue density': 'MINOR密度',
    'INFO issue density': 'INFO密度',
    'Remediation Time_minute': '预估修复时间',
}
LEVELS = {'Medium': '中型', 'MedSmall': '中小型', 'Large': '大型', 'Small': '小型'}


def feature_label(name):
    prefixes = [('Code_x_Scale_x_Language_', '代码×项目×语言_'),
                ('Code_x_Scale_', '代码×项目_'), ('Code_x_Language_', '代码×语言_'),
                ('Scale_x_Language_', '项目×语言_'), ('CodeType_', '代码类型_'),
                ('ProjectScale_', '项目分组_'), ('Language_', '语言_')]
    for prefix, label in prefixes:
        if name.startswith(prefix):
            return label + '×'.join(LEVELS.get(p, p) for p in name[len(prefix):].split('_x_'))
    return name


def group_folds(groups, seed, k=10):
    """确定性洗牌后按行数平衡分配仓库；同一仓库不会跨折。"""
    unique, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    if len(unique) < k:
        raise ValueError('可用独立仓库数不足10。')
    order = np.random.default_rng(seed).permutation(len(unique))
    order = order[np.argsort(-counts[order], kind='stable')]
    sizes, assignment = np.zeros(k, dtype=int), np.empty(len(unique), dtype=int)
    for g in order:
        f = int(np.argmin(sizes))
        assignment[g] = f
        sizes[f] += counts[g]
    labels = assignment[inverse]
    return [(np.flatnonzero(labels != f), np.flatnonzero(labels == f)) for f in range(k)]


def fit_model(x, y, components):
    """所有均值、标准差仅从当前训练数据拟合。"""
    sx, sy = StandardScaler(), StandardScaler()
    z = sx.fit_transform(x)
    v = sy.fit_transform(y.reshape(-1, 1)).ravel()
    if np.var(v) == 0:
        raise ValueError('当前训练目标为常量，无法估计PLS。')
    rank = np.linalg.matrix_rank(z)
    a = min(components, rank, len(y) - 1)
    if a < 1:
        raise ValueError('当前训练特征矩阵没有有效秩。')
    model = PLSRegression(n_components=a, scale=False, max_iter=1000)
    model.fit(z, v)
    return model, sx, sy


def predict(fit, x):
    model, sx, sy = fit
    return sy.inverse_transform(model.predict(sx.transform(x)).reshape(-1, 1)).ravel()


def select_components(x, y, groups, seed, maximum):
    """内层10折最小合并MSE，使用PLS前缀路径避免重复拟合。"""
    folds = group_folds(groups, seed)
    cap = min(maximum, *(np.linalg.matrix_rank(x[t] - x[t].mean(0)) for t, _ in folds))
    sse = np.zeros(cap)
    for train, valid in folds:
        model, sx, sy = fit_model(x[train], y[train], cap)
        for a in range(1, cap + 1):
            w, p = model.x_weights_[:, :a], model.x_loadings_[:, :a]
            beta = w @ np.linalg.pinv(p.T @ w) @ model.y_loadings_[:, :a].T
            pv = sy.inverse_transform(sx.transform(x[valid]) @ beta).ravel()
            sse[a - 1] += np.sum((y[valid] - pv) ** 2)
    mse = sse / len(y)
    return int(np.argmin(mse) + 1), mse


def vip(model):
    explained = np.sum(model.x_scores_ ** 2, axis=0) * np.sum(model.y_loadings_ ** 2, axis=0)
    weights = model.x_weights_ ** 2
    weights /= weights.sum(axis=0)
    return np.sqrt(weights.shape[0] * (weights @ explained) / explained.sum())


def bh(p):
    order = np.argsort(p)
    q = np.minimum.accumulate((p[order] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    result = np.empty_like(q)
    result[order] = np.minimum(q, 1)
    return result


def bootstrap_coefficients(x, y, groups, fit, components, repetitions, seed):
    """整仓库重抽样；每次重新标准化，系数再转成全样本标准差单位。"""
    _, full_x, full_y = fit
    unique, inv = np.unique(groups, return_inverse=True)
    rows = [np.flatnonzero(inv == g) for g in range(len(unique))]
    rng = np.random.default_rng(seed)
    estimates = []
    for b in range(repetitions):
        ix = np.concatenate([rows[g] for g in rng.integers(len(rows), size=len(rows))])
        m, sx, sy = fit_model(x[ix], y[ix], components)
        estimates.append(m.coef_.ravel() * (sy.scale_[0] / full_y.scale_[0]) * full_x.scale_ / sx.scale_)
        if (b + 1) % 250 == 0:
            print(f'  bootstrap {b + 1}/{repetitions}', flush=True)
    return np.asarray(estimates)


def format_book(writer):
    for ws in writer.book.worksheets:
        ws.freeze_panes = 'C2' if ws.title in ('PLS结果', '推断补充') else 'A2'
        ws.auto_filter.ref = ws.dimensions
        ws.sheet_view.showGridLines = True
        ws.row_dimensions[1].height = 27
        for cell in ws[1]:
            cell.font = Font(name='Microsoft YaHei', size=10, bold=True)
            cell.fill = PatternFill('solid', fgColor='E8EEF4')
            cell.alignment = Alignment(vertical='center', horizontal='left')
            cell.border = Border(bottom=Side(style='thin', color='8795A5'))
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.font = Font(name='Microsoft YaHei', size=10)
                cell.alignment = Alignment(vertical='center')
                if isinstance(cell.value, (float, np.floating)):
                    cell.number_format = '0.0000'
        for col in ws.columns:
            longest = max(sum(2 if ord(ch) > 127 else 1 for ch in str(c.value or '')) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(64, max(14, longest + 3))
        if ws.title in ('PLS结果', '推断补充'):
            ws.column_dimensions['A'].width = 22
            ws.column_dimensions['B'].width = 53
        if ws.title == 'PLS结果':
            for c in ws['D'][1:]:
                c.number_format = '0.000E+00'
            ws.conditional_formatting.add(f'D2:D{ws.max_row}', CellIsRule(operator='lessThan', formula=['0.05'], fill=PatternFill('solid', fgColor='E2EFDA')))
        if ws.title == '推断补充':
            for row in ws.iter_rows(min_row=2, min_col=8, max_col=9):
                for cell in row:
                    cell.number_format = '0.000E+00'
        if ws.title == '成分选择':
            for cell in ws['C'][1:]:
                cell.number_format = '0.00000000'
        if ws.title == '方法说明':
            ws.column_dimensions['A'].width = 25
            ws.column_dimensions['B'].width = 108
            for row in ws.iter_rows(min_row=2):
                row[1].alignment = Alignment(wrap_text=True, vertical='center')
                ws.row_dimensions[row[0].row].height = 45


def run(args):
    source = Path(args.input)
    df = pd.read_excel(source, sheet_name=args.sheet)
    df.columns = df.columns.str.strip()
    required = {'repo name', 'key', *TARGETS}
    if not required.issubset(df.columns):
        raise ValueError(f'缺少字段：{required - set(df.columns)}')
    features = [c for c in df.columns if c not in required]
    if len(features) != 83 or len(set(features)) != 83:
        raise ValueError(f'预期83个不重复特征，实际{len(features)}个。')
    if df[['repo name', 'key']].isna().any().any():
        raise ValueError('仓库标识缺失，不能可靠地分组交叉验证。')
    numeric = df[features + list(TARGETS)].apply(pd.to_numeric, errors='raise')
    if not np.isfinite(numeric.to_numpy(float)).all():
        raise ValueError('检测到缺失或非有限数值，请明确处理规则后再运行。')
    x = numeric[features].to_numpy(float)
    groups = df['repo name'].astype(str).str.strip().to_numpy()
    splits = group_folds(groups, args.seed)
    for train, valid in splits:
        assert not set(groups[train]) & set(groups[valid])
    result_rows, inference_rows, summary_rows, fold_rows, tuning_rows = [], [], [], [], []
    predictions = df[['repo name', 'key']].copy()
    predictions.insert(0, 'Source_Excel_Row', np.arange(len(df)) + 2)
    fold_ids = np.zeros(len(df), dtype=int)
    for fold, (_, valid) in enumerate(splits, 1):
        fold_ids[valid] = fold
    predictions['Fold'] = fold_ids
    for ti, (target, label) in enumerate(TARGETS.items()):
        print(f'{label}: nested 10-fold CV', flush=True)
        y = numeric[target].to_numpy(float)
        oof, baseline = np.empty(len(y)), np.empty(len(y))
        for fold, (train, valid) in enumerate(splits, 1):
            a, _ = select_components(x[train], y[train], groups[train], args.seed + fold, args.max_components)
            fitted = fit_model(x[train], y[train], a)
            pred = predict(fitted, x[valid])
            oof[valid], baseline[valid] = pred, y[train].mean()
            fold_rows.append([label, fold, len(train), len(valid), a, r2_score(y[valid], pred), np.sqrt(mean_squared_error(y[valid], pred)), mean_absolute_error(y[valid], pred)])
        best, losses = select_components(x, y, groups, args.seed, args.max_components)
        tuning_rows.extend([[label, a, loss, a == best] for a, loss in enumerate(losses, 1)])
        fitted = fit_model(x, y, best)
        model, sx, sy = fitted
        beta, importance = model.coef_.ravel(), vip(model)
        boot = bootstrap_coefficients(x, y, groups, fitted, best, args.bootstrap, args.seed + 100 + ti)
        se = boot.std(axis=0, ddof=1)
        pvals = np.full(83, np.nan)
        good = se > 0
        pvals[good] = 2 * norm.sf(np.abs(beta[good] / se[good]))
        ci = np.quantile(boot, [0.025, 0.975], axis=0)
        score = r2_score(y, oof)
        for j in np.argsort(-importance, kind='stable'):
            result_rows.append([label, feature_label(features[j]), beta[j], pvals[j], bool(pvals[j] < .05), importance[j], score])
            inference_rows.append([label, feature_label(features[j]), features[j], beta[j] * sy.scale_[0] / sx.scale_[j], se[j], ci[0,j], ci[1,j], pvals[j]])
        summary_rows.append([label, len(y), len(np.unique(groups)), 83, best, score, r2_score(y, predict(fitted, x)), np.sqrt(mean_squared_error(y, oof)), mean_absolute_error(y, oof), np.sqrt(mean_squared_error(y, baseline)), int(np.sum(pvals < .05)), int(np.sum(importance >= 1))])
        predictions[label + '_实际'] = y
        predictions[label + '_OOF预测'] = oof
        print(f'{label}: components={best}, OOF R2={score:.6f}', flush=True)
    results = pd.DataFrame(result_rows, columns=['Target','Feature','Coefficient','P-Value','Significant (p<0.05)','VIP','R_squared'])
    inference = pd.DataFrame(inference_rows, columns=['Target','Feature','Source_feature','Coefficient_input_scale','Bootstrap_SE_std','CI95_low_std','CI95_high_std','P_value_approx'])
    finite = np.isfinite(inference['P_value_approx'])
    inference['BH_FDR_q_all_498'] = np.nan
    inference.loc[finite, 'BH_FDR_q_all_498'] = bh(inference.loc[finite, 'P_value_approx'].to_numpy())
    inference['FDR_significant_q<0.05'] = inference['BH_FDR_q_all_498'] < .05
    summary = pd.DataFrame(summary_rows, columns=['Target','N_rows','N_repos','N_features','N_components','R2_OOF_10fold','R2_train','RMSE_OOF','MAE_OOF','RMSE_mean_baseline','N_p<0.05','N_VIP>=1'])
    notes = [
        ('输入文件', source.name), ('输入SHA256', hashlib.sha256(source.read_bytes()).hexdigest()),
        ('目标与特征', '5个密度目标（BLOCKER/CRITICAL/MAJOR/MINOR/INFO）及预估修复时间，共6个独立PLS1模型；排除两个标识及全部6个目标，保留83个特征。'),
        ('特征结构', '9个连续指标 + 10个类别哑变量 + 32个二阶交互项 + 32个三阶交互项 = 83。使用原表编码，不重新生成交互项。'),
        ('10折验证', '按repo name分组并确定性洗牌、按记录数平衡分折。同一仓库不跨折；外层10折产生每条记录一次的留出预测；内层10折选成分数。'),
        ('成分选择', f'候选1至{args.max_components}，受各训练集中心化X的有效秩限制。以合并验证MSE最小值选择，平局取较小值。最终全样本模型另用10折选择成分数。'),
        ('标准化', '每次仅用当前训练样本拟合X及y均值、标准差，之后拟合PLS(scale=False)。无缺失值；未来输入含缺失/无穷值时脚本报错，不静默填补。'),
        ('Coefficient', '全样本最终模型的标准化系数：X增加1个全样本标准差时，y预测值变化的标准差数。正负仅表示模型内关联方向。原输入尺度系数另见推断补充。'),
        ('R_squared', '外层10折所有OOF预测合并计算1-SSE/SST；同一目标83行相同。不是训练R²，也不是各折R²的平均值。负值表示OOF预测弱于全体均值参照。'),
        ('VIP', 'VIP_j=sqrt(p*sum_a(SSY_a*w_ja²/||w_a||²)/sum_a SSY_a)，SSY_a=||t_a||²*q_a²，p=83。按每个目标VIP降序排列；VIP>=1是常用筛选规则，不是显著性检验。'),
        ('P值计算', f'仓库簇bootstrap {args.bootstrap}次，每次重抽仓库并保留仓库全部行，重新标准化和拟合；固定全样本选择的成分数。系数转换回相同标准差单位；p=2*Phi(-abs(beta/SE_boot))。'),
        ('推断限制', 'P值为bootstrap标准误正态近似，非OLS精确t检验；未涵盖成分选择不确定性，偏斜/稀疏特征下可能不可靠。推断补充列出百分位95%区间及全部498次检验的BH-FDR。主表Significant仅按未校正p<0.05。'),
        ('共线性与因果', '完整类别哑变量与全部交互项线性相关；PLS可做预测，但单个系数不是唯一可识别的独立因果效应。不得将显著性或VIP解释为因果影响。'),
        ('数据尺度', '原表目标数值均在0–1内，疑似预先归一化。未提供变换参数，因此预测、RMSE和MAE均保留输入尺度；Remediation Time_minute不能直接解释为实际分钟。'),
        ('预处理限制', '无法确认输入文件归一化是否使用过全体数据。本脚本新增的标准化均在训练折内部完成，但无法撤销来源文件可能存在的预处理泄漏。'),
        ('重复与权重', f'{len(df)}条记录来自{len(np.unique(groups))}个仓库；保留重复仓库记录。模型及评价按行加权，bootstrap和分折按仓库。'),
        ('预测边界', '使用线性PLS，预测不截断；密度或修复时间可能出现负预测，保留以真实反映模型误差。'),
        ('随机种子', str(args.seed)), ('全样本中心化X有效秩', str(np.linalg.matrix_rank(x-x.mean(0)))),
        ('软件版本', f'Python {platform.python_version()}; numpy {np.__version__}; pandas {pd.__version__}; scipy {scipy.__version__}; sklearn {sklearn.__version__}'),
        ('PLS参考', 'https://scikit-learn.org/stable/modules/generated/sklearn.cross_decomposition.PLSRegression.html'),
        ('复现命令', 'python pls_analysis_10fold.py --input rq3.2_filtered_by_key.xlsx --output pls_results_10fold.xlsx --bootstrap 1000 --max-components 20 --seed 2026'),
    ]
    mapping = pd.DataFrame({'Feature': [feature_label(c) for c in features], 'Source_feature': features})
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        for name, data in [('PLS结果', results), ('模型汇总', summary), ('各折评估', pd.DataFrame(fold_rows, columns=['Target','Fold','N_train','N_test','N_components','R2','RMSE','MAE'])), ('推断补充', inference), ('折外预测', predictions), ('成分选择', pd.DataFrame(tuning_rows, columns=['Target','N_components','CV_MSE_full_data','Selected'])), ('特征映射', mapping), ('方法说明', pd.DataFrame(notes, columns=['项目','说明']))]:
            data.to_excel(writer, sheet_name=name, index=False)
        format_book(writer)
    assert results.groupby('Target').size().eq(83).all() and len(results) == 498
    print(summary.to_string(index=False), flush=True)
    print(f'Saved: {output.resolve()}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', default='pls_results_10fold.xlsx')
    parser.add_argument('--sheet', default=0, help='Excel工作表名称；默认首表')
    parser.add_argument('--bootstrap', type=int, default=1000)
    parser.add_argument('--max-components', type=int, default=20)
    parser.add_argument('--seed', type=int, default=2026)
    args = parser.parse_args()
    if args.bootstrap < 100 or args.max_components < 1:
        parser.error('--bootstrap至少100，--max-components至少1')
    with threadpool_limits(limits=1):
        run(args)
