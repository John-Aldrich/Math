# 问题结构对 AI 数学解题 token 消耗的影响：进阶研究文档

> 适用对象：高中数学建模小组  
> 研究主题：以参考解答 DAG 的“深度/广度”刻画问题结构，分析自然语言表述相对格式化表述如何影响 AI 解题的 token 消耗。  
> 文档目的：整合已有模型、变量定义、可引用文献、进阶模型、验证方案与进一步研究方向，便于直接用于论文写作和后续研究。

---

## 一、项目概述

你们最初使用的题目是高度格式化的表述，例如：

> 甲仓库开始时有 84 个零件。随后该仓库又运来 15 个。最后这个仓库里有多少个零件？

后续改用更贴近自然语言的表述，例如：

> 约翰领养了一只狗。他带狗去美容，这花了100美元。由于他是新客户，美容师给了他30%的折扣。美容费用是多少？

两类题在数学结构上可能等价，但 AI 消耗的 token 明显不同。你们已经用“深度”和“广度”刻画问题结构：

- **深度**：参考解答 DAG 中最长链上的节点数；
- **广度**：参考解答 DAG 中同一层最多节点数；
- **节点**：一次计算；
- **有向边**：起点节点是终点节点那次运算所用数据的来源。

进阶研究的关键问题是：**自然语言表述是否通过改变 DAG 结构影响 token？** 这里需要特别澄清一个关键点：如果两道题数学等价，它们的“参考解答 DAG”可能完全相同，因此直接用参考 DAG 的 \(\Delta D\)、\(\Delta B\) 解释 token 差异会遇到困难。更合理的做法是区分两类 DAG：

1. **参考解答 DAG（R-DAG）**：由数学结构决定，数学等价题目的 R-DAG 应相同或近似相同；
2. **模型生成推理 DAG（G-DAG）**：模型实际输出推理过程所对应的计算依赖图。

自然语言的影响，主要不是改变 R-DAG，而是使 **G-DAG 相对 R-DAG 发生膨胀**：增加指代消解、语义桥接、无关信息排除、格式重建等节点和分支。这样，深度和广度就可以同时定义在 R-DAG 和 G-DAG 上，模型也更有解释力。

---

## 二、核心变量定义

### 2.1 Token 变量

设题目文本为 \(q\)，使用的 prompt 为 \(P\)。

\[
T(q)=P+T_{\text{in}}(q)+R(q)+A(q)+F
\]

其中：

- \(P\)：prompt 本身的固定 token 数，例如“你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。”；
- \(T_{\text{in}}(q)\)：题目文本的输入 token 数；
- \(R(q)\)：模型输出的推理过程 token 数；
- \(A(q)\)：最终答案数值的 token 数；
- \(F\)：格式 token，如“答案：”、换行等。

若比较格式化题 \(f\) 与自然语言题 \(n\)：

\[
\Delta T=T(n)-T(f)
\]

\[
\Delta T_{\text{in}}=T_{\text{in}}(n)-T_{\text{in}}(f)
\]

\[
\Delta R=R(n)-R(f)
\]

通常 \(\Delta T_{\text{in}}>0\)，且 \(\Delta R\) 可能是主要增量。

### 2.2 结构变量：R-DAG 与 G-DAG

对每道题定义：

- \(D_R(q)\)：参考解答 DAG 的深度；
- \(B_R(q)\)：参考解答 DAG 的广度；
- \(D_G(q)\)：模型生成推理 DAG 的深度；
- \(B_G(q)\)：模型生成推理 DAG 的广度。

自然语言影响可定义为“生成 DAG 相对参考 DAG 的膨胀”：

\[
\Delta D_G = D_G(n)-D_R(n)
\]

\[
\Delta B_G = B_G(n)-B_R(n)
\]

如果格式化题与自然语言题的 R-DAG 相同，则：

\[
D_R(n)=D_R(f), \quad B_R(n)=B_R(f)
\]

此时 token 差异不能由 R-DAG 的深度广度解释，而应由 G-DAG 的膨胀、输入长度、语义桥接等解释。

