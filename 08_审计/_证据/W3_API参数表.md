# W3 审计：模型身份与 API 参数溯源表

- 审计范围：`D:\Research`（只读）。本表只依据仓库内可读文件与数据，未联网、未调用任何 API。
- 审计日期：2026-12-06。工作流：W3（数据与参数溯源）。
- 复算脚本：`08_审计\_证据\_tmp_stats.py`（逐 CSV 统计）、`08_审计\_证据\_tmp_dup.py` / `_tmp_dup2.py`（重复文件比对）、`08_审计\_证据\_tmp_src.py`（题库溯源）。
- 一句话结论：**能确认"我们请求的是 `deepseek-chat`、temperature=0、max_tokens=2048"，但这三项目前都只有代码/批处理/CSV 三手间接证据；项目从未落盘任何原始请求体、返回体或服务端回执，模型名与参数属"部分可追溯"，账单级成本属"不可追溯"。**

---

## 1. 档次定义（本表统一口径）

| 档次 | 定义 |
|---|---|
| **可追溯** | 仓库内有原始记录可直接查证，且能逐条对照（原始返回体、官方回执、带签名的日志等） |
| **部分可追溯** | 只有"我们自产的间接记录"：自己写的 CSV 字段、代码里的默认值、批处理脚本、事后文档；缺原始请求/返回体或服务端证据，无法排除运行期被改写 |
| **不可追溯** | 仓库内无任何记录，只能推测或从旁证反推 |

---

## 2. 结论速览

| # | 检查项 | 记录值 | 档次 | 直接影响 |
|---|---|---|---|---|
| 1 | 模型名（请求侧） | `deepseek-chat` | **部分可追溯** | 论文可写"调用 deepseek-chat"，但不能写"服务端确认返回 deepseek-chat" |
| 2 | 服务端返回的 `model` 字段 | 无记录 | **不可追溯** | 无法排除服务端路由/别名替换 |
| 3 | API base_url | `https://api.deepseek.com/v1` | 部分可追溯 | 可确认端点，无逐次记录 |
| 4 | temperature | 0.0 | 部分可追溯（弱） | 无逐次记录，仅代码默认 + 批处理参数 |
| 5 | max_tokens | 2048 | 部分可追溯（弱） | 同上；实测最大 completion=1714 未触顶（旁证） |
| 6 | 提示词版本 | 单一硬编码 SYSTEM_PROMPT + 题库原题 | 部分可追溯 | 当前代码可复现，无版本号/哈希/逐次记录 |
| 7 | 用户消息（题面） | 题库 `题目文本` 原文 | **可追溯**（以"当前仓库=运行期仓库"为前提） | 60 题可逐字对照，P052 替换有独立记录 |
| 8 | 调用日期/时间 | CSV `ts`，2026-11-26 23:36 ~ 2026-12-03 19:40 | 部分可追溯 | 本地时钟、写盘时刻，非服务端时间 |
| 9 | token 口径 | usage 的 prompt/completion/total | 部分可追溯 | 只有转抄字段，无原始返回体可重算 |
| 10 | 缓存命中 token | 未记录 | **不可追溯** | DeepSeek 账单按 cache hit/miss 分价，此项缺失即无法算准账单 |
| 11 | 原始请求体/返回体日志 | **不存在** | **不可追溯** | 一切参数只能靠代码倒推 |
| 12 | 断点续跑键 | `(题号, rep, model)` | 部分可追溯 | 可解释行唯一性，但不记录运行配置 |
| 13 | 实际 reps | controlled=3、real60=3、padded=5 | 部分可追溯（由行数反推） | 批处理里 reps 是交互输入，无落盘 |
| 14 | 实际命令行 / `--out` | 无记录 | **不可追溯** | 见 §6：现存 CSV 不是批处理默认输出路径 |
| 15 | `system_fingerprint` / request-id | 无记录 | **不可追溯** | 无服务端指纹可校验 |

统计：可追溯 1 项；部分可追溯 9 项；不可追溯 5 项。

---

## 3. 逐项详情与证据

### 3.1 模型名（请求侧）＝ `deepseek-chat`

- 代码默认值：`05_code\run_experiment.py:389`
  `ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "deepseek-chat"))`
