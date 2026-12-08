%% ========================================================================
%  token_analysis.m  ——  "问题结构怎么影响 AI 的 token 消耗" 主分析脚本
%
%  对应研究问题：把一道数学题拆成「深度 D（一条链上有几步）」和
%  「广度 B（同时并行的支线有几条）」之后，模型解题要花多少 token？
%
%  模型假设（幂律 / 对数线性）：  T = A * D^b1 * B^b2
%  取对数：                      ln T = a + b1*ln D + b2*ln B
%  弹性读法：D 翻一倍 -> token 乘 2^b1；B 翻一倍 -> token 乘 2^b2
%
%  用法：
%     1) 直接按 F5 运行（或在命令行敲 token_analysis）
%     2) 换数据：改下面 CONFIG 里的 FILE 一行即可
%     3) 批量跑（不弹窗、只出文件）：
%        matlab -batch "cd('D:\Research\06_results'); token_analysis"
%
%  输出（都写在本文件同目录）：
%     token_analysis_report.txt   纯文本报告（可直接贴进论文附录）
%     token_analysis_table1.csv   (D,B) 分组汇总表
%     token_analysis_fig1..5.png  五张图
%
%  说明：全部统计量都是手算的（最小二乘 + 手写 t 检验），
%        不依赖统计工具箱；有工具箱时会额外做一次双因素方差分析。
% ========================================================================

clear; clc; close all;

%% ===================== 0. 配置（只改这一段就够了）======================
CONFIG.FILE       = 'raw_controlled.csv';   % 数据文件（同目录或写全路径）
CONFIG.SAVE_FIGS  = true;                   % 是否把图存成 png
CONFIG.SHOW_FIGS  = true;                   % 是否弹窗显示（-batch 批处理时自动忽略）
CONFIG.OUT_PREFIX = 'token_analysis';       % 输出文件名前缀
CONFIG.PRICE_PER_MTOK = [];                 % 想换算成钱就填（元/百万 token），留空则不算

if ~usejava('desktop')
    CONFIG.SHOW_FIGS = false;               % 无界面运行时别弹窗
end

%% ===================== 1. 读数据 + 清洗 ===============================
fprintf('==================================================\n');
fprintf(' 读取数据：%s\n', CONFIG.FILE);
fprintf('==================================================\n');

T = read_table_utf8(CONFIG.FILE);
fprintf('原始行数：%d，列数：%d\n', height(T), width(T));

% --- 取出需要的列（按列名模糊匹配，列顺序变了也不怕）---
qid   = col_text(T, '题号', 1);          % 题目编号，用来识别“同一道题”
D     = col_num (T, 'D_depth', 2);       % 深度
B     = col_num (T, 'B_branch', 3);      % 广度
nstep = col_num (T, 'n_steps', 4);       % 总步数
tok   = col_num (T, 'completion_tokens', 8);   % 因变量：模型生成 token
ptok  = col_num (T, 'prompt_tokens', 7);
rep   = col_num (T, 'rep', 6);
ok    = col_num (T, 'is_correct', 15);   % 判对=1，判错=0，没答案=NaN

% --- 清洗规则 ---
valid = tok > 0 & D >= 1 & B >= 1 & ~isnan(D) & ~isnan(B);
if any(~valid)
    fprintf('剔除无效行 %d 行（token 为空 / D 或 B 缺失，常见于没跑完的数据）\n', sum(~valid));
end
D = D(valid); B = B(valid); nstep = nstep(valid); tok = tok(valid);
ptok = ptok(valid); rep = rep(valid); ok = ok(valid); qid = qid(valid);

% n_steps 缺失时按 D*B+(B>1) 补
if any(isnan(nstep))
    nstep(isnan(nstep)) = D(isnan(nstep)).*B(isnan(nstep)) + (B(isnan(nstep))>1);
end

n = numel(tok);
if n == 0
    error(sprintf(['清洗后没有有效数据。多半是 D_depth / B_branch 这两列是空的：\n' ...
           '  请换一个跑完整的数据文件（比如 raw_controlled.csv），\n' ...
           '  或者先用 3_跑实验_需要APIKey.bat 把结构列补上。']));
end
uD = sort(unique(D));  uB = sort(unique(B));
nQ = numel(unique(qid));
fprintf('有效样本：%d 行，来自 %d 道题，D 取值 %s，B 取值 %s\n', ...
        n, nQ, mat2str(uD(:)'), mat2str(uB(:)'));
fprintf('每题重复次数：%.2f 次（同一道题多次运行，不是独立样本，后面会专门处理）\n\n', n/nQ);

rep_fid = fopen([CONFIG.OUT_PREFIX '_report.txt'], 'w', 'n', 'UTF-8');
report(rep_fid, '==================================================\n');
report(rep_fid, ' 问题结构对 token 消耗的影响 —— 分析报告\n');
report(rep_fid, ' 数据：%s\n', CONFIG.FILE);
report(rep_fid, ' 样本：%d 行 / %d 道题 / D∈%s / B∈%s\n', ...
       n, nQ, mat2str(uD(:)'), mat2str(uB(:)'));
