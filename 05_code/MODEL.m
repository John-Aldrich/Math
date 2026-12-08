%% 从 ANOVA 进阶到回归公式：建立预测模型
clear; clc;
T = readtable('raw_controlled.csv', 'VariableNamingRule', 'preserve');
Y = T.completion_tokens;
D = double(T.D_depth);
B = double(T.B_branch);

% ---------------- 模型 1：带交互项的多元线性回归 ----------------
% 修复：VarNames 补上因变量 'Token'，凑齐 4 个名字
disp('======================================================');
disp('=== 模型 1：线性交互模型 (Token = b0 + b1*D + b2*B + b3*DxB) ===');
mdl1 = fitlm([D, B, D.*B], Y, 'VarNames', {'D', 'B', 'DxB', 'Token'});

% 提取系数并打印公式
b1 = mdl1.Coefficients.Estimate;
fprintf('公式: Token = %.2f + (%.2f)*D + (%.2f)*B + (%.2f)*(D*B)\n', b1(1), b1(2), b1(3), b1(4));
fprintf('模型拟合度 R² = %.4f\n\n', mdl1.Rsquared.Ordinary);

% ---------------- 模型 2：对数线性模型（消除方差不齐） ----------------
disp('=== 模型 2：对数线性模型 (ln(Token) = b0 + b1*D + b2*B + b3*DxB) ===');
lnY = log(Y);
mdl2 = fitlm([D, B, D.*B], lnY, 'VarNames', {'D', 'B', 'DxB', 'lnToken'});

b2 = mdl2.Coefficients.Estimate;
fprintf('公式: ln(Token) = %.4f + (%.4f)*D + (%.4f)*B + (%.4f)*(D*B)\n', b2(1), b2(2), b2(3), b2(4));
fprintf('换算成真实公式: Token = e^(%.4f) * e^(%.4f*D) * e^(%.4f*B) * e^(%.4f*D*B)\n', b2(1), b2(2), b2(3), b2(4));
fprintf('模型拟合度 R² = %.4f\n\n', mdl2.Rsquared.Ordinary);

% ---------------- 模型 3：加入深度的二次项 (D^2) ----------------
% 因为深度5的时候增长可能不是直线，而是抛物线
disp('=== 模型 3：含二次项的模型 (加入 D^2) ===');
mdl3 = fitlm([D, B, D.*B, D.^2], Y, 'VarNames', {'D', 'B', 'DxB', 'D2', 'Token'});

b3 = mdl3.Coefficients.Estimate;
fprintf('公式: Token = %.2f + (%.2f)*D + (%.2f)*B + (%.2f)*(D*B) + (%.2f)*(D^2)\n', b3(1), b3(2), b3(3), b3(4), b3(5));
fprintf('模型拟合度 R² = %.4f\n\n', mdl3.Rsquared.Ordinary);
disp('======================================================');

% ---------------- 绘制 3D 成本曲面图（可选，写论文极佳） ----------------
figure('Name', '3D成本曲面', 'Color', 'w');
scatter3(D, B, Y, 50, 'filled', 'MarkerFaceAlpha', 0.5);
hold on;
% 生成网格数据用于画曲面
[D_grid, B_grid] = meshgrid(1:0.1:5, 1:0.1:3);
Y_pred = b1(1) + b1(2)*D_grid + b1(3)*B_grid + b1(4)*(D_grid.*B_grid);
surf(D_grid, B_grid, Y_pred, 'FaceAlpha', 0.5, 'EdgeColor', 'none');
xlabel('深度 (D)'); ylabel('分支 (B)'); zlabel('Token 消耗');
title('大模型 Token 消耗成本曲面 (线性交互模型)');
colorbar; view(135, 30); grid on;