### 2.3 自然语言影响的中介变量

可定义以下辅助变量：

- \(S\)：**信息分散度**，即同一层节点所需信息在文本中是否相邻呈现。可操作为“同一 DAG 层的数据来源在文本中跨句/跨段的数量”；
- \(M\)：**语义桥接步骤数**，例如“30%折扣”需要转换为“支付原价的70%”，记为 1 步；“新客户”触发折扣条件，记为 1 步；
- \(N_{\text{irr}}\)：**无关语义单元数量**，如“领养了一只狗”；
- \(E\)：**有效数学信息 token 数**，包括数字、单位、运算符、目标量；
- \(R_{\text{red}}=T_{\text{in}}-E\)：冗余/叙事 token 数；
- 信息密度 \(D=E/T_{\text{in}}\)；
- 冗余率 \(\rho_R=R_{\text{red}}/T_{\text{in}}\)。

---

## 三、基础模型与进阶模型

### 3.1 基础模型

基础模型可将 token 消耗写为：

\[
T(q)=P+T_{\text{in}}(q)+R(q)+A(q)+F
\]

并将自然语言题相对格式化题的差异分解为：

\[
\Delta T
=
\Delta T_{\text{in}}
+
\Delta R
+
\Delta A
+
\Delta F
\]

其中 \(P\) 在差值中抵消，因为两类题使用同一 prompt。

### 3.2 进阶模型：结构中介模型

建议采用如下结构中介模型：

\[
T(q)=P+T_{\text{in}}(q)+R(q)+A(q)+F
\]

\[
R(q)=r_0+\alpha \Delta D_G+\beta \Delta B_G+\gamma S+\delta M+\theta N_{\text{irr}}+\varepsilon
\]

于是：

\[
T(q)=P+T_{\text{in}}(q)+r_0+\alpha \Delta D_G+\beta \Delta B_G+\gamma S+\delta M+\theta N_{\text{irr}}+A(q)+F+\varepsilon
\]

对配对题目 \(f\) 与 \(n\)：

\[
\Delta T
=
\Delta T_{\text{in}}
+
\alpha \Delta(\Delta D_G)
+
\beta \Delta(\Delta B_G)
+
\gamma \Delta S
+
\delta \Delta M
+
\theta \Delta N_{\text{irr}}
+
\Delta A
+
\Delta F
+
\varepsilon
\]

其中 \(\Delta(\Delta D_G)=\Delta D_G(n)-\Delta D_G(f)\)，即自然语言题相对格式化题的“生成 DAG 深度膨胀差”。

如果 R-DAG 相同，则模型明确表示：自然语言的影响来自输入长度、生成 DAG 膨胀、信息分散、语义桥接和无关信息，而不是来自数学结构本身。

### 3.3 交互项

深度与广度可能不是简单相加。可加入交互项：

\[
R(q)=r_0+\alpha \Delta D_G+\beta \Delta B_G+\eta \Delta D_G \cdot \Delta B_G+\cdots
\]

依据是：推理结构中分支与串行共同决定计算成本，二者同时增大时可能超线性增长。

---

## 四、自然语言影响的机制分解

自然语言题相对格式化题多消耗 token，主要可能来自以下五类机制。每一类都可对应到变量和文献。

### 4.1 表层长度与输入 token 增加

自然语言使用冠词、代词、从句、标点、叙事背景，直接增加 \(T_{\text{in}}\)。这部分最容易测量，但通常不是全部。

### 4.2 指代消解与实体链

“约翰、他、狗、美容师、他”需要跟踪谁指谁。可在 G-DAG 中表现为额外的指代消解节点或分支，增加 \(D_G\) 或 \(B_G\)。

### 4.3 语义桥接

“30%折扣”需要转换为“支付原价的70%”；“新客户”触发折扣条件。这些是 R-DAG 中没有显式节点、但 G-DAG 中需要额外推理的桥接步骤，可计入 \(M\)。

### 4.4 无关信息与噪声