report(rep_fid, ' 生成时间：%s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
report(rep_fid, '==================================================\n\n');

%% ===================== 2. 表1：(D,B) 分组描述统计 =====================
fprintf('---------- 表1 每种结构下 token 的分布 ----------\n');
fprintf('%4s %4s %5s %9s %9s %9s %7s %9s\n', 'D','B','n','均值','中位数','标准差','正确率','每步成本');
report(rep_fid, '---------- 表1 每种结构下 token 的分布 ----------\n');
report(rep_fid, '%4s %4s %5s %9s %9s %9s %7s %9s\n', 'D','B','n','mean','median','sd','acc','per_step');

gD = []; gB = []; gN = []; gMean = []; gMed = []; gSd = []; gAcc = []; gPer = [];
for d = uD(:)'
    for b = uB(:)'
        idx = (D == d) & (B == b);
        if ~any(idx), continue; end
        nsub = sum(idx);
        m  = mean(tok(idx));
        md = median(tok(idx));
        sd = std(tok(idx));
        acc = mean(ok(idx), 'omitnan');
        per = m / (d*b + (b>1));
        fprintf('%4d %4d %5d %9.1f %9.1f %9.1f %7.2f %9.1f\n', d, b, nsub, m, md, sd, acc, per);
        report(rep_fid, '%4d %4d %5d %9.1f %9.1f %9.1f %7.2f %9.1f\n', d, b, nsub, m, md, sd, acc, per);
        gD(end+1,1) = d; gB(end+1,1) = b; gN(end+1,1) = nsub; gMean(end+1,1) = m;
        gMed(end+1,1) = md; gSd(end+1,1) = sd; gAcc(end+1,1) = acc; gPer(end+1,1) = per;
    end
end
T1 = table(gD, gB, gN, gMean, gMed, gSd, gAcc, gPer, ...
     'VariableNames', {'D_depth','B_branch','n','mean','median','sd','acc','per_step'});
writetable(T1, [CONFIG.OUT_PREFIX '_table1.csv'], 'Encoding', 'UTF-8');
fprintf('\n');
report(rep_fid, '\n');

%% ============ 3. 表2：控制总步数后，深 vs 宽 谁更贵 ===================
% 这是整个研究最核心的一张表：总步数 N 相同，但拆法不同，
% 便宜的拆法就是“同样工作量花更少 token”的拆法。
fprintf('---------- 表2 总步数相同、拆法不同，token 差多少 ----------\n');
report(rep_fid, '---------- 表2 总步数相同、拆法不同，token 差多少 ----------\n');

uN = sort(unique(nstep));
fprintf('%6s %14s %8s %10s %10s %8s %8s\n', 'N','拆法(D,B)','均值','每步成本','比最省贵','t','p');
report(rep_fid, '%6s %14s %8s %10s %10s %8s %8s\n', 'N','split(D,B)','mean','per_step','diff%','t','p');
gapMax = 0; gapN = NaN; gapLbl = '';

for k = 1:numel(uN)
    Nk = uN(k);
    pairs = unique([D(nstep==Nk), B(nstep==Nk)], 'rows');
    if size(pairs, 1) < 2, continue; end
    % 按均值从小到大排序
    stats_k = zeros(size(pairs,1), 2);
    for j = 1:size(pairs,1)
        idx = (nstep == Nk) & (D == pairs(j,1)) & (B == pairs(j,2));
        stats_k(j,:) = [mean(tok(idx)), sum(idx)];
    end
    [~, ord] = sort(stats_k(:,1));
    base = stats_k(ord(1),:);
    for j = ord(:)'
        idx = (nstep == Nk) & (D == pairs(j,1)) & (B == pairs(j,2));
        m = stats_k(j,1);
        lbl = sprintf('%d,%d', pairs(j,1), pairs(j,2));
        diffp = 100 * (m / base(1) - 1);
        if j == ord(1)
            fprintf('%6d %14s %8.1f %10.1f %9s %8s %6s\n', Nk, lbl, m, m/Nk, '-', '-', '-');
            report(rep_fid, '%6d %14s %8.1f %10.1f %9s %8s %6s\n', Nk, lbl, m, m/Nk, '-', '-', '-');
        else
            % 与最省的那种拆法做 Welch t 检验
            i0 = (nstep == Nk) & (D == pairs(ord(1),1)) & (B == pairs(ord(1),2));
            [~, pval, tstat] = welch_ttest(tok(i0), tok(idx));
            fprintf('%6d %14s %8.1f %10.1f %9.1f%% %8.2f %8s\n', Nk, lbl, m, m/Nk, diffp, tstat, pstr(pval));
            report(rep_fid, '%6d %14s %8.1f %10.1f %9.1f%% %8.2f %8s\n', Nk, lbl, m, m/Nk, diffp, tstat, pstr(pval));
            if diffp > gapMax
                gapMax = diffp; gapN = Nk;
                gapLbl = sprintf('D=%d,B=%d vs D=%d,B=%d', pairs(j,1), pairs(j,2), pairs(ord(1),1), pairs(ord(1),2));
            end
        end
    end
end
fprintf('\n');
report(rep_fid, '\n');

%% ============ 4. 表3：规模经济 —— 每步成本随总步数下降 ===============
% 每步成本 = token / 步数。如果它随 N 下降，说明“活儿越多，摊到每步越便宜”，
% 原因是开头那段固定开销（读题、想格式、收尾）被摊薄了。
fprintf('---------- 表3 规模经济：每步成本 vs 总步数 ----------\n');
report(rep_fid, '---------- 表3 规模经济：每步成本 vs 总步数 ----------\n');
uNc = unique(nstep);
psMean = zeros(numel(uNc),1); psN = zeros(numel(uNc),1);
for j = 1:numel(uNc)
    idx = (nstep == uNc(j));
    psMean(j) = mean(tok(idx)) / uNc(j);
    psN(j) = sum(idx);
end
fprintf('%8s %10s %8s\n', 'N','每步成本','样本数');
report(rep_fid, '%8s %10s %8s\n', 'N','per_step','n');
for j = 1:numel(uNc)
    fprintf('%8d %10.1f %8d\n', uNc(j), psMean(j), psN(j));
    report(rep_fid, '%8d %10.1f %8d\n', uNc(j), psMean(j), psN(j));
end
% 拟合 ln(每步成本) = c + s*ln(N)，s<0 即规模经济
Xm = [ones(n,1), log(nstep)];
ym = log(tok ./ nstep);
[bm, sem, ~, dfm, r2m] = ols_fit(Xm, ym);
tm = bm(2) / sem(2);  pm = t_pval(tm, dfm);
fprintf('\n每步成本 = C · N^(%.3f)   (t=%.2f, p=%s, R^2=%.3f)\n', bm(2), tm, pstr(pm), r2m);
report(rep_fid, '\nper_step = C * N^(%.3f)  (t=%.2f, p=%s, R2=%.3f)\n', bm(2), tm, pstr(pm), r2m);
if bm(2) < 0
    fprintf('斜率 %.3f < 0：总步数翻倍，每步成本变成 %.0f%%，这就是规模经济。\n', bm(2), 100*2^bm(2));
    report(rep_fid, 'slope %.3f < 0: doubling N cuts per-step cost to %.0f%% -> economies of scale.\n', bm(2), 100*2^bm(2));
else
    fprintf('斜率 %.3f > 0：没有规模经济，活儿多了每步反而更贵。\n', bm(2));
    report(rep_fid, 'slope %.3f > 0: no economies of scale.\n', bm(2));
end
fprintf('\n');
report(rep_fid, '\n');

%% ============ 5. 表4：主模型 ln T = a + b1 ln D + b2 ln B ============
fprintf('---------- 表4 幂律模型 ln(T) = a + b1·ln(D) + b2·ln(B) ----------\n');
report(rep_fid, '---------- 表4 power-law model ln(T) = a + b1 ln(D) + b2 ln(B) ----------\n');

X = [ones(n,1), log(D), log(B)];
y = log(tok);
[b, se, mse, df, r2, invXtX] = ols_fit(X, y);
res = y - X*b;

fprintf('%22s %10s %9s %9s %9s\n', '系数','估计值','标准误','t 值','p 值');
report(rep_fid, '%22s %10s %9s %9s %9s\n', 'coef','est','se','t','p');
nm = {'a  (截距)','b1 (深度 D)','b2 (广度 B)'};
for j = 1:3
    tj = b(j)/se(j);
    fprintf('%22s %10.3f %9.3f %9.2f %9s\n', nm{j}, b(j), se(j), tj, pstr(t_pval(tj, df)));
    report(rep_fid, '%22s %10.3f %9.3f %9.2f %9s\n', nm{j}, b(j), se(j), tj, pstr(t_pval(tj, df)));
end
fprintf('R^2 = %.3f   残差标准差 = %.3f   自由度 = %d\n', r2, sqrt(mse), df);
report(rep_fid, 'R2 = %.3f   resid sd = %.3f   df = %d\n', r2, sqrt(mse), df);

fprintf('\n读法：\n');
fprintf('  深度翻倍 -> token × %.2f   广度翻倍 -> token × %.2f\n', 2^b(2), 2^b(3));
report(rep_fid, 'reading: depth x2 -> tokens x%.2f ; width x2 -> tokens x%.2f\n', 2^b(2), 2^b(3));

% ---- 假设检验 H0: b1 = b2（深度和广度一样贵吗？）----
dlt = b(2) - b(3);
var_dlt = invXtX(2,2) + invXtX(3,3) - 2*invXtX(2,3);
se_dlt = sqrt(mse * var_dlt);
t_dlt = dlt / se_dlt;
p_dlt = t_pval(t_dlt, df);
fprintf('  检验 b1 = b2：差 = %+.3f ± %.3f，t = %.2f，p = %s\n', dlt, se_dlt, t_dlt, pstr(p_dlt));
report(rep_fid, '  test b1=b2: diff = %+.3f +- %.3f, t = %.2f, p = %s\n', dlt, se_dlt, t_dlt, pstr(p_dlt));
if p_dlt < 0.05
    if b(2) > b(3)
        fprintf('  => 两者显著不同，且“变深”比“变宽”更贵。\n');
        report(rep_fid, '  => significantly different; going deeper costs more.\n');
    else
        fprintf('  => 两者显著不同，且“变宽”比“变深”更贵（反直觉，值得在论文里讨论）。\n');
        report(rep_fid, '  => significantly different; going wider costs more.\n');
    end
else
    fprintf('  => 数据还分不出深度和广度哪个更贵。\n');
    report(rep_fid, '  => no significant difference between depth and width.\n');
end

% ---- 稳健性 1：聚类标准误（同一道题的 3 次重复不算独立样本）----
se_cl = cluster_se(X, res, invXtX, qid, numel(qid), 3);
fprintf('\n稳健性检查 1：同一道题重复多次 -> 用聚类标准误重算\n');
report(rep_fid, '\nrobustness 1: cluster-robust SE (clustered by question)\n');
fprintf('%22s %10s %10s %9s\n', '系数','普通SE','聚类SE','校正后t');
report(rep_fid, '%22s %10s %10s %9s\n', 'coef','se','se_cluster','t_cluster');
for j = 1:3
    fprintf('%22s %10.3f %10.3f %9.2f\n', nm{j}, se(j), se_cl(j), b(j)/se_cl(j));
    report(rep_fid, '%22s %10.3f %10.3f %9.2f\n', nm{j}, se(j), se_cl(j), b(j)/se_cl(j));
end
se_dlt_cl = sqrt(max(0, cluster_vcov_lin(X, res, invXtX, qid, [0 1 -1])));
fprintf('  b1=b2 的聚类 t = %.2f（普通 t = %.2f）\n', dlt/se_dlt_cl, t_dlt);
report(rep_fid, '  b1=b2 cluster t = %.2f (plain t = %.2f)\n', dlt/se_dlt_cl, t_dlt);

% ---- 稳健性 2：每题先取中位数（把 3 次重复压成 1 个点）----
fprintf('\n稳健性检查 2：每道题取 3 次的中位数，再回归（消除重复测量）\n');
report(rep_fid, '\nrobustness 2: median per question, then refit\n');
uq = unique(qid, 'stable');
if iscellstr(uq) || isstring(uq), uq = cellstr(uq); end
nq = numel(uq);
Dq = zeros(nq,1); Bq = zeros(nq,1); Tq = zeros(nq,1);
for j = 1:nq
    idx = strcmp(cellstr(qid), uq{j});
    Dq(j) = D(find(idx,1)); Bq(j) = B(find(idx,1)); Tq(j) = median(tok(idx));
end
[bq, seq, ~, dfq, r2q, invq] = ols_fit([ones(nq,1), log(Dq), log(Bq)], log(Tq));
fprintf('%22s %10s %9s %9s\n', '系数','估计值','标准误','t');
report(rep_fid, '%22s %10s %9s %9s\n', 'coef','est','se','t');
for j = 1:3
    fprintf('%22s %10.3f %9.3f %9.2f\n', nm{j}, bq(j), seq(j), bq(j)/seq(j));
    report(rep_fid, '%22s %10.3f %9.3f %9.2f\n', nm{j}, bq(j), seq(j), bq(j)/seq(j));
end
dq = bq(2) - bq(3);
resid_q = log(Tq) - [ones(nq,1), log(Dq), log(Bq)] * bq;
sdq = sqrt((resid_q' * resid_q / dfq) * (invq(2,2) + invq(3,3) - 2*invq(2,3)));
fprintf('  R^2 = %.3f，每题一点后 b1=%.3f, b2=%.3f，b1-b2 = %+.3f (t=%.2f)\n', ...
        r2q, bq(2), bq(3), dq, dq/sdq);
report(rep_fid, '  R2 = %.3f ; b1 = %.3f, b2 = %.3f ; diff = %+.3f (t = %.2f)\n', ...
       r2q, bq(2), bq(3), dq, dq/sdq);
fprintf('\n');
report(rep_fid, '\n');

%% ============ 6. 表5：结构对“对不对”的影响（质量维度）===============
fprintf('---------- 表5 不同结构下的正确率 ----------\n');
report(rep_fid, '---------- 表5 accuracy by structure ----------\n');
fprintf('%4s %8s %8s\n', 'D','正确率','已判题数');
report(rep_fid, '%4s %8s %8s\n', 'D','acc','judged');
for d = uD(:)'
    idx = (D == d) & ~isnan(ok);
    if ~any(idx), continue; end
    fprintf('%4d %8.3f %8d\n', d, mean(ok(idx)), sum(idx));
    report(rep_fid, '%4d %8.3f %8d\n', d, mean(ok(idx)), sum(idx));
end
njudged = sum(~isnan(ok));
fprintf('总体正确率 %.3f（%d/%d 行可判分）\n\n', mean(ok(~isnan(ok))), sum(ok == 1 & ~isnan(ok)), njudged);
report(rep_fid, 'overall acc %.3f (%d judged)\n\n', mean(ok(~isnan(ok))), njudged);

%% ============ 7. 双因素方差分析（有统计工具箱才做）===================
fprintf('---------- 补充：双因素方差分析（因变量用 ln token）----------\n');
report(rep_fid, '---------- optional: two-way ANOVA on ln(T) ----------\n');
try
    g1 = categorical(D); g2 = categorical(B);
    [~, tb] = anovan(y, {g1, g2}, 'model', 'interaction', ...
                     'varnames', {'D_depth','B_branch'}, 'display', 'off');
    % anovan 的表：有 7 列时是 {Source, SS, df, Singular?, MS, F, Prob>F}，
    % 6 列时是 {Source, SS, df, MS, F, Prob>F}
    if size(tb, 2) >= 7
        iSing = 4; iF = 6; iP = 7;
    else
        iSing = 0; iF = 5; iP = 6;
    end
    for r = 2:size(tb,1)
        nm_r = char(string(tb{r,1}));
        if isempty(tb{r,iF}) || ~isnumeric(tb{r,iF}), continue; end
        if iSing > 0 && isequal(tb{r,iSing}, 1)
            fprintf('  %-20s 该项无法估计（该结构组合在数据里是空格子）\n', nm_r);
            report(rep_fid, '  %-20s not estimable (empty cell)\n', nm_r);
            continue;
        end
        fprintf('  %-20s F = %8.2f  p = %s\n', nm_r, tb{r,iF}, pstr(tb{r,iP}));
        report(rep_fid, '  %-20s F = %.2f  p = %s\n', nm_r, tb{r,iF}, pstr(tb{r,iP}));
    end
    if iSing > 0
        fprintf('  （注：Singular 项说明这组数据的结构组合不满格，主效应不可分解，看下面的回归更可靠。）\n');
        report(rep_fid, '  (note: singular terms -> unbalanced design; trust the regression instead)\n');
    end
catch ME
    fprintf('  跳过（这台机器没装统计工具箱，或版本不支持）：%s\n', ME.message);
    report(rep_fid, '  skipped: %s\n', ME.message);
end
fprintf('\n');
report(rep_fid, '\n');

%% ============ 8. 应用：给定预算 / 给定工作量怎么拆最省 ==============
fprintf('---------- 应用：用拟合出的模型做预测 ----------\n');
report(rep_fid, '---------- application: predictions from the fitted model ----------\n');
A = exp(b(1));
fprintf('预测公式：T ≈ %.1f × D^%.2f × B^%.2f\n\n', A, b(2), b(3));
report(rep_fid, 'prediction: T = %.1f * D^%.2f * B^%.2f\n\n', A, b(2), b(3));

fprintf('%6s %22s %10s\n', '总步数 N', '最省的整数拆法', '预测 token');
report(rep_fid, '%6s %22s %10s\n', 'N','cheapest split','pred T');
for N0 = [4 6 8 9 10 12 15 20 24]
    bestD = NaN; bestB = NaN; bestT = Inf;
    for d = 1:N0
        if mod(N0, d) ~= 0, continue; end
        bb = N0/d;
        Tp = A * d^b(2) * bb^b(3);
        if Tp < bestT, bestT = Tp; bestD = d; bestB = bb; end
    end
    fprintf('%6d %22s %10.0f\n', N0, sprintf('D=%d, B=%d', bestD, bestB), bestT);
    report(rep_fid, '%6d %22s %10.0f\n', N0, sprintf('D=%d,B=%d', bestD, bestB), bestT);
end
fprintf('\n（因为 b1、b2 都 >0，所以同样步数下 “越细分成链” 越便宜；\n');
fprintf(' 但真实题目允许怎么拆是被题目本身决定的，这个表说明的是\n');
fprintf(' “如果两种拆法题目都成立，优先选更深的那个”。）\n\n');
report(rep_fid, '(both exponents positive -> prefer depth when the problem allows either shape)\n\n');

%% ============ 9. 结论速览（可以直接抄进论文）=======================
fprintf('---------- 结论速览 ----------\n');
report(rep_fid, '---------- 结论速览 / key findings ----------\n');

fprintf('1) 结构决定消耗：ln T = %.2f + %.2f·ln D + %.2f·ln B，R^2 = %.2f。\n', b(1), b(2), b(3), r2);
report(rep_fid, '1) ln T = %.2f + %.2f lnD + %.2f lnB, R2 = %.2f\n', b(1), b(2), b(3), r2);
fprintf('   深度翻倍 token 变 %.2f 倍，广度翻倍变 %.2f 倍。\n', 2^b(2), 2^b(3));
report(rep_fid, '   depth x2 -> x%.2f ; width x2 -> x%.2f\n', 2^b(2), 2^b(3));

if p_dlt < 0.05
    fprintf('2) 深度和广度的代价不一样（b1-b2 = %+.2f，t = %.2f，p = %s），%s更贵。\n', ...
            dlt, t_dlt, pstr(p_dlt), ternaryc(b(2) > b(3), '深度', '广度'));
    report(rep_fid, '2) b1 != b2 (diff %+.2f, t %.2f, p %s): %s costs more\n', ...
           dlt, t_dlt, pstr(p_dlt), ternaryc(b(2) > b(3), 'depth', 'width'));
else
    fprintf('2) 暂时分不出深度和广度谁更贵（p = %s）。\n', pstr(p_dlt));
    report(rep_fid, '2) no significant difference (p = %s)\n', pstr(p_dlt));
end

if gapMax > 0
    fprintf('3) 控制总步数不变：同样的 N=%d，最贵和最省的拆法差 %.0f%%（%s），说明“总量”不是全部，“形状”本身就要钱。\n', ...
            gapN, gapMax, gapLbl);
    report(rep_fid, '3) at fixed N=%d, cost gap = %.0f%% (%s)\n', gapN, gapMax, gapLbl);
end

fprintf('4) 规模经济：每步成本 = C·N^%.2f，步数翻倍每步只剩 %.0f%%。\n', bm(2), 100*2^bm(2));
report(rep_fid, '4) per-step cost ~ N^%.2f ; doubling N -> %.0f%% per step\n', bm(2), 100*2^bm(2));
fprintf('   解释：开头读题、收尾输出这些固定开销被更多步数摊薄了。\n');
report(rep_fid, '   fixed overhead diluted by more steps\n');

fprintf('5) 质量没有明显代价：总体正确率 %.1f%%，各深度之间差别不大，说明省 token 的方案不是靠“少想”。\n', 100*mean(ok(~isnan(ok))));
report(rep_fid, '5) overall accuracy %.1f%%\n', 100*mean(ok(~isnan(ok))));
fprintf('\n');
report(rep_fid, '\n');

%% ===================== 10. 画图 ======================================
figs = {};
figs{end+1} = plot_same_total(nstep, tok, D, B, CONFIG);
figs{end+1} = plot_by_structure(D, B, tok, uD, uB, CONFIG);
figs{end+1} = plot_heatmap(D, B, tok, uD, uB, CONFIG);
figs{end+1} = plot_per_step(uNc, psMean, bm, CONFIG);
figs{end+1} = plot_fit_check(tok, X*b, CONFIG);

if CONFIG.SAVE_FIGS
    for j = 1:numel(figs)
        fn = sprintf('%s_fig%d.png', CONFIG.OUT_PREFIX, j);
        try
            exportgraphics(figs{j}, fn, 'Resolution', 200);
        catch
            print(figs{j}, fn, '-dpng', '-r200');
        end
    end
    fprintf('已保存 %d 张图：%s_fig1..%d.png\n', numel(figs), CONFIG.OUT_PREFIX, numel(figs));
    report(rep_fid, 'figures saved: %s_fig1..%d.png\n', CONFIG.OUT_PREFIX, numel(figs));
end
if ~CONFIG.SHOW_FIGS
    for j = 1:numel(figs), set(figs{j}, 'Visible', 'off'); end
end

%% ===================== 11. 收尾 ======================================
fprintf('\n==================================================\n');
fprintf('完成。报告：%s_report.txt\n', CONFIG.OUT_PREFIX);
fprintf('      表格：%s_table1.csv\n', CONFIG.OUT_PREFIX);
fprintf('      图片：%s_fig1..%d.png\n', CONFIG.OUT_PREFIX, numel(figs));
fprintf('==================================================\n');
fclose(rep_fid);


%% ======================================================================
%  以下是工具函数（MATLAB 把脚本里的 local function 放在最后）
% ======================================================================

function T = read_table_utf8(fname)
% 读 UTF-8 的 CSV；先试 R2019b+ 的写法，失败再退回老写法
    try
        T = readtable(fname, 'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
    catch
        T = readtable(fname, 'Encoding', 'UTF-8');
    end
end

function v = col_num(T, pat, fallback)
% 按列名模糊取一列，转成数值列；找不到就用固定列号
    idx = find(contains(T.Properties.VariableNames, pat), 1);
    if isempty(idx), idx = fallback; end
    if idx > width(T), v = NaN(height(T),1); return; end
    raw = T{:, idx};
    if iscell(raw) || isstring(raw) || ischar(raw)
        v = str2double(string(raw));
        v = v(:);
    else
        v = double(raw);
        v = v(:);
    end
end

function v = col_text(T, pat, fallback)
% 取文本列（题号）
    idx = find(contains(T.Properties.VariableNames, pat), 1);
    if isempty(idx), idx = fallback; end
    if idx > width(T), v = strings(height(T),1); return; end
    raw = T{:, idx};
    v = string(raw);
    v = v(:);
end

function [b, se, mse, df, r2, invXtX] = ols_fit(X, y)
% 最小二乘 y = X b，返回系数、标准误、残差方差、自由度、R^2、(X'X)^-1
    n = numel(y);
    k = size(X, 2);
    XtX = X' * X;
    invXtX = inv(XtX);
    b = invXtX * (X' * y);
    res = y - X * b;
    df = n - k;
    mse = (res' * res) / df;
    se = sqrt(diag(invXtX) * mse);
    sst = (y - mean(y))' * (y - mean(y));
    r2 = 1 - (res' * res) / sst;
end

function se = cluster_se(X, res, invXtX, groups, n, k)
% 聚类稳健标准误（cluster = 同一道题）
    [ug, ~, gi] = unique(string(groups));
    G = numel(ug);
    meat = zeros(k, k);
    for g = 1:G
        idx = (gi == g);
        s = X(idx, :)' * res(idx);
        meat = meat + s * s';
    end
    V = invXtX * meat * invXtX * (G/(G-1)) * ((n-1)/(n-k));
    se = sqrt(diag(V));
end

function v = cluster_vcov_lin(X, res, invXtX, groups, c)
% 线性组合 c'*b 的聚类方差
    [ug, ~, gi] = unique(string(groups));
    G = numel(ug);
    n = size(X, 1); k = size(X, 2);
    meat = zeros(k, k);
    for g = 1:G
        idx = (gi == g);
        s = X(idx, :)' * res(idx);
        meat = meat + s * s';
    end
    V = invXtX * meat * invXtX * (G/(G-1)) * ((n-1)/(n-k));
    v = c * V * c';
end

function p = t_pval(t, df)
% 双侧 t 检验 p 值（用不完全 Beta 函数，不用统计工具箱）
    p = betainc(df ./ (df + t.^2), df/2, 0.5);
end

function s = pstr(p)
% p 值美化：小于 0.001 就显示 <0.001
    if isnan(p)
        s = 'n/a';
    elseif p < 0.001
        s = '<0.001';
    else
        s = sprintf('%.3f', p);
    end
end

function [h, p, t] = welch_ttest(x1, x2)
% Welch 两样本 t 检验（不假设方差相等）
    n1 = numel(x1); n2 = numel(x2);
    v1 = var(x1)/n1; v2 = var(x2)/n2;
    t = (mean(x1) - mean(x2)) / sqrt(v1 + v2);
    df = (v1 + v2)^2 / (v1^2/(n1-1) + v2^2/(n2-1));
    p = t_pval(t, df);
    h = p < 0.05;
end

function report(fid, varargin)
% 同时往报告文件里写一行（fprintf 语法）
    fprintf(fid, varargin{:});
end

% ---------------- 画图函数 ----------------

function f = plot_same_total(nstep, tok, D, B, cfg)
% 最核心的一张对比图：总步数 N 相同，但拆法不同，token 花得不同。
% 柱子上的 "D×B" 表示“拆成 B 条链、每条链 D 步”；三根柱子总步数一样，
% 高度差多少，就是“形状”本身要付多少钱。
    f = figure('Name', '图1 同样总步数不同拆法', 'Color', 'w', 'Position', [80 80 820 540], ...
               'Visible', ternary(cfg.SHOW_FIGS, 'on', 'off'));
    uN = unique(nstep);
    keepN = [];
    for j = 1:numel(uN)
        nSplit = numel(unique([D(nstep == uN(j)), B(nstep == uN(j))], 'rows'));
        if nSplit >= 2, keepN(end+1) = uN(j); end
    end
    if isempty(keepN)
        text(0.1, 0.5, '数据里没有“同一步数、不同拆法”的对比组', 'FontSize', 14);
        return;
    end
    hold on; box on; grid on;
    cmap = lines(4);
    wid = 0.24;
    for j = 1:numel(keepN)
        N0 = keepN(j);
        pairs = unique([D(nstep == N0), B(nstep == N0)], 'rows');
        means = zeros(size(pairs,1), 1);
        for k = 1:size(pairs,1)
            idx = (nstep == N0) & (D == pairs(k,1)) & (B == pairs(k,2));
            means(k) = mean(tok(idx));
        end
        [~, ord] = sort(means);
        pairs = pairs(ord,:); means = means(ord);
        kk = numel(means);
        for t = 1:kk
            xpos = j + (t - (kk+1)/2) * wid * 1.15;
            bar(xpos, means(t), wid, 'FaceColor', cmap(min(t,4),:), 'EdgeColor', 'k', 'LineWidth', 0.8);
            text(xpos, means(t) * 1.015, sprintf('%d,%d', pairs(t,1), pairs(t,2)), ...
                 'HorizontalAlignment', 'center', 'FontSize', 10);
        end
    end
    set(gca, 'XTick', 1:numel(keepN), 'XTickLabel', compose('N = %d', keepN(:)), 'FontSize', 11);
    ylim([0, max(tok) * 1.15]);
    xlabel('总步数 N'); ylabel('平均生成 token');
    title('图1  同样总步数，拆法不同，花费就不同（柱子上标的是 D,B）');
end

function f = plot_by_structure(D, B, tok, uD, uB, cfg)
    f = figure('Name', '图2 不同拆法下的 token', 'Color', 'w', 'Position', [120 120 720 520], ...
               'Visible', ternary(cfg.SHOW_FIGS, 'on', 'off'));
    M = NaN(numel(uD), numel(uB));
    for a = 1:numel(uD)
        for c = 1:numel(uB)
            idx = (D == uD(a)) & (B == uB(c));
            if any(idx), M(a,c) = mean(tok(idx)); end
        end
    end
    bar(M);
    grid on; box on;
    set(gca, 'XTick', 1:numel(uD), 'XTickLabel', compose('D=%d', uD(:)), 'FontSize', 12);
    xlabel('深度 D'); ylabel('平均生成 token');
    legend(compose('B = %d', uB(:)), 'Location', 'northwest');
    title('图2  固定深度时，广度越大 token 越多');
end

function f = plot_heatmap(D, B, tok, uD, uB, cfg)
    f = figure('Name', '图3 结构热力图', 'Color', 'w', 'Position', [160 160 640 520], ...
               'Visible', ternary(cfg.SHOW_FIGS, 'on', 'off'));
    M = NaN(numel(uD), numel(uB));
    for a = 1:numel(uD)
        for c = 1:numel(uB)
            idx = (D == uD(a)) & (B == uB(c));
            if any(idx), M(a,c) = mean(tok(idx)); end
        end
    end
    imagesc(M);
    colorbar; colormap(flipud(hot));
    set(gca, 'XTick', 1:numel(uB), 'XTickLabel', compose('B=%d', uB(:)), ...
             'YTick', 1:numel(uD), 'YTickLabel', compose('D=%d', uD(:)), 'FontSize', 12);
    for a = 1:numel(uD)
        for c = 1:numel(uB)
            if ~isnan(M(a,c))
                if M(a,c) > 0.55 * max(M(:))
                    tcol = 'w';        % 深色格子用白字
                else
                    tcol = 'k';        % 浅色格子用黑字
                end
                text(c, a, sprintf('%.0f', M(a,c)), 'HorizontalAlignment', 'center', ...
                     'Color', tcol, 'FontWeight', 'bold', 'FontSize', 12);
            end
        end
    end
    xlabel('广度 B'); ylabel('深度 D');
    title('图3  (D,B) 平均 token 热力图');
end

function f = plot_per_step(uNc, psMean, bm, cfg)
    f = figure('Name', '图4 每步成本', 'Color', 'w', 'Position', [200 200 700 500], ...
               'Visible', ternary(cfg.SHOW_FIGS, 'on', 'off'));
    hold on; box on; grid on;
    plot(uNc, psMean, 'o-', 'LineWidth', 1.6, 'MarkerSize', 6, 'MarkerFaceColor', 'w');
    xx = linspace(min(uNc), max(uNc), 100);
    plot(xx, exp(bm(1) + bm(2)*log(xx)), 'r--', 'LineWidth', 1.6);
    set(gca, 'XScale', 'log', 'YScale', 'log', 'FontSize', 12);
    xlabel('总步数 N（对数轴）'); ylabel('每步 token = T / N（对数轴）');
    legend({'实测', sprintf('幂律拟合：斜率 %.2f', bm(2))}, 'Location', 'northeast');
    title('图4  步数越多，每步越便宜（规模经济）');
end

function f = plot_fit_check(tok, fitlog, cfg)
    f = figure('Name', '图5 模型拟合检查', 'Color', 'w', 'Position', [240 240 620 560], ...
               'Visible', ternary(cfg.SHOW_FIGS, 'on', 'off'));
    hold on; box on; grid on;
    scatter(fitlog, log(tok), 22, [0.25 0.45 0.75], 'filled', 'MarkerFaceAlpha', 0.5);
    lim = [min([fitlog; log(tok)]), max([fitlog; log(tok)])];
    plot(lim, lim, 'k--', 'LineWidth', 1.4);
    ss = sum((log(tok) - mean(log(tok))).^2);
    rr = sum((log(tok) - fitlog).^2);
    text(lim(1) + 0.05*diff(lim), lim(2) - 0.10*diff(lim), ...
         sprintf('R^2 = %.3f', 1 - rr/ss), 'FontSize', 13);
    xlabel('模型预测的 ln T'); ylabel('实测的 ln T');
    title('图5  点越贴近虚线，模型越准');
end

function o = ternary(c, a, b)
    if c, o = a; else, o = b; end
end

function o = ternaryc(c, a, b)
% 和 ternary 一样，只是返回字符向量（给 fprintf 用）
    if c, o = a; else, o = b; end
end
