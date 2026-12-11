# 第五章独立新题验证：运行说明

## 目的和默认方案

在不重新拟合 M8 的前提下，验证新题单题输出 Token 预测、题组总量估算、两批负载均衡。默认 30 道 GSM8K_zh test 未参与原实验的问题，每题重复 3 次，90 次 API 请求；每 10 题为一组，按调用前固定顺序分组，共 3 组，每组分为两个 5 题子批次。30 题属于小规模验证，不替代原计划的 200 题留出验证。

- 主要模型 M8；对照 M0（历史常数）和 M3（仅输入长度）。
- 调用前依据参考解标注 D_actual；L 由历史 59 题拟合的字符长度映射估计：L_hat = 32.68498 + 0.56366 × 中文题面字符数。
- M8 冻结公式：ln(T_hat) = 1.5055179252 + 0.5785295383 ln(D_actual) + 0.7109741109 ln(L_hat)。预测算术平均输出 Token 时乘历史残差 smearing 因子 1.054783144。
- 原始历史文件 model 字段为 deepseek-chat，未保存 response.model；本次请求及返回均要求 deepseek-flash。论文须披露此历史身份记录限制。
- 新题仅做验证，不反向调整公式、标注或分组。

## 运行（在仓库根目录；Python 3.10+，无第三方依赖）

### 1. 更新代码并抽样

```powershell
git pull --ff-only origin main
python 05_code/gsm8k_external_validation.py prepare
```

生成 `06_results/gsm8k_zh_holdout/sample_30_seed20261211.csv`。已有该文件时不要重新抽样覆盖；直接继续。

### 2. 标注及复核

在 CSV 中填 D_actual（参考解有效运算构成的最长依赖链节点数），并在 annotator 与 annotation_notes 中记录复核人和说明。M8-only 不要求 N_actual、B。AI 可以初标，但要人工复核后固定 CSV；不要把模型调用生成的解答用于标注。沿用历史 59 题的 D 口径，不临时更换计数规则。

```powershell
python 05_code/gsm8k_external_validation.py validate --m8-only
python 05_code/gsm8k_external_validation.py run --m8-only
```

第二条命令是 dry run（不调用 API），将打印预调用预测 CSV 路径。记录路径与 SHA256。建议保留文件副本；标注冻结后不能再改动。

### 3. 冻结分组和负载分配，再调用模型

将下方第一行中的路径替换成 dry run 输出的实际 CSV 路径（含哈希后缀）。PowerShell 变量在同一个终端内继续使用。

```powershell
$pre = "06_results/gsm8k_zh_holdout/这里替换成实际预调用预测文件名.csv"
$plan = "06_results/gsm8k_zh_holdout/chapter5_batch_plan_30.json"
python 05_code/chapter5_batch_validation.py plan --pre $pre --plan $plan --group-size 10
python 05_code/gsm8k_external_validation.py run --m8-only --execute
```

此前应在本终端安全设置 LLM_API_KEY；如实验使用自有服务地址，也设置 LLM_BASE_URL（不含末尾 /chat/completions）。不要写进 Git、截图或聊天。运行中断时用同样参数再次运行，正常已完成的 qid/rep 将被跳过；出现模型不一致、截断、计费不确定或异常用量时先检查，不要擅自删调用记录然后重跑。

### 4. 逐题评估和分组评估

```powershell
python 05_code/gsm8k_external_validation.py analyze
python 05_code/chapter5_batch_validation.py evaluate --pre $pre --plan $plan --predictions 06_results/gsm8k_zh_holdout/gsm8k_external_predictions.csv --output-dir 06_results/gsm8k_zh_holdout/chapter5_batch_30
```

结果：

- gsm8k_external_predictions.csv：逐题预测和实际均值、输入长度误差分析所需字段、正确率。
- gsm8k_external_metrics.csv：M0、M3、M8 的 Log RMSE、Token MAE/MAPE、总量误差等。
- gsm8k_external_validation_report.md：调用和单题验证报告。
- chapter5_batch_30/group_total_details.csv、group_total_summary.csv：各组实际与预测总量、有符号偏差、组级 MAPE。
- chapter5_batch_30/allocation_details.csv、allocation_summary.csv：交替分配、M3 长度分配、M8 结构与长度分配，按实际输出 Token 计算两批差、较大批负载，以及改善/变差/持平。
- chapter5_batch_30/chapter5_batch_report.md：第五章简要报告。
- 保留原始 JSONL、预调用 CSV、抽样标注 CSV、分配 JSON 以便审计。

分组策略只用预调用预测值。真实消耗用于事后评分，并非实际并发时延测试。三组仅供展示小规模应用结果，不保证模型一定优于基线。不得将模拟测试结果写入论文。

## 关于已有 200 题

原 200 题计划仍保留。如选择跑 200 题，可在人工复核 sample_200_seed20261208_AI初标_v1.csv 后对 validate、run、analyze 显式传入同一个 --sample-file 路径，run 指定 --seed 20261208；每题三次、600 次调用。不要同时重复运行 30 题和 200 题除非确有需求并有预算。若需要 M0–M8 全模型评估，必须确认 N、B 标注与历史训练口径一致，不能直接复用未复核的 AI 宽度。 
