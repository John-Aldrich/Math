# 01_papers 文献总览

> 整理时间：2026-12-01　｜　范围：`13_项目关键信息.txt` 里列出的 7 条参考文献（[1]–[7]），外加 1 篇补充（[2b] Kojima, Zero-shot CoT）
> 本文件说明每篇文献做了什么、关键数字、**对本课题的用处**，以及写论文时该放在哪一节。
> `*.pdf` 是正式版本，`*.txt` 是用 ar5iv 转出的全文（供检索/引用原文，公式排版有噪音，**引用数字以 PDF 为准**）。

---

## 0. 文件清单与状态

| 编号 | 文件 | 标题 | 出处·年份 | 状态 |
|---|---|---|---|---|
| [1] | `2021_GSM8K_TrainingVerifiers_arXiv2110.14168.pdf` | Training Verifiers to Solve Math Word Problems | arXiv 2110.14168, OpenAI, 2021 | ✅ PDF + 全文 |
| [2] | `2022_ChainOfThought_Wei_arXiv2201.11903.pdf` | Chain-of-Thought Prompting Elicits Reasoning in LLMs | NeurIPS 2022, Google, arXiv 2201.11903 | ✅ PDF + 全文 |
| [2b] | `2022_ZeroShotReasoners_Kojima_arXiv2205.11916.pdf` | Large Language Models are Zero-Shot Reasoners | NeurIPS 2022, U-Tokyo/Google, arXiv 2205.11916 | ✅ PDF + 全文（补充） |
| [3] | `2024_GSM-Symbolic_Mirzadeh_arXiv2410.05229.pdf` | GSM-Symbolic: Understanding the Limitations of Mathematical Reasoning | arXiv 2410.05229, Apple, 2024 | ✅ PDF + 全文 |
| [4] | `2025_CriticalThinking_ACL_2025.ijcnlp-long.57.pdf`<br>`2025_CriticalThinking_arXiv2504.01935.pdf` | Critical Thinking: Which Kinds of Complexity Govern Optimal Reasoning Length? | IJCNLP-AACL 2025, pp.1038–1060, arXiv 2504.01935 | ✅ 两个版本 PDF + 全文 |
| [5] | `2026_ReasoningTax_arXiv2608.26235.pdf`<br>`2026_ReasoningTax_2608.26235.txt` | The Reasoning Tax: Token Economics of LLM Reasoning Across Task Types and Deployment Contexts | arXiv 2608.26235, Lenovo, 2026（LNCS 排版，未见正式会议） | ✅ PDF + 全文 |
| [6] | `2025_CARD_ComplexityAwareRecursiveDecomposition_arXiv2601.04210.pdf` | Complexity Aware/Agnostic Recursive Decomposition for Math Reasoning（CARD） | ACM EILM 2025, DOI 10.1145/3788731.3788750；arXiv 2601.04210（西南交大） | ⚠️ ACM 版付费墙，用 arXiv 版全文 |
| [7] | `2025_s1_SimpleTestTimeScaling_arXiv2501.19393.pdf` | s1: Simple test-time scaling | arXiv 2501.19393, Stanford/AI2/UW, 2025 | ✅ PDF + 全文 |

辅助文件：`_html2txt.py`（ar5iv 网页转纯文本的小脚本，只用于阅读，不参与分析）。

---

## 1. 一句话：这 7 篇各自负责什么

- **[1][2][2b]** = 背景与题库来源：真实题从哪来、"逐步推理"为什么会产生大量输出 token；[2b] 是你所用 prompt 的直接出处。
- **[3]** = 反方证据：无关信息**能**弄坏模型 → 你必须证明自己的"中性填充"为什么无害（P0-3 已经证明：0 掉点、100% 正确）。
- **[4]** = 最危险的一篇：它说"状态空间复杂度（≈广度的近义概念）与最优长度几乎无关"，与你的 b₂≈0.89 表面冲突，**必须在论文里正面处理**。
- **[5]** = 最直接的对标："任务结构比名义难度更能预测 token 效率"，与你的核心论点同向，但粒度是基准级而非题目级。
- **[6]** = 理论→工程的落点：它证明了"先估复杂度再分配预算"能同时提准确率和省 token，你的 D/B 正好是它的 ρ 的可解释版。
- **[7]** = 工程手段：budget forcing 能在生成时直接控长度，用于"讨论/未来工作"。

---

## 2. 逐篇总结

### [1] GSM8K：Training Verifiers to Solve Math Word Problems（OpenAI, 2021）

**做了什么**：发布 GSM8K——8.5K 道人工编写的小学数学应用题，7.5K 训练 / 1K 测试，每题需要 **2–8 个推理步骤**，只涉及 + − × ÷，答案以 `<<表达式=结果>>` 标注；刻意避免模板化以保证语言多样性。比较"直接微调"与"采样多条解 + 训练一个验证器来打分选优"。

