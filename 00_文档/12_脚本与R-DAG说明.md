# 12 脚本与 R-DAG 说明 —— 让"数据在、脚本没了"不再发生

> 生成：2026-11-29｜工作目录：`H:\Research`
> 本文件解决上一轮交接时的两个坑：**生成 `_merge_60.csv` 的脚本没留存**、**`_make_final.py`/`_recalc.py` 硬编码 `D:\Research` 换盘后跑不了**。

---

## 1. `07_rdag/` 里都有什么（其实都还在）

| 文件 | 是什么 | 能不能重造 |
|---|---|---|
| `rdag_60题.csv` | 60 道真实题的 **R-DAG 自动特征**（tagged/plain 解析、depth、width、n_steps、保守版、与旧列是否一致） | ✅ `05_code/rdag.py --bank` |
| `rdag_60题详情.json` | 上面那张表的明细（每题的步骤树、边、歧义点） | ✅ 同上 |
| `D_B_改进版_60题.csv` | **最终特征**（35 自动 + 21 人工回判 + 4 等式兜底），带 `来源/可信度` 列 | ✅ `05_code/_make_final.py` |
| `_merge_60.csv` | 旧合并表：每题 `T`（总 token 中位数）、旧 D/B、新 D/B、正确率 | ✅ `05_code/merge_rdag_60.py`（新写的） |
| `_uncert_all.json`、`_review_batch.txt` | 人工判读用的中间材料 | 可重造 |
| `graphs/`、`svg/`、`看这里_60题R-DAG全图.html` | 每题的结构图（给论文/答辩用） | ✅ `rdag.py` |
| `D_B_准确度评估.md`、`R-DAG提取说明.md` | 方法说明 | 文字，不需重造 |

---

## 2. 新脚本 `05_code/merge_rdag_60.py`（这是补上的那一环）

作用：把「真实题跑数记录」和「R-DAG 结构特征」合并，并顺手把弹性回归打出来。**全相对路径**，换电脑换盘都能跑。

```
runtime\python.exe 05_code\merge_rdag_60.py                                   # 默认：完成 token 均值 + 最终特征
runtime\python.exe 05_code\merge_rdag_60.py --db auto --metric total `
    --out 07_rdag/_merge_60.csv                                        # 复刻旧 _merge_60.csv
```

参数：

| 参数 | 取值 | 含义 |
|---|---|---|
| `--in` | 默认 `06_results/raw_real60.csv` | 哪个跑数记录 |
| `--db` | `final`（默认）/ `auto` | 用最终特征还是纯自动特征 |
| `--metric` | `comp`（默认）/ `total` | 每题「完成 token 均值」/「总 token 中位数」 |
| `--out` | 默认 `07_rdag/_merge_60.csv` | 输出合并表 |

输出表结构沿用旧表：`题号,T,Dold,Bold,Dnew,Bnew,Nnew,acc`；另外在屏幕上直接给三条回归（旧列、新列、新列+题面长度）。

### ⚠ 一个必须写进论文注意的口径问题

**旧 `_merge_60.csv` 的 `T` 是"每题总 token 的中位数"**（我逐题反推验证：60 题全部等于 `median(total_tokens)`）。
而受控实验（`analyze.py`、`token_analysis.m`）用的是**完成 token 的均值**。

两者不可混用：
- `total_tokens` = 题面 + 回答，**题面长度直接进被解释变量**，等于把混杂变量塞进 Y 里；
- 真实题 60 道题的题面长度差得很远，这个差别会全部算到 D/B 头上。

所以：**真实题重跑后，一律用 `--metric comp`**（默认值就是它），旧那张 `_merge_60.csv` 只当历史存档。

---

## 3. 已验证：脚本能重造出与旧表一致的结果

| 验证项 | 结果 |
|---|---|
| `merge_rdag_60.py --db auto --metric total` vs 旧 `_merge_60.csv` | **60/60 行内容完全相同**（逐字段相等；只有编码/换行格式不同） |
| `_make_final.py` 重跑 | 60 题：35 `auto` / 21 `manual` / 4 `eq_fallback`；与旧列相比 N 46/60、D 35/60、B 30/60 相同 |
| `_recalc.py` 重跑 | 改进版 `a=5.399, b1=0.089, b2=0.230, R²=0.193`；旧列 `a=4.997, b1=0.221, b2=0.483, R²=0.367` —— 与交接文档记的旧数字一致 |

结论：`07_rdag` 的链条 **已完整复原且可一键重跑**，之前"脚本丢失"的问题不存在了。

---

## 4. 真实题重跑之后，按这 4 步走

```
REM 1) 重新跑（需要 API Key；旧文件先改名存档，别让断点续跑把新旧混在一起）
ren 06_results\raw_real60.csv raw_real60_round1_old.csv
runtime\python.exe 05_code\run_experiment.py --bank real --reps 5