- 批处理显式设置：`3_跑实验_需要APIKey.bat:26` `set "LLM_MODEL=deepseek-chat"`
- 请求体只用一个 model 字段：`05_code\run_experiment.py:245` `"model": model,`
- 实测数据：14 个逐次调用 CSV 的 `model` 列 **100% 为 `deepseek-chat`**（无第二种取值）：
  `raw_controlled.csv`(225)、`raw_padded.csv`(375)、`raw_real60.csv`(180)、`raw_real60_rdag.csv`(180)、`raw_real60_round1_oldP052.csv`(180)、`raw_real60_clean.csv`(174)、`_robust\raw_real60_clean2.csv`(174)、`_cnum_C0/C1/C1_redo/C1_redo2`(45/45/18/15)、`_pilot_C0/C1/orig`(15/15/15)。
- **结论（部分可追溯）**：能确认"我们发给 API 的 model 字段是 `deepseek-chat`"。因为 `model` 列是脚本把命令行参数原样写回 CSV（`:481` 取 `a.model` → `:452-455` 落盘），所以它是**请求参数的自记录**，不是服务端回执。仓库中没有任何一处读取 `body["model"]`，因此**不能**确认服务端实际返回的模型名（DeepSeek 可能按别名路由到具体快照版本）。论文措辞建议："使用 `deepseek-chat` 端点"，不要写"模型版本为 deepseek-chat-xxxx"。

### 3.2 服务端返回的 `model` 字段＝无记录（不可追溯）

- `05_code\run_experiment.py:257-269` 读出响应后只取：`choices[0].message.content`、`usage.prompt_tokens / completion_tokens / total_tokens`、`completion_tokens_details.reasoning_tokens`、`choices[0].finish_reason`。
- 全文搜 `body["model"]`、`"model"` 在响应解析段 → 0 处命中。
- **结论**：无原始返回体、无 model 字段记录，属不可追溯。若要补，只需在 `call_api` 返回值里加 `body.get("model")` 与 `body.get("system_fingerprint")`。

### 3.3 base_url

- `05_code\run_experiment.py:410` `base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1")`
- `3_跑实验_需要APIKey.bat:25` `set "LLM_BASE_URL=https://api.deepseek.com/v1"`
- **档次：部分可追溯**（端点可见，无逐次记录）。

### 3.4 temperature＝0.0

- `05_code\run_experiment.py:386` `ap.add_argument("--temperature", type=float, default=0.0)`
- `3_跑实验_需要APIKey.bat:35` 显式 `--temperature 0`
- 文档：`00_文档\00_项目总览_对外交接版.md:79` `预算：DeepSeek deepseek-chat，temperature=0，max_tokens=2048；全部实验合计不到 2 元。`
- **关键缺口：CSV 无 `temperature` 列**（见 §4，17 列中无任何请求参数列），无请求日志。
- **档次：部分可追溯（弱）**。值可复现（默认值 0.0），但无法证明每次运行都未用别值覆盖；rep 数在批处理里是交互输入（`bat:28-30`），说明同一次交互里其他参数也可能被临时改过。

### 3.5 max_tokens＝2048

- `05_code\run_experiment.py:387` `ap.add_argument("--max-tokens", type=int, default=2048)`
- 批处理**未显式传** `--max-tokens`（`bat:35` 只有 `--reps` 与 `--temperature`）→ 走默认 2048。
- 旁证（非证明）：14 个 CSV 中 `completion_tokens` 最大值 = **1714**（`raw_real60_clean.csv`），`finish_reason` 全部 `stop`、0 条 `length`，与"未被 max_tokens 截断"一致。
- **档次：部分可追溯（弱）**。

### 3.6 提示词版本

- 唯一 system prompt：`05_code\run_experiment.py:120`
  `SYSTEM_PROMPT = "你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。"`
- user message ＝ 题库 `题目文本` 原文：`:478` `prompt = p["题目文本"]`；无 few-shot、无额外包装。
- 无 prompt 版本号、无哈希、无 `prompts/` 目录、无 git 版本记录（仓库内无 `.git` 可查）。
- **档次：部分可追溯**。当前代码可逐字复现 prompt，但无法证明 11-26 至 12-03 期间 prompt 未被改过、也无法说明每次运行使用的是哪一版。

### 3.7 用户消息（题面）＝ 可追溯（有条件）

