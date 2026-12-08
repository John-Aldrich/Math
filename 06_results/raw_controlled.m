% =========================================================================
% 大模型 Token 消耗双因素方差分析脚本
% 所有图片保存到 D:\Research\ESSAYDATA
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

%% 2. 方差齐性检验
disp('--- 方差齐性检验 (Levene Test) ---');
g_combined = strcat(string(g1), "_", string(g2));

% 记录执行前的图窗
figs_before = findall(0, 'Type', 'figure');

try
    p_levene = vartestn(y, g_combined, 'TestType', 'LeveneAbsolute');
    
    % 抓取 vartestn 弹出的新图窗并保存
    figs_after = findall(0, 'Type', 'figure');
    new_figs_levene = setdiff(figs_after, figs_before);
    for i = 1:length(new_figs_levene)
        save_png_fig(new_figs_levene(i), outdir, sprintf('00_levene_result_fig%d', i));
    end

    if p_levene > 0.05
        fprintf('Levene 检验 p = %.4f > 0.05，方差齐性满足。\n\n', p_levene);
    else
        fprintf('警告: Levene 检验 p = %.4f < 0.05，方差不齐，需谨慎解释结果。\n\n', p_levene);
    end
catch ME
    fprintf('Levene 检验无法执行（通常不影响主分析），跳过。\n\n');
end

%% 3. 双因素方差分析
disp('--- 双因素方差分析结果 ---');

% 记录执行前的图窗
figs_before = findall(0, 'Type', 'figure');

[~, tbl, stats] = anovan(y, {g1, g2}, ...
    'model', 'interaction', ...
    'varnames', {'D_depth', 'B_branch'}, ...
    'display', 'on');

% 抓取 anovan 弹出的新图窗并保存
figs_after = findall(0, 'Type', 'figure');
new_figs_anova = setdiff(figs_after, figs_before);
for i = 1:length(new_figs_anova)
    save_png_fig(new_figs_anova(i), outdir, sprintf('03_anova_result_fig%d', i));
end

%% 4. 交互作用图并保存
fig1 = figure('Name', '交互作用图', 'Color', 'w', 'Position', [100 100 600 450]);
interactionplot(y, {g1, g2}, 'varnames', {'D_depth', 'B_branch'});
ylabel('Mean completion_tokens');
title('D\_depth 与 B\_branch 对 completion\_tokens 的交互作用');
grid on;
set(gca, 'FontSize', 12);
save_png_fig(fig1, outdir, '01_interaction_D_B');

%% 5. ANOVA 残差诊断图并保存
if isfield(stats, 'resid') && ~isempty(stats.resid)
    fig_res = figure('Visible', 'off', 'Color', 'w', 'Position', [100 100 900 400]);

    subplot(1, 2, 1);
    qqplot(stats.resid);
    title('残差正态 Q-Q 图');
    grid on;

    subplot(1, 2, 2);
    histogram(stats.resid, 20);
    title('残差直方图');
    xlabel('Residual');
    ylabel('Frequency');
    grid on;

    save_png_fig(fig_res, outdir, '03_anova_residual_diagnostics');
    close(fig_res);
end

%% 6. 简单效应分析并保存每个分支箱线图
disp('--- 简单效应分析：固定 B_branch，比较 D_depth ---');

b_levels = categories(removecats(g2));

for i = 1:length(b_levels)
    current_b = b_levels{i};
    safe_b = regexprep(char(current_b), '[^\w\-]', '_');
    fprintf('\n>>> 当前子集: B_branch = %s <<<\n', current_b);

    idx = (g2 == current_b);
    y_sub  = y(idx);
    g1_sub = removecats(g1(idx));

    fig_sub = figure('Visible', 'off', 'Color', 'w', 'Position', [100 100 600 450]);
    boxplot(y_sub, g1_sub);
    xlabel('D_depth');
    ylabel('completion_tokens');
    title(sprintf('B\\_branch = %s 下 D\\_depth 对 completion\\_tokens 的影响', current_b));
    grid on;
    set(gca, 'FontSize', 12);

    save_png_fig(fig_sub, outdir, sprintf('02_simple_effect_B%s_boxplot', safe_b));
    close(fig_sub);

    [p_sub, tbl_sub, stats_sub] = anova1(y_sub, g1_sub, 'off');

    if p_sub < 0.05
        fprintf('在该分支下，D_depth 的主效应显著 (p = %.4f)。\n', p_sub);

        [c, ~, ~, names] = multcompare(stats_sub, 'Display', 'off');
        disp('多重比较 (Tukey):');
        for row = 1:size(c, 1)
            if c(row, 6) < 0.05
                fprintf('  %s 与 %s 差异显著 (p = %.4f)\n', ...
                    names{c(row,1)}, names{c(row,2)}, c(row,6));
            end
        end
    else
        fprintf('在该分支下，D_depth 的主效应不显著 (p = %.4f)。\n', p_sub);
    end
end

fprintf('\n全部图片和清洗后数据已保存到：%s\n', outdir);

%% ======================= 局部函数 =======================

function save_png_fig(figHandle, outdir, baseName)
    % 优先 exportgraphics，失败则 print，最后 saveas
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