**关键数字**：
- 175B 模型 + 验证器，效果约等于 **30× 模型规模** 的提升；
- 6B 验证器略优于微调 175B；
- 验证器的数据效率显著高于纯微调。

**对本课题的用处**：
1. 你的"真实题题库"就是从这里取的 60 道（P001–P052、P054–P061）——写"数据来源"时引它。
2. "2–8 步"是文献里最早的步数区间，和你受控库 `n_steps ∈ {2,3,4,5,6,7,8,10,11,13}` 是同一口径，可以写"我们的深度档 D=1..5 落在 GSM8K 的步数范围内，保证外部效度"。
3. 它是"固定 prompt 下正确率可以被验证器抬升"的证据，反过来说明**长度/采样是模型侧可调的变量**，为你的 R(q) 讨论提供背景。

---

### [2] Chain-of-Thought Prompting（Google, NeurIPS 2022）

**做了什么**：给 8 个"带推理过程的示例"做 few-shot，让模型先写中间步骤再给答案。在算术、常识、符号推理三类任务上，用 GPT-3 175B / LaMDA / PaLM 540B 三个模型验证。

**关键数字**：
- PaLM 540B + 8 个 CoT 示例，GSM8K 从 **17.9% → 56.9%**（Figure 2 标 18 vs 57），超过微调 GPT-3 + 验证器；
- 增益随模型规模出现"涌现"：小模型上 CoT 反而更差。

**对本课题的用处**：
1. 解释你的因变量为什么选 **completion_tokens**：CoT 把"推理"变成可见文本，输出长度不是噪声而是产物。
2. 论文第一章可以写："CoT 之后，模型的思考过程本身就是被计费的 token；因此研究'题目结构→思考长度'有了直接的经济意义。"

---

### [2b] Large Language Models are Zero-Shot Reasoners（Kojima et al., NeurIPS 2022，补充）

> 这篇不在 `13_项目关键信息.txt` 的 7 条里，是**你实际所用 prompt 的直系出处**，建议补进参考文献。

**做了什么**：证明不需要任何示例，只在答案前加一句 **"Let's think step by step"**，就能在算术（MultiArith、GSM8K、AQUA-RAT、SVAMP）、符号（Last Letter、Coin Flip）、常识（CSQA、StrategyQA）、逻辑（Date Understanding、Tracking Shuffled Objects）等多样任务上大幅提升。方法是**两阶段提示**：第一阶段用"Let's think step by step"生成推理链；第二阶段把推理链拼回去，再用固定的答案引导句（数学题用 "Therefore, the answer (arabic numerals) is"）抽最终答案。

**关键数字**（text-davinci-002）：
- MultiArith **17.7% → 78.7%**
- GSM8K **10.4% → 40.7%**
- PaLM 540B 上有同量级提升；同一个 prompt 模板跨所有任务通用；
- 但仍弱于带示例的 few-shot CoT，且对**指令微调模型**依赖更强（base 模型上效果差很多）。

**对本课题的用处**：
1. **你系统提示词"请一步一步推理，最后单独一行输出「答案：<数值>」"就是 Zero-shot-CoT 的典型形态**——引它比引 Wei 更准确地解释了"我的 prompt 为什么会长出推理文本"。
2. 它给出了一条可以直接搬进论文的因果：**一句通用提示词就能把输出从"答案"变成"推理链"**——这正是"输出长度"这个因变量被制造出来的机制。
3. 它的"两阶段 + 固定答案引导句"与你 `run_experiment.py` 里"单独一行输出答案 + 用正则抽 `答案：<数值>`"在工程上同构，方法节可以一句话带过。
4. 局限可共用：Zero-shot-CoT 弱于 Few-shot-CoT、依赖指令微调——写"模型依赖"局限时两条一起引。

---

### [3] GSM-Symbolic（Apple, 2024）

**做了什么**：用符号模板从 GSM8K 生成大量可控变体（每题约 50 个实例），在 **25 个 SOTA 模型**上评测鲁棒性；新增 GSM-NoOp：往题里插入"看似需要、实际无关"的子句。

**关键发现**：
- 同一题的不同实例，性能方差很大——**单次评测不可靠**；
- 只换数字就掉点，换人名影响很小；
- **子句数（clause）越多，性能显著下降**；
- GSM-NoOp 的无关于句导致最高 **65%** 的性能下降。

