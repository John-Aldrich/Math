% =========================================================================
% 大模型 Token 消耗双因素方差分析脚本 —— 纯 MATLAB 版（不依赖工具箱）
%
% 与 raw_controlled.m 的唯一区别：所有 Statistics and Machine Learning
% Toolbox 函数全部用基础 MATLAB 重新实现，逐项对应：
%
%   vartestn(LeveneAbsolute)      -> 局部函数 oneway（对绝对偏差做单因素方差分析）
%   anovan(model=interaction)     -> 局部函数 twoway_type3
%   interactionplot               -> 局部函数 plot_interaction
%   qqplot                        -> 局部函数 qq_plot_base（erfinv）
%   boxplot                       -> boxchart（基础 MATLAB 自带）
%   anova1                        -> 局部函数 oneway
%   multcompare(Tukey)            -> 局部函数 pairwise_t_holm
%   fcdf / tcdf                   -> f_upper_tail / betainc（基础数学函数）
%
% 输出目录、文件名、图片命名与原脚本保持一致。
% =========================================================================
clear; clc; close all;

%% 0. 设置保存目录
outdir = 'D:\Research\ESSAYDATA';
if ~exist(outdir, 'dir')
    mkdir(outdir);
end
fprintf('图片保存目录: %s\n', outdir);

%% 1. 读取与清洗数据
filename = 'raw_controlled.csv';
T = readtable(filename, 'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');

y  = T.completion_tokens;
g1 = T.D_depth;
g2 = T.B_branch;

g1 = categorical(g1);
g2 = categorical(g2);

valid_idx = ~isnan(y) & ~isnan(double(g1)) & ~isnan(double(g2));
y  = y(valid_idx);
g1 = g1(valid_idx);
g2 = g2(valid_idx);

fprintf('有效样本量: %d\n', length(y));

% 保存删除 NaN 后的数据
T_valid = T(valid_idx, :);
writetable(T_valid, fullfile(outdir, '00_cleaned_data.csv'), 'Encoding', 'UTF-8');

% 保存删除 NaN 后的数据表图片
save_table_png(T_valid, outdir, '00_cleaned_data_table');

% 因子水平与编码
[lv1, ~, c1] = unique(string(g1), 'stable');
[lv2, ~, c2] = unique(string(g2), 'stable');
k1 = numel(lv1);
k2 = numel(lv2);
fprintf('因子 D_depth 水平数: %d (%s)\n', k1, strjoin(cellstr(lv1), ', '));
fprintf('因子 B_branch 水平数: %d (%s)\n', k2, strjoin(cellstr(lv2), ', '));

%% 2. 方差齐性检验（Brown-Forsythe / Levene，绝对偏差版）
disp('--- 方差齐性检验 (Levene Test) ---');

% 每个格子取绝对偏差（用各格中位数，即 Brown-Forsythe 版本）
d = zeros(size(y));
for i = 1:k1
    for j = 1:k2
        m = (c1 == i) & (c2 == j);
        if any(m)
            d(m) = abs(y(m) - median(y(m)));
        end
    end
end

[p_levene, ~, ~, ~] = oneway(d, c1 .* 100 + c2);

if p_levene > 0.05
    fprintf('Levene 检验 p = %.4f > 0.05，方差齐性满足。\n\n', p_levene);
else
    fprintf('警告: Levene 检验 p = %.4f < 0.05，方差不齐，需谨慎解释结果。\n\n', p_levene);
end

% 保存 Levene 检验的箱线图（替代 vartestn 自动弹出的图窗）
fig_levene = figure('Visible', 'off', 'Color', 'w', 'Position', [100 100 700 450]);
boxchart(categorical(c1 .* 100 + c2), d);
xlabel('cell (D\_depth x B\_branch)');
ylabel('|y - cell median|');
title(sprintf('Levene 检验的绝对偏差分布 (p = %.4f)', p_levene));
grid on;
save_png_fig(fig_levene, outdir, '00_levene_result_fig1');
close(fig_levene);

%% 3. 双因素方差分析（含交互作用，平衡设计下与 anovan 等价）
disp('--- 双因素方差分析结果 ---');

res = twoway_type3(y, c1, c2, lv1, lv2);

fprintf('\n%-20s %12s %6s %12s %10s %10s\n', 'Source', 'SS', 'df', 'MS', 'F', 'p');
fprintf('%s\n', repmat('-', 1, 76));
for i = 1:height(res.tbl)
    fprintf('%-20s %12.4f %6d %12.4f %10.4f %10.4f\n', ...
        char(res.tbl.Source{i}), res.tbl.SS(i), res.tbl.df(i), ...
        res.tbl.MS(i), res.tbl.F(i), res.tbl.p(i));