REM 2) 结构与跑数合并（用完成 token 口径）
runtime\python.exe 05_code\merge_rdag_60.py --in 06_results\raw_real60.csv --metric comp

REM 3) 表 1~4
runtime\python.exe 05_code\analyze.py --in 06_results\raw_real60.csv --csv

REM 4) 论文用图（MATLAB，需把 token_analysis.m 复制一份改输入名）
```

注意事项：
- `run_experiment.py` 的断点续跑键是 `(题号, rep, model)`，**换题后必须先改名/移走旧记录**，否则 rep1~3 还是旧数据，rep4~5 是新数据，混在一张表里；
- 如果 P052 已经换成了新题（uid 7768，答案 370），新跑的 60 题里它是"新题"，别再按旧办法剔除；
- 跑数记录里的 `D_depth/B_branch` 仍是**旧启发式列**（`run_experiment.py` 原样写入题库里的值），结构分析必须走第 2 步合并后的 `Dnew/Bnew`。

---

## 5. 真实题结果怎么解读（别过度解读）

用**最终特征 + 完成 token 均值**（推荐口径）重算，60 道真实题：

| 模型 | b1 (lnD) | b2 (lnB) | R² |
|---|---|---|---|
| 只用 R-DAG 结构 | 0.057 (t=0.57) | 0.229 (t=2.54) | 0.114 |
| 结构 + 题面长度 | −0.064 (t=−0.64) | 0.040 (t=0.38) | 0.243（长度 0.774, t=3.08） |
| 只用题面长度 | — | — | 0.234 |

加宽/加长 = 4.0（差 0.172 ± 0.134，t=1.28）——**方向对（宽更贵），但不显著**。

换旧的"总 token 中位数"口径：b1=0.089、b2=0.230、R²=0.193，比值 2.6。两种口径结论同向不同量级，**这本身就是论文里要说明的口径敏感性**。

也就是说：**60 道真实题上，"加宽比加长贵"这个效应方向一致但看不显著**。原因有三，论文里要老实写：

1. 题量小（60 题）、每题 3 次，噪声大（b1 的标准误就有 0.10）；
2. 真实题的 D/B 是**从参考答案反推**的，35 题自动 + 21 题人工 + 4 题兜底，本身带误差（见 `D_B_准确度评估.md`、`R-DAG提取说明.md`）；
3. 真实题题面长度差异巨大：**只用题面长度就解释 23%~43%**，控制长度后 b2 掉到 0.04（不显著）。

→ 定位：真实题是**外部效度辅助证据**（"换到真实题上方向一致，但样本小、不显著，主要被题面长度解释"），**主证据必须是受控实验 + P0-3 长度对照**。答辩被问到这里，这三点就是答法。

---

## 6. 顺带发现的两个可清理目录

- `_archive\系统垃圾_aaaa\`：早期草稿（mock_test、第一批数据体检等），论文用不到；
- `_archive\MATLAB修复包\_matlab_payload\`：MATLAB 的残留（一个 15 MB 的 zip），与本题无关。

**先不删**，等您确认没有别处引用再清。