**对本课题的用处**（这是你 P0-3 最好的对照物）：
1. 它是"无关信息有害"的强证据，而你在 P0-3 里做了 56–349 字的中性背景填充，结果是**225/225 全对、回声 0、边际成本 c=−0.075≈0**。
2. 这正好说明两种"无关"完全不同：GSM-NoOp 的子句**诱导模型多做一次运算**（改变了 R-DAG），而你的填充是**纯叙述、不进推理链**。论文里把这句话写清楚，你的"长度混杂可忽略"结论就从"没测出效应"升级为"机制上可以解释为什么没有效应"。
3. 它还支持你用"同一题多做几次取均值"的理由（实例方差大）。

---

### [4] Critical Thinking: Which Kinds of Complexity Govern Optimal Reasoning Length?（Lee, Rush, Vafa; IJCNLP-AACL 2025）

**做了什么**：用 **DFA（确定性有限自动机）** 形式化任务复杂度，区分两个维度：
- **run length**：解出问题最少需要的串行状态转移数（≈ 深度）；
- **state-space size**：决策结构的规模（≈ 分支/广度）。
结论：模型存在一个 **critical length（临界思考长度）**，准确率在其附近最高；并且用临界长度做拒绝采样能稳定提升准确率。

**关键结论（与你相关）**：
- **run length 越长，critical length 越长**（正相关）；
- **state-space size 与 critical length 几乎无关**；
- 临界长度因任务、因模型而异。

**对本课题的用处（必须在论文里正面处理）**：
1. 表面冲突：它说"状态空间（≈广度）不影响最优长度"，你的数据说"广度比深度更贵（b₂=0.89 > b₁=0.53）"。
2. 口径差异（写进"相关工作"与"讨论"）：
   - 它测的是**达到最高准确率所需的长度**（一个最优预算的概念），你测的是**模型实际生成的 token**；
   - 它的 state-space size 是 DFA 的状态数（结构性、与长度无关），你的 B 是**并列子问题的个数**，两者共享"分支"直觉但不等价；
   - 它控制的是"任务最优"这一侧，你控制的是"模型行为"这一侧，两者不矛盾——**模型可能对宽度过度反应（写得多）但准确率并不因此提高**，这恰好是"效率浪费"的另一种表述。
3. 它给了你一个理论支点：既然存在"最优长度"且由深度决定，那么"实际长度 − 最优长度"就是可被优化的冗余，你的 R(q) 正好是这个缺口的一部分。

---

### [5] The Reasoning Tax（Lenovo, 2026, arXiv 2608.26235）

**做了什么**：提出 **TES（Token Economy Score）**——推理模型相对非推理基线的"准确率增益 ÷ 生成 token 倍数"，一个边际指标；在 **151 个 model-benchmark 运行 × 7 个基准** 上做基准级分析。另定义 **RCS**（推理成本占总成本的比例）与 **DCM**（部署成本倍数）。

**关键结论**：
- **任务结构比名义难度更能预测推理效率**：串行推理链任务（AIME 2025、LiveCodeBench）TES 高，知识回忆任务（MMLU-Pro）TES 低，**尽管后者名义上更难**；
- 提高 reasoning effort 后，同一模型族内 TES 递减，甚至出现负收益；
- 内部思考 token 常常主导推理成本（RCS 高）。

**对本课题的用处**：
1. **最强的"同向"文献**：它用"结构"解释效率，你用 D×B 解释 token，结论方向一致。
2. **最容易被问的差异**：它是基准级、跨模型的分析；你是题目级、单模型的受控实验。论文里要写"我们把'结构'从基准粒度下沉到了题目粒度，并给出了可乘幂律"。
3. 它的 TES **递减/负收益**可以解释你数据里"(5,3) 每步成本反而更低"的现象——深度到顶后，边际推理收益下降。

---

### [6] CARD: Complexity-Aware Recursive Decomposition（SWJTU, ACM EILM 2025 / arXiv 2601.04210）

> ⚠️ 注意：`13_项目关键信息.txt` 里把 [6] 写成 "CARD: A Benchmark for Efficient Tool-Augmented Reasoning"，但 DOI `10.1145/3788731.3788750` 实际指向的是 **"Complexity Aware Recursive Decomposition for Math Reasoning"**（ACM EILM 2025，西南交大 Kaleem Ullah Qasim 等）。arXiv 上的同名工作是 2601.04210 "Complexity Agnostic Recursive Decomposition of Thoughts"。**引用前请确认你要引的是哪一篇**；本目录收的是 DOI 指向的那一篇（arXiv 全文）。

**做了什么**：
- **MRCE**（Multi-dimensional Reasoning Complexity Estimator）：Qwen3-0.6B + LoRA，从题干里预测 **30 个细粒度特征**（运算结构、推理深度、语义难度、失败概率），压成一个复杂度分 ρ∈[0,10]，权重 `[steps .30, trap .25, difficulty .25, f_7B .20]`；
- **两阶段自适应分解**：ρ<3.0 直接答；否则先按 `estimated_steps` 分解为 K 步，再按每步的 ρ_i 分配思考预算 `B_i = 1 / ⌈1.5ρ_i⌉ / 10`。