“领养了一只狗”可能与最终计算无关，但模型可能仍需判断其无关性，甚至显式说明“不影响计算”。这可增加 \(N_{\text{irr}}\) 和输出 token。

### 4.5 信息分散与格式重建

格式化题常将同一运算的数据来源放在同一句或紧邻句中；自然语言题可能将相关数据分散在段落各处。模型需要重建这些信息，导致 G-DAG 膨胀。这可计入 \(S\)。

### 4.6 输出格式要求

“最后单独一行输出「答案：<数值>」”会增加固定格式 token \(F\)，并可能带来“格式税”，即格式要求本身影响推理表现和输出长度。

---

## 五、可引用文献与使用方式

下表按“可支撑的论点”组织。正式论文可优先引用有会议背书的文献；预印本或稿件可作为探索性证据，并在文中标注。

| 论点 | 文献 | 可引用的关键内容 | 在你的模型中的用法 | 可靠性提示 |
|---|---|---|---|---|
| CoT/“一步一步推理”显著增加 token | Han et al., 2025, *Token-Budget-Aware LLM Reasoning*, ACL 2025 Findings | CoT 提升性能但“incur significant overhead in token usage”，推理过程“unnecessarily lengthy” | 支撑 \(R(q)\) 是主要增量，prompt 中“逐步推理”会放大 \(R\) | 正式会议论文，可主引 |
| CoT 冗长度可大幅压缩 | Aytes et al., 2025, *Sketch-of-Thought*, EMNLP 2025 | CoT 存在“excessive verbosity in intermediate outputs”；方法可实现最高 84% token 削减 | 反向说明标准 CoT 的冗长空间，支撑限制 \(R\) 的必要性 | 正式会议论文 |
| 简单/结构化题上 CoT 未必划算 | *Trade-Offs Between Traditional LLM and Chain-of-Thought Reasoning for Mathematical Tasks*, IEEE, 2025 | 传统 LLM 可达“higher or equal accuracy, with significantly lower latency and greater token efficiency”；简单题 CoT overhead 可能超过收益 | 支撑“格式化题固定 prompt 占比高、CoT 增量小” | 会议论文，可引 |
| 格式要求本身有成本 | Lee, D’Antoni, Berg-Kirkpatrick, *The Format Tax*, COLM 2026 | “format-requesting instructions alone cause most of the accuracy loss”；结构化输出有“format tax” | 支撑 \(F\) 和“答案：<数值>”格式要求的潜在成本 | COLM 2026，可引但注意年份 |
| 标签化/自然语言表述放大推理 token | *The Activation-Key Model*, EMNLP 2026 稿件 | Seed-2.0-mini 在 labeled queries 上平均 851 tokens，notation-only 仅 352 tokens，约 2.4×；labeled 触发“verbose reasoning chains” | 作为“广度/标签化放大因子”的经验锚点 \(B_{\text{label}}\approx 2.4\) | 稿件/预印本，作探索性证据，不宜唯一依据 |
| 无关信息导致冗余推理步骤 | *Are Language Models Efficient Reasoners? A Perspective from Logic Programming*, NeurIPS 2025 | 含无关公理的数学题中，LLM 准确率下降，且“超过一半的推理步骤是不必要的” | 支撑 \(N_{\text{irr}}\) 和“广度→冗余 token”的因果链；可操作化为无关语义单元 | 正式会议论文，可主引 |
| 深度与 token 的串行链式成本 | *The Critical Path of Reasoning*（预印本） | CoT 是串行的，“cost scales with the length of the chain”；模型为每个推理步骤支付前向传播和中间值 token；GSM8K 算术题并行化余量 \(R=1.44\)，大部分串行 | 支撑 \(D_G\) 对 \(R(q)\) 的线性或近线性效应；说明深度是硬约束 | 预印本，作机制引用 |
| 深度与广度的交互成本 | BPP-Search（预印本/搜索框架论文） | 树高 4、分支因子 3 需 39 次 LLM 查询，分支因子 4 升至 84 次；depth 与 width 共同决定成本 | 支撑交互项 \(\Delta D_G\cdot \Delta B_G\) 的设定 | 预印本，作机制参考 |
| 表达式 DAG 的深度/宽度是表述属性 | 2026 预印本关于 critical-path depth / antichain width | 同一数学函数因解法书写方式不同，执行 DAG 并行化余量 \(R\) 可从 1.0 变到 31.9；深度是“a property of the expression, not the task” | 强支撑“自然语言改变的是表达式/生成 DAG，而非数学任务本身” | 预印本，可作核心概念引用，需标注 |
| DAG 规模影响生成成本 | 学位论文/技术报告关于 DAG 任务 | 含 8 节点 DAG 的 prompt 比 4 节点耗时更长；更大更密图增加任务复杂度和处理时间 | 辅助支撑 DAG 结构参数对成本有影响 | 非顶级会议，作辅助引用 |
| 信息分散/格式重建导致 token 翻倍 | 表示格式研究（技术报告） | 准确率相同时，格式分散或遗漏任务所需信息会导致输出 token 翻倍：净格式约 836 tokens，小块格式约 1,760 tokens | 支撑控制变量 \(S\)（信息分散度） | 技术报告，作辅助引用 |
| 符号化与散文版 token 压缩比 | .ava notation 对比研究 | 同一逻辑内容，散文约 40 tokens，符号约 15 tokens，压缩比约 2.65× | 可作为格式化题与自然语言题输入长度差异的辅助锚点 | 需核实正式来源，作辅助引用 |
| 符号模板生成等价变体 | GSM-Symbolic | 使用符号模板从 GSM8K 生成结构等价、表面形式不同的题目变体 | 支撑配对题目集构建方法 | 可引，用于实验设计 |