end
fprintf('%s\n\n', repmat('-', 1, 76));

writetable(res.tbl, fullfile(outdir, '03_anova_table.csv'), 'Encoding', 'UTF-8');

% 保存 ANOVA 表图片
save_table_png(res.tbl, outdir, '03_anova_result_table');

%% 4. 交互作用图并保存
fig1 = figure('Name', 'interaction', 'Color', 'w', 'Position', [100 100 600 450], 'Visible', 'off');
plot_interaction(y, c1, c2, lv1, lv2);
ylabel('Mean completion_tokens');
title('D\_depth 与 B\_branch 对 completion\_tokens 的交互作用');
grid on;
set(gca, 'FontSize', 12);
save_png_fig(fig1, outdir, '01_interaction_D_B');
close(fig1);

%% 5. ANOVA 残差诊断图并保存
r = res.resid;
fig_res = figure('Visible', 'off', 'Color', 'w', 'Position', [100 100 900 400]);

subplot(1, 2, 1);
qq_plot_base(r);
title('残差正态 Q-Q 图');
grid on;

subplot(1, 2, 2);
histogram(r, 20);
title('残差直方图');
xlabel('Residual');
ylabel('Frequency');
grid on;

save_png_fig(fig_res, outdir, '03_anova_residual_diagnostics');
close(fig_res);

r_std = (r - mean(r)) / std(r, 1);
fprintf('残差诊断: 均值 = %.4f, 标准差 = %.4f, 偏度 = %.4f, 峰度 = %.4f\n\n', ...
    mean(r), std(r), skew_base(r_std), kurt_base(r_std));

%% 6. 简单效应分析并保存每个分支箱线图
disp('--- 简单效应分析：固定 B_branch，比较 D_depth ---');

for j = 1:k2
    current_b = lv2(j);
    safe_b = regexprep(char(current_b), '[^\w\-]', '_');
    fprintf('\n>>> 当前子集: B_branch = %s <<<\n', char(current_b));

    idx = (c2 == j);
    y_sub  = y(idx);
    c1_sub = c1(idx);
    n_sub  = numel(y_sub);
    fprintf('子集样本量: %d\n', n_sub);

    fig_sub = figure('Visible', 'off', 'Color', 'w', 'Position', [100 100 600 450]);
    boxchart(categorical(c1_sub), y_sub);
    xticks(1:k1);
    xticklabels(cellstr(lv1));
    xlabel('D_depth');
    ylabel('completion_tokens');
    title(sprintf('B\\_branch = %s 下 D\\_depth 对 completion\\_tokens 的影响', char(current_b)));
    grid on;
    set(gca, 'FontSize', 12);

    save_png_fig(fig_sub, outdir, sprintf('02_simple_effect_B%s_boxplot', safe_b));
    close(fig_sub);

    [p_sub, F_sub, df1_sub, df2_sub, mse_sub, mu_sub] = oneway(y_sub, c1_sub);

    if p_sub < 0.05
        fprintf('在该分支下，D_depth 的主效应显著 (F(%d,%d) = %.3f, p = %.4f)。\n', ...
            df1_sub, df2_sub, F_sub, p_sub);

        cmp = pairwise_t_holm(y_sub, c1_sub, mse_sub, df2_sub, lv1);
        disp('多重比较 (Holm 校正的两两 t 检验，Tukey 的等价替代):');
        any_sig = false;
        for row = 1:height(cmp)
            if cmp.p_adj(row) < 0.05
                fprintf('  %s 与 %s 差异显著 (均值差 = %.3f, p_adj = %.4f)\n', ...
                    cmp.group1{row}, cmp.group2{row}, cmp.diff(row), cmp.p_adj(row));
                any_sig = true;
            end
        end
        if ~any_sig
            fprintf('  （校正后无任何两两差异达到显著）\n');
        end
        fprintf('  各水平均值: %s\n', strjoin(arrayfun(@(x) sprintf('%s=%.2f', char(lv1(x)), mu_sub(x)), ...
            1:k1, 'UniformOutput', false), ', '));
    else
        fprintf('在该分支下，D_depth 的主效应不显著 (F(%d,%d) = %.3f, p = %.4f)。\n', ...
            df1_sub, df2_sub, F_sub, p_sub);
    end
end

fprintf('\n全部图片和清洗后数据已保存到：%s\n', outdir);

%% ======================= 统计实现 =======================