**关键数字**：
- GSM8K：81.4–89.2% 准确率，token 比固定分解基线少 **1.88×–2.40×**；
- MATH-500：75.1–86.8%，少 **1.71×–5.74×**；
- 最简四分位（ρ∈[0.8,2.4]）：**367 token / 94.2%**，而 RDoLT 用 1,978 token / 89.1%（5.39× 效率）；
- 最难四分位：1,897 token / 71.2% vs RDoLT 2,003 token / 68.3%。

**对本课题的用处**：
1. 它是"**结构 → token 预算**"这条链路上唯一已经工程化的公开工作。你的贡献可以精确定位为：**给它一个可解释、可验证的复杂度定价（T≈64.5·D^0.53·B^0.89），代替它那个 0.6B 模型的 30 维黑箱**。
2. 它的"ρ≥3 才分解"其实就是"低复杂度不值得展开"，与你受控库里 N=3 时深/宽几乎无差（+5.0%, p=0.287）互相印证。
3. 审稿人若问"你的结果能用来干什么"，直接指向它：**用 D/B 预测 prompt 该写多长、每步该给多少思考预算**。

---

### [7] s1: Simple test-time scaling（Stanford/AI2/UW, 2025）

**做了什么**：从 59K 样本（16 个来源）按 difficulty/diversity/quality 筛出 **s1K = 1000 题**，SFT 微调 Qwen2.5-32B-Instruct（16×H100，26 分钟）；提出 **budget forcing**——超过预算就强制插入 end-of-thinking，想更长就抑制结束符并追加 "Wait"。

**关键数字**：
- s1-32B 在竞赛数学上超 o1-preview 最多 **27%**，AIME24 **50% → 57%**；
- 消融：随机选/只选最长/只选多样，AIME24 掉约 30%。

**对本课题的用处**：主要放"讨论/未来工作"——你的 R(q) 给出"该给多长"的预测，budget forcing 提供"怎么强制执行"的手段，两者可以组合成"结构感知的 token 预算控制"。

---

## 3. 论文里怎么引（建议映射）

| 论文位置 | 引用 | 论点 |
|---|---|---|
| 引言·研究动机 | [2][2b][7] | 推理被显式写出来后，token 成为主要成本；模型族普遍按"多想"来提升 |
| 方法·prompt 设计 | [2b] | "请一步一步推理 + 固定答案引导句" = Zero-shot-CoT 的标准两阶段形态 |
| 引言·对标 | [5][6] | 已有工作证明"结构/复杂度预测效率"，但粒度粗（基准级）或黑箱（30 维特征） |
| 第一节·数据来源 | [1] | 真实题来自 GSM8K；步数口径一致 |
| 第一节·无关信息设计 | [3] | 无关信息通常有害 → 我们证明"中性填充"无害，机制是它不进入推理链 |
| 第一节·讨论/审稿人防御 | [4] | 状态空间与最优长度无关 ≠ 宽度不影响实际消耗；口径差异 |
| 第二节·机制 | [4][6] | 最优预算存在；按结构分配预算可行 |
| 讨论·未来工作 | [7] | budget forcing + 结构预测 = 闭环 |

---

## 4. 还缺的文献（建议补，可选）

按你论文可能被问到的角度，目前 7 篇覆盖了"题库/CoT/鲁棒性/复杂度理论/成本指标/自适应分解/预算控制"，但仍缺：

1. **"prompt 长度影响输出" 的直接证据**——你 P0-3 的 c=−0.075 需要一个对照。可搜索 "prompt length effect on LLM output length" 一类工作（ACL/EMNLP 近两年有若干）。
2. **DAG / 图结构复杂度度量**——你用了 R-DAG，最好引一篇"用依赖图刻画题目结构"的工作（如 math word problem 的 equation/DAG 解析）。
3. **cost-aware / budget-aware prompting**——[6][7] 之外还有 Liu et al. 的 "cost-of-pass"、以及各类 token budget 调度工作。
4. **测试时缩放（test-time scaling）综述**——如果讨论章要展开。

需要我按这几条去检索并补下载，说一声即可。

---

## 5. 备注

- `*.txt` 由 `ar5iv.labs.arxiv.org` 的 HTML 转出，数学公式会变成 `𝐩q∈ℝ30` 这类带 Unicode 的串；**引用数字请回 PDF 核对**。
- [6] 的 ACM 正式版在付费墙后（DOI 10.1145/3788731.3788750），本目录收的是 arXiv 2601.04210 全文；引用页码时注意两者可能不同。
- [5] 是 2026 年的预印本（LNCS 排版），未见正式会议信息，引用时写 arXiv 编号更稳妥。