**引用策略建议**：主引正式会议论文（Han et al. 2025；Aytes et al. 2025；IEEE Trade-Offs 2025；Logic Programming NeurIPS 2025；Lee et al. COLM 2026）。预印本（Activation-Key、Critical Path、BPP-Search、2026 表达式 DAG 预印本）可作为“机制依据和探索性锚点”，在文中明确标注“预印本/稿件”。这样既有理论支撑，又不会过度依赖未正式发表来源。

---

## 六、验证方案：不需要从零做实验

你们的目标是“引用现有论文中已有的部分而不是自己做实验”。完全不做测量很难判断自然语言对你们具体题目的影响，但可以做**最小配对验证**：不训练模型，不设计新模型，只做测量和统计。这属于“用公开数据验证文献结论”，不是从零做实验。

### 6.1 配对题目集

从 GSM8K 或 SVAMP 中抽取 20–30 道题。每道题构造两个版本：

- **格式化版 \(f\)**：尽量用纯数值、短句、显式运算关系表述；
- **自然语言版 \(n\)**：加入人名、背景、指代、折扣/条件等叙事，但保持数学等价。

可引用 GSM-Symbolic 的符号模板思路作为方法依据。

### 6.2 绘制 DAG

对每道题的两个版本：

1. 绘制参考解答 R-DAG，计算 \(D_R, B_R\)；
2. 用固定模型和固定 prompt 运行，记录输出推理过程；
3. 根据输出绘制 G-DAG，计算 \(D_G, B_G\)；
4. 人工标注 \(S\)（信息分散度）、\(M\)（语义桥接步骤数）、\(N_{\text{irr}}\)（无关语义单元数）。

高中生可操作方式：用纸笔或 draw.io 画 DAG，两人独立标注后讨论一致；G-DAG 可按“每个明确计算/判断/指代消解为一个节点”标注。

### 6.3 记录 token

用同一 prompt 运行两个版本，记录 API 返回的 input tokens 和 output tokens。计算：

\[
T_{\text{total}}=T_{\text{in}}+T_{\text{out}}
\]

\[
\Delta T=T_{\text{total}}(n)-T_{\text{total}}(f)
\]

\[
\Delta R=R(n)-R(f)
\]

### 6.4 简单统计分析

样本量较小时，不必做复杂中介分析。可做：