- 请求内容完全由 `-prompt = p["题目文本"]` 决定（`:478`），而 `--bank` 指向的题库文件在库：`04_templates\题库_候选60题.csv` 等。
- CSV 有 `题号`（P001–P060），与题库唯一对应；`raw_real60*.csv` 60 题、`raw_padded/controlled` 75 题、`_cnum/_pilot` 15 题，均可回指题库行。
- 独立交叉证据：`00_文档\09_题库歧义排查与P052替换记录.md:4,125-130`（P052 由海星题替换为 uid 7768/答案 370）、`00_文档\08_题库答案体检报告.md`（60/60 与源一致）。
- **档次：可追溯**（前提：当前仓库文件即运行期文件；此前提无法用日志证明，但 P052 替换记录与运行日期先后一致）。

### 3.8 调用日期/时间

`ts` 写盘时刻，本地时区、无时区标记，非服务端时间：

| 文件 | 行数 | ts 起 | ts 止 |
|---|---|---|---|
| raw_controlled.csv | 225 | 2026-11-27 19:15:44 | 2026-11-27 19:21:01 |
| raw_padded.csv | 375 | 2026-12-01 16:45:01 | 2026-12-03 19:38:12 |
| raw_real60.csv | 180 | 2026-11-27 18:40:42 | 2026-11-27 18:45:07 |
| raw_real60_rdag.csv | 180 | 2026-11-27 18:40:42 | 2026-11-27 18:45:07 |
| raw_real60_round1_oldP052.csv | 180 | 2026-11-27 18:40:42 | 2026-11-27 18:45:07 |
| raw_real60_clean.csv | 174 | 2026-11-26 23:36:20 | 2026-11-26 23:41:08 |
| _robust\raw_real60_clean2.csv | 174 | 2026-11-27 18:40:42 | 2026-11-27 18:45:07 |
| _cnum_C0.csv | 45 | 2026-12-03 19:37:48 | 2026-12-03 19:38:50 |
| _cnum_C1.csv | 45 | 2026-12-03 19:38:52 | 2026-12-03 19:40:02 |
| _cnum_C1_redo.csv | 18 | 2026-12-03 19:35:05 | 2026-12-03 19:35:34 |
| _cnum_C1_redo2.csv | 15 | 2026-12-03 19:36:16 | 2026-12-03 19:36:36 |
| _pilot_C0.csv | 15 | 2026-12-03 19:30:17 | 2026-12-03 19:30:38 |
| _pilot_C1.csv | 15 | 2026-12-03 19:30:40 | 2026-12-03 19:31:00 |
| _pilot_orig.csv | 15 | 2026-12-03 19:29:54 | 2026-12-03 19:30:15 |

- 写入位置：`:526` `"ts": time.strftime("%Y-%m-%d %H:%M:%S")`。
- **档次：部分可追溯**（自产时间戳；可与 `latency_s` 串行性互证，但无服务端回执）。

### 3.9 token 口径＝部分可追溯

- 取值：`05_code\run_experiment.py:262-269` 直接读 `usage.prompt_tokens / completion_tokens / total_tokens / completion_tokens_details.reasoning_tokens`；`:514-521` 原样写入 4 列。
- 全量核对（14 个逐次调用文件，共 1,656 行）：**`total_tokens = prompt_tokens + completion_tokens` 全部成立，0 例外**；`reasoning_tokens` 全部为空字符串（与 deepseek-chat 非推理模型一致）。
- 研究实际使用口径：`06_results\token_analysis.m:52` `tok = col_num (T, 'completion_tokens', 8);  % 因变量：模型生成 token` → 用 **completion_tokens**，正确且与 CSV 一致。
- **档次：部分可追溯**：口径清楚、字段内部自洽，但只有转抄字段；无原始返回体可重算，也无法验证是否含 reasoning tokens（本模型应为 0）。

### 3.10 缓存命中 token＝未记录（不可追溯）

- 全文 `05_code\*.py` 搜 `cache` / `prompt_cache` → **0 处命中**。
- DeepSeek 的 usage 通常还带 `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`（缓存命中输入按更低单价计费），本项目**从未读取**，CSV 也没有对应列。
- **影响**：即使拿到官方单价，也只能算出账单的**上界**（全部按 cache miss 计），无法复现真实账单。