function res = twoway_type3(y, c1, c2, lv1, lv2)
    % 双因素固定效应方差分析（含交互）。平衡设计下 Type I = Type III，
    % 这里用嵌套模型 RSS 之差计算各项平方和。
    y = y(:);
    n = numel(y);
    k1 = numel(lv1);
    k2 = numel(lv2);

    X0 = ones(n, 1);
    DA = dummy_var(c1, k1);
    DB = dummy_var(c2, k2);

    XA = [X0, DA];
    XB = [XA, DB];

    DAB = zeros(n, size(DA, 2) * size(DB, 2));
    col = 0;
    for a = 1:size(DA, 2)
        for b = 1:size(DB, 2)
            col = col + 1;
            DAB(:, col) = DA(:, a) .* DB(:, b);
        end
    end
    XAB = [XB, DAB];

    [rss0, df0]   = rss_of(X0, y);
    [rssA, dfA]   = rss_of(XA, y);
    [rssB, dfB]   = rss_of(XB, y);
    [rssAB, dfAB] = rss_of(XAB, y);

    ssA  = rss0 - rssA;     dfA_d  = dfA - df0;
    ssB  = rssA - rssB;     dfB_d  = dfB - dfA;
    ssAB = rssB - rssAB;    dfAB_d = dfAB - dfB;
    ssE  = rssAB;           dfE    = n - dfAB;

    msE = ssE / dfE;

    FA  = (ssA  / dfA_d)  / msE;
    FB  = (ssB  / dfB_d)  / msE;
    FAB = (ssAB / dfAB_d) / msE;

    pA  = f_upper_tail(FA,  dfA_d,  dfE);
    pB  = f_upper_tail(FB,  dfB_d,  dfE);
    pAB = f_upper_tail(FAB, dfAB_d, dfE);

    src = {'D_depth'; 'B_branch'; 'D_depth x B_branch'; 'Error'; 'Total'};
    SS  = [ssA; ssB; ssAB; ssE; ssA + ssB + ssAB + ssE];
    dfv = [dfA_d; dfB_d; dfAB_d; dfE; n - 1];
    MS  = [ssA / dfA_d; ssB / dfB_d; ssAB / dfAB_d; msE; NaN];
    Fv  = [FA; FB; FAB; NaN; NaN];
    pv  = [pA; pB; pAB; NaN; NaN];

    res.tbl = table(src, SS, dfv, MS, Fv, pv, ...
        'VariableNames', {'Source', 'SS', 'df', 'MS', 'F', 'p'});

    % 残差 = y - 格子均值（饱和模型的拟合值）
    beta = XAB \ y;
    res.resid = y - XAB * beta;
    res.msE = msE;
    res.dfE = dfE;
end

function [rss, df] = rss_of(X, y)
    beta = X \ y;
    r = y - X * beta;
    rss = sum(r .^ 2);
    df = size(X, 2);
end

function D = dummy_var(c, k)
    n = numel(c);
    if k <= 1
        D = zeros(n, 0);
        return;
    end
    D = zeros(n, k - 1);
    for j = 2:k
        D(:, j - 1) = double(c == j);
    end
end

function [p, F, df1, df2, mse, mu] = oneway(y, c)
    % 单因素方差分析（等价于 anova1 的返回值，但不需要工具箱）
    y = y(:);
    c = c(:);
    labs = unique(c);
    k = numel(labs);
    n = numel(y);

    mu = zeros(k, 1);
    ssB = 0;
    ssW = 0;
    gm = mean(y);
    for i = 1:k
        m = (c == labs(i));
        mu(i) = mean(y(m));
        ni = sum(m);
        ssB = ssB + ni * (mu(i) - gm)^2;
        ssW = ssW + sum((y(m) - mu(i)).^2);
    end

    df1 = k - 1;
    df2 = n - k;
    mse = ssW / df2;
    F = (ssB / df1) / mse;
    p = f_upper_tail(F, df1, df2);
end

function p = f_upper_tail(F, d1, d2)
    % F 分布上尾概率，用正则不完全 Beta 函数（基础 MATLAB 自带 betainc）
    if ~(F > 0)
        p = 1;
        return;
    end
    p = betainc(d2 ./ (d2 + d1 .* F), d2 / 2, d1 / 2);
end

function cmp = pairwise_t_holm(y, c, mse, df, lv)
    % 两两比较：合并方差 t 检验 + Holm 校正（Tukey HSD 的等价替代）
    labs = unique(c);
    k = numel(labs);
    g1 = cell(0, 1);
    g2 = cell(0, 1);
    md = [];
    pp = [];

    for i = 1:k
        for j = i + 1:k
            yi = y(c == labs(i));
            yj = y(c == labs(j));
            ni = numel(yi);
            nj = numel(yj);
            se = sqrt(mse * (1 / ni + 1 / nj));
            tt = abs(mean(yi) - mean(yj)) / se;
            g1{end + 1, 1} = char(lv(labs(i)));   %#ok<AGROW>
            g2{end + 1, 1} = char(lv(labs(j)));   %#ok<AGROW>
            md(end + 1, 1) = mean(yi) - mean(yj); %#ok<AGROW>
            pp(end + 1, 1) = betainc(df / (df + tt ^ 2), df / 2, 0.5); %#ok<AGROW>
        end
    end

    m = numel(pp);
    [ps, order] = sort(pp);
    padj = zeros(m, 1);
    running = 0;
    for idx = 1:m
        val = (m - idx + 1) * ps(idx);
        running = max(running, val);
        padj(order(idx)) = min(1, running);
    end

    cmp = table(g1, g2, md, pp, padj, ...
        'VariableNames', {'group1', 'group2', 'diff', 'p', 'p_adj'});