- 配对差值 \(\Delta T\) 的均值和标准差；
- \(\Delta T\) 与 \(\Delta T_{\text{in}}\)、\(\Delta D_G\)、\(\Delta B_G\)、\(S\)、\(M\)、\(N_{\text{irr}}\) 的散点图和 Spearman 相关系数；
- 若样本量允许，做简单线性回归：
  \[
  \Delta T = c+\alpha \Delta D_G+\beta \Delta B_G+\gamma \Delta S+\delta \Delta M+\theta \Delta N_{\text{irr}}+\varepsilon
  \]
- 报告 \(R^2\) 和系数符号，不追求因果识别。

### 6.5 与文献锚点对照

将你们测得的 \(\Delta T\) 与文献数据对照：

- Activation-Key 的 851 vs 352（约 2.4×）可作为“标签化/叙事化放大”的参考量级；
- Logic Programming 的“超过一半推理步骤不必要”可作为 \(N_{\text{irr}}\) 效应的方向依据；
- Critical Path 的串行成本机制可解释 \(\Delta D_G\) 的正系数；
- BPP-Search 的非线性成本可解释交互项。

这样论文中可以说：“我们的测量结果与文献中报道的方向/量级一致/不完全一致”，而不是完全依赖自己实验。

---

## 七、混淆变量与控制

自然语言题和格式化题之间，除了 DAG 结构外，还存在其他差异，需要在模型中控制或讨论：

1. **输入长度**：自然语言题 \(T_{\text{in}}\) 更大，需单独控制 \(\Delta T_{\text{in}}\)；
2. **信息分散度 \(S\)**：同一层数据来源是否跨句、跨段；
3. **语义桥接 \(M\)**：折扣、百分比、条件触发等；
4. **无关信息 \(N_{\text{irr}}\)**：背景故事；
5. **格式要求 \(F\)**：答案格式固定，但两类题相同，差值中抵消；
6. **题目数学难度**：配对题目应数学等价，控制难度；
7. **模型和 prompt 固定**：不同模型对自然语言敏感度不同，需固定或作为分组变量；
8. **DAG 标注一致性**：两人独立标注，报告一致性；G-DAG 标注规则要预先定义。

---

## 八、进一步研究方向

1. **区分 R-DAG 与 G-DAG 的系统研究**：比较数学等价题目的 R-DAG 是否真的相同，以及 G-DAG 相对 R-DAG 的节点数、深度、广度膨胀。
2. **广度效应的双向性**：自然语言可能增加并行分支（如多个背景事件），也可能因展开句子而降低某些压缩结构的广度。需要分别估计 \(\Delta B_G\) 的符号。
3. **深度与广度交互项**：检验 \(\Delta D_G\cdot \Delta B_G\) 是否显著，验证 BPP-Search 式非线性成本。
4. **信息分散度 \(S\) 的精细操作化**：定义“同层数据来源跨句距离”“跨段数量”“指代距离”等指标，检验其独立效应。
5. **语义桥接类型分类**：折扣、百分比、单位换算、条件触发、比较关系等，分别估计 \(M\) 的系数。
6. **无关信息类型**：完全无关背景、相关但非必要背景、干扰条件，比较其对 token 和准确率的影响。
7. **Prompt 设计的影响**：比较“逐步推理”与“简要写关键步骤”对 \(R(q)\) 的压缩效果；引用 Han et al. 和 Aytes et al. 作为依据。
8. **格式税研究**：比较“答案：<数值>”与自由文本答案的 token 和准确率差异，引用 Lee et al. COLM 2026。
9. **不同模型的分组比较**：小模型可能更受自然语言噪声影响；大模型可能 G-DAG 更短。可引用 Activation-Key 的单模型数据作为起点。
10. **多语言与多模态扩展**：中文/英文自然语言表述差异；图文题中视觉信息对 DAG 重建的影响。
11. **成本模型扩展到批量场景**：总成本 \(T_{\text{batch}}=NP+\sum T_{\text{in}}+\sum R+\sum A+NF\)，研究固定 prompt 在短题中的占比。
12. **DAG 自动标注方法**：用 LLM 辅助抽取 G-DAG，再人工校验，降低标注成本。