### 3.11 原始请求体/返回体日志＝不存在（不可追溯）

见 §7 的 glob 检索结果。项目内 0 个 `.log`、0 个 `*.jsonl`（除第三方下载件与会话存档）、项目自有 `.json` 全部是"数据/结果"而非"请求日志"。`05_code\_console.txt` 内容仅环境探测一行，无请求记录。

### 3.12 断点续跑键＝`(题号, rep, model)`

- `05_code\run_experiment.py:455` `done.add((row["题号"], row["rep"], row["model"]))`
- `:476` `if (p["题号"], str(rep), a.model) in done: continue`
- **档次：部分可追溯**。可解释 CSV 行唯一性（每 (题号,rep) 一行）；但**不含 temperature/max_tokens/bank 路径**，因此若参数改过而题号/rep 未变，续跑会**跳过新条件下的调用**、复用旧结果——这是一个真实的方法学风险点：raw_padded 跨 12-01 至 12-03 三天、且 12-03 曾重跑 C 臂，若中途改变过参数，CSV 无法区分。

### 3.13 实际 reps

- 批处理 `bat:28-30`：`set "REPS=5"` 后 `set /p "REPS=Repeats per problem, press Enter for 5:"` → **交互输入，最终值不落盘**。
- 由行数反推：controlled 225/75=3、raw_real60 180/60=3、padded 375/75=5、_cnum 45/15=3、_pilot 15/5=3。
- **档次：部分可追溯（仅能反推）**。与 `00_文档\00_项目总览_对外交接版.md:79` 的"全部实验"说法并不冲突，但说明**不同批次 reps 不同（3 vs 5）**，论文描述需逐批说明。

### 3.14 实际命令行/输出路径＝无记录（不可追溯）

- `bat:35` 调用命令**未传 `--out`**，故 `--out` 走默认 `06_results\raw.csv`（`:384`）；而现存真实数据文件均不叫 `raw.csv`。
- **结论**：现有 CSV 不是由该批处理直接生成，而是**手工命令行**（带 `--out`）运行；命令历史未落盘，参数只能倒推。

### 3.15 `system_fingerprint` / request-id＝无记录（不可追溯）

响应头与指纹均未保存，无法校验服务端配置漂移。

---

## 4. CSV 字段一致性（证明"无请求参数列"）

- 14 个逐次调用 CSV **列完全相同（17 列）**，顺序固定：
  `题号, D_depth, B_branch, n_steps, model, rep, prompt_tokens, completion_tokens, reasoning_tokens, total_tokens, latency_s, finish_reason, extracted_answer, expect_ans, is_correct, raw_output, ts`
- 列名中**不含** `temperature`、`max_tokens`、`request_time`、`cache_hit`、`system_fingerprint`、`prompt_version` 任何一项。
- 聚合表 `raw_controlled_groups.csv` / `token_analysis_table1.csv` / `_robust\robust__table1.csv` 为 8 列 `D_depth,B_branch,n,mean,median,sd,acc,per_step`（无模型信息）。

## 5. 调用链关键行（可复现的证据链）

```
:120  SYSTEM_PROMPT = "你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。"
:242  def call_api(base, key, model, prompt, temperature, max_tokens, timeout=180)
:245      "model": model,
:257  with urllib.request.urlopen(req, timeout=timeout) as r:
:258      body = json.loads(r.read().decode("utf-8"))
:260-269  只取 choices / usage / finish_reason（不取 body["model"]）
:386-389  --temperature 默认 0.0；--max-tokens 默认 2048；--model 默认 env LLM_MODEL 否则 deepseek-chat
:410  base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1")
:455  done.add((row["题号"], row["rep"], row["model"]))
:476  续跑跳过判断（键同上）
:478  prompt = p["题目文本"]
:483  res = call_api(base, key, a.model, prompt, a.temperature, a.max_tokens)
:525  "raw_output": res["raw_output"].replace("\n","\\n")[:4000]   # 截断 4000 字，非原始返回体
:526  "ts": time.strftime("%Y-%m-%d %H:%M:%S")                    # 本地时钟
```

## 6. raw_output 不是原始返回体