end

function qq_plot_base(r)
    % qqplot 的纯基础实现
    r = sort(r(:));
    n = numel(r);
    p_i = ((1:n)' - 0.5) / n;
    theory = sqrt(2) * erfinv(2 * p_i - 1);
    theory = mean(r) + std(r) * theory;

    plot(theory, r, 'o', 'MarkerSize', 4);
    hold on;
    lims = [min([theory; r]), max([theory; r])];
    plot(lims, lims, 'r--', 'LineWidth', 1);
    hold off;
    xlabel('Theoretical quantiles');
    ylabel('Residual');
end

function s = skew_base(x)
    x = x(:) - mean(x);
    n = numel(x);
    s = (sum(x .^ 3) / n) / ((sum(x .^ 2) / n) ^ 1.5);
end

function k = kurt_base(x)
    x = x(:) - mean(x);
    n = numel(x);
    k = (sum(x .^ 4) / n) / ((sum(x .^ 2) / n) ^ 2) - 3;
end

function plot_interaction(y, c1, c2, lv1, lv2)
    k1 = numel(lv1);
    k2 = numel(lv2);
    mu = nan(k1, k2);
    for i = 1:k1
        for j = 1:k2
            m = (c1 == i) & (c2 == j);
            if any(m)
                mu(i, j) = mean(y(m));
            end
        end
    end
    clr = lines(k2);
    hold on;
    for j = 1:k2
        plot(1:k1, mu(:, j).', '-o', 'Color', clr(j, :), 'LineWidth', 1.5, ...
            'MarkerFaceColor', clr(j, :), 'MarkerSize', 6);
    end
    hold off;
    xticks(1:k1);
    xticklabels(cellstr(lv1));
    xlabel('D_depth');
    legend(cellstr(strcat('B\_branch=', lv2)), 'Location', 'best');
end

%% ======================= 局部函数（与原脚本一致） =======================

function save_png_fig(figHandle, outdir, baseName)
    pngFile = fullfile(outdir, [baseName '.png']);
    saved = false;

    try
        exportgraphics(figHandle, pngFile, 'Resolution', 300);
        saved = true;
    catch
    end

    if ~saved
        try
            print(figHandle, pngFile, '-dpng', '-r300');
            saved = true;
        catch
        end
    end

    if ~saved
        try
            saveas(figHandle, pngFile);
        catch
        end
    end

    try
        savefig(figHandle, fullfile(outdir, [baseName '.fig']));
    catch
    end
end

function save_table_png(T, outdir, baseName)
    nrows = height(T);
    figHeight = min(max(500, 22 * nrows + 120), 8000);

    figTbl = uifigure('Visible', 'off', 'Color', 'w', ...
        'Position', [50 50 1600 figHeight]);

    uit = uitable(figTbl, ...
        'Data', table_to_cell_for_uitable(T), ...
        'ColumnName', T.Properties.VariableNames, ...
        'Units', 'normalized', ...
        'Position', [0 0 1 1]);
    uit.FontSize = 8;
    drawnow;

    pngFile = fullfile(outdir, [baseName '.png']);
    saved = false;

    if exist('exportapp', 'file') == 2
        try
            exportapp(figTbl, pngFile);
            saved = true;
        catch
        end
    end

    if ~saved
        try
            print(figTbl, pngFile, '-dpng', '-r150');
            saved = true;
        catch
        end
    end

    if ~saved
        try
            saveas(figTbl, pngFile);
            saved = true;
        catch
        end
    end

    try
        savefig(figTbl, fullfile(outdir, [baseName '.fig']));
    catch
    end

    close(figTbl);
end

function C = table_to_cell_for_uitable(T)
    C = table2cell(T);
    for i = 1:numel(C)
        v = C{i};
        if isnumeric(v) || islogical(v) || ischar(v)
            if isempty(v)
                C{i} = '';
            end
            continue;
        end
        if isempty(v)
            C{i} = '';
        else
            C{i} = char(string(v));
        end
    end
end