---

## 九、论文写作结构建议

1. **引言**：格式化题 vs 自然语言题的 token 差异现象；研究问题；贡献。
2. **相关工作**：CoT 开销、格式税、无关信息推理低效、DAG 推理成本、符号/自然语言表述差异。
3. **问题定义与变量**：R-DAG、G-DAG、深度、广度、token 变量、中介变量。
4. **模型**：基础 token 分解模型；结构中介模型；交互项。
5. **文献依据**：表格式列出每个参数/函数形式的文献锚点；区分正式论文与预印本。
6. **验证设计**：配对题目、DAG 标注、token 测量、统计分析；说明这是验证而非从零实验。
7. **结果与讨论**：方向是否与文献一致；量级差异；局限性。
8. **进一步研究**：广度双向性、交互项、信息分散度、格式税、多模型。
9. **结论**。
10. **参考文献**。

写作时建议明确一句话：

> “本文将自然语言表述的影响建模为生成推理 DAG 相对参考解答 DAG 的结构膨胀，并以现有文献中的 CoT 开销、格式税、无关信息冗余推理和 DAG 成本机制作为模型设定的先验依据；配对测量仅用于验证文献结论在本研究题目集上的方向一致性，而非重新估计通用参数。”

---

## 十、参考文献清单（按文中出现顺序）

1. Han et al. 2025. *Token-Budget-Aware LLM Reasoning*. ACL 2025 Findings.
2. Aytes et al. 2025. *Sketch-of-Thought: Efficient LLM Reasoning with Adaptive Cognitive-Inspired Sketching*. EMNLP 2025.
3. *Trade-Offs Between Traditional LLM and Chain-of-Thought Reasoning for Mathematical Tasks*. IEEE, 2025.
4. Lee, D’Antoni, Berg-Kirkpatrick. *The Format Tax: Separating the Cost of Requesting Structure from the Cost of Enforcing It*. COLM 2026.
5. *The Activation-Key Model: Why LLMs Fail to Compute from Symbolic Notation and How Domain Vocabulary Gates Mathematical Procedure*. EMNLP 2026 稿件（预印本，引用时标注）。
6. *Are Language Models Efficient Reasoners? A Perspective from Logic Programming*. NeurIPS 2025.
7. *The Critical Path of Reasoning*（预印本，引用时标注）.
8. BPP-Search（预印本/搜索框架论文，引用时标注）.
9. 2026 预印本关于 critical-path depth / antichain width 的工作（引用时标注）.
10. GSM-Symbolic（用于配对题目构建方法）.
11. .ava notation 对比研究（辅助引用，需核实正式来源）.
12. DAG 规模与生成成本相关的学位论文/技术报告（辅助引用）.
13. 表示格式与信息分散导致 token 翻倍的技术报告（辅助引用）.

> 注意：预印本和稿件在正式论文中应标注“预印本”或“稿件”，不宜作为唯一依据。正式会议论文可作为主引；技术报告和学位论文作为辅助引用。

---

## 十一、最小可执行清单

如果时间有限，建议按以下顺序推进：

1. 选定 20 道 GSM8K 题，改写为格式化版；
2. 固定一个模型和你们的 prompt，运行两版，记录 input/output tokens；
3. 对每道题画 R-DAG，计算 \(D_R, B_R\)；
4. 根据输出画 G-DAG，计算 \(D_G, B_G\)，并标注 \(S, M, N_{\text{irr}}\)；
5. 计算 \(\Delta T, \Delta T_{\text{in}}, \Delta R, \Delta D_G, \Delta B_G\)；
6. 做散点图和 Spearman 相关；
7. 用文献锚点解释方向：Activation-Key 的 2.4×、Logic Programming 的冗余步骤、Critical Path 的串行成本、BPP-Search 的交互成本；
8. 在论文中明确“这是验证性测量，不是从零实验；模型参数设定主要引用现有文献”。

这样既满足“引用现有论文中已有的部分”，又能让你们的进阶模型有具体数据支撑，适合高中数学建模的篇幅和可操作性。