- `:525` 只存 `message.content`（模型可见输出），并做了 `\n` 转义与 4000 字截断；**不含** `usage` 原文、`model`、`id`、`system_fingerprint`、`created`、`logprobs`、请求侧 params。
- 因此即使想"从 raw_output 反推服务端信息"也不可能。

## 7. "无原始请求日志"的检索证据

| 检索 | 命令/范围 | 结果 |
|---|---|---|
| 全部 JSON | `**/*.json*`（全项目） | 3,765 个：3,502 在 `_archive`（DSH 运行时/会话存档）、257 在 `_dl`（下载的开源仓库）；**项目自有仅 5 个数据/结果文件**：`07_rdag\_uncert_all.json`、`07_rdag\rdag_60题详情.json`、`07_rdag\_full1319_rdag.json`、`02_datasets\gsm8k_zh\GSM8K_zh.json`、`02_datasets\gsm8k_zhtw\{test,train}.json` |
| 全部日志 | `**/*.log` | **0 个** |
| JSONL | `**/*.jsonl` | 仅 `_dl`（第三方仓库）与 `_archive`（会话存档）；`00_文档/04_templates/05_code/06_results/07_rdag/08_审计` 下 **0 个** |
| 控制台 | `05_code\_console.txt` | 仅 `isatty=False console_cp=None stdout_enc='utf-8' writer=TextIOWrapper probe: n/a`，无请求内容 |
| 代码内 | `05_code\*.py` 搜 `logging`、`\.write\(` 到日志文件 | 无请求日志写入 |

**判定：无原始请求日志与返回体落盘。模型名/温度/max_tokens 只能依据代码默认值、批处理脚本与 CSV 的 `model` 列，属"部分可追溯"；服务端侧信息属"不可追溯"。**

---

## 8. 附带发现：三个 raw_real60 文件是同一批调用（重要）

用 `(题号, rep, prompt_tokens, completion_tokens, latency_s, extracted_answer, is_correct, md5(raw_output))` 逐行比对：

| 比对 | 结果 |
|---|---|
| `raw_real60.csv` vs `raw_real60_rdag.csv` | **180/180 行完全同一批调用**（含 raw_output 哈希、latency）；仅 `D_depth/B_branch` 有 **105/180 行不同**（如 P001 由 (1,2) 改为 (2,1)） |
| `raw_real60.csv` vs `raw_real60_round1_oldP052.csv` | **180/180 行调用与 D/B 标注全部相同**（纯重复文件） |
| `_robust\raw_real60_clean2.csv` vs `raw_real60.csv` | 174/174 行**完全包含于** raw_real60（即 raw_real60 去掉 P003、P052 两个题号后的子集） |
| `raw_real60_clean.csv` vs `raw_real60.csv` | 不同一次运行（ts 11-26 vs 11-27、latency/文本不同），174 行、59 题号（缺 P003），其中 3 题只有 2 次重复 |

**审计含义**：①`raw_real60.csv` 与 `raw_real60_rdag.csv` 不是两次独立实验，任何"180+180=360 次调用"的计数、成本或显著性口径都会重复计数；②`_robust` 的分析样本是主样本的子集，不是独立复现；③`raw_real60_clean.csv` 才是同日外的另一次真实调用。建议在论文中明确文件谱系。

## 9. token 实测总量（供成本公式引用，已去重口径）

按 CSV 逐行求和（prompt / completion）：
`raw_controlled` 30,951 / 46,445；`raw_padded` 109,345 / 76,901；`raw_real60` 15,276 / 37,415；`raw_real60_clean` 14,820 / 36,542；`_cnum_C0` 3,930 / 9,010；`_cnum_C1` 3,930 / 9,707；`_cnum_C1_redo` 1,773 / 4,768；`_cnum_C1_redo2` 1,446 / 2,940；`_pilot_C0` 1,101 / 2,825；`_pilot_C1` 1,113 / 2,429；`_pilot_orig` 942 / 2,792。

**去重后（剔除 rdag、round1、clean2 三个重复/子集文件）合计：1,122 次调用、prompt 184,627 tokens、completion 231,774 tokens、共 416,401 tokens。**
各文件平均单次 prompt 从 **62.8**（_pilot_orig）到 **291.6**（raw_padded），相差 **4.6 倍** → 用"每次固定几分钱"估算成本必然失真（详见《W3_成本公式位置.md》）。
