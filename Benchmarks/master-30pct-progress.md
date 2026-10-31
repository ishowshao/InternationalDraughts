# 大师对 Scan 3.1 得分率 30%+ 优化记录

目标尚未完成。沿用双方单线程、每步 300 ms；Scan 关闭开局库和残局库，原版提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`，缓存 `tt-size=24`。不能通过增加大师时间或降低 Scan 强度达到目标。得分率为胜 1、和 0.5 的总分除以盘数。

既有证据：原大师 20 盘 2 胜 3 和 15 负（17.5%）；学习王棋候选 1 胜 3 和 16 负（12.5%），直接对旧大师 3 胜 9 和 0 负。详见 `master-v2-report.md`。

## 实验 W1：扩大普通子棋形

- 当前代码在原搜索和学习王棋评估上，增加 `WidePatternEvaluation.swift` 与 `WidePatterns.bin`，仅替换无王局面评分；旧普通子模型继续为王棋模型提供特征。
- 24 个 5×4 区域，1,417,176 参数。2,000,000 请求采样，去重 1,983,709；按整盘留出 202,564 个验证局面。RMSE=21.3653（普通子100），迭代180次达到预设上限；不是与旧模型在同一验证集上的比较，不能直接据此宣称提升。
- 模型 SHA256 `642070abfd28b977ac64ece46ea871569ccec13b8658472d0f36f6cdc17648c6`；32个独立 Python 投影固定样本与 Swift 完全一致，颜色反对称通过；原有规则差分、参考搜索、等价旧棋形检查全部通过（`build/master-wide-verify.log`）。
- 已启动固定开局0–9、交换颜色的20盘开发对照。日志 `results-master-wide-vs-scan.jsonl`，冻结哈希与条件 `metadata-master-wide.json`。执行会话80327；应先检查该会话是否仍在运行，不能因日志暂时不增长而重复启动。
- 对局期间不训练、不编译、不跑模拟器，避免CPU竞争。全部完成后使用 `summarize_scan.py` 复核特殊残局，不丢弃失败或未决对局。

后续：根据实战结果决定保留或调整；开发集达到目标后，用未参与优化的开局至少20盘确认。最终模型还需通过 App Release 单元/UI 验证。未发布、未提交。目标仍 active。

运行中检查：W1 已完成 11 盘，复核 {'draw': 1, 'loss': 9, 'win': 1}，得分率 13.64%。原进程仍运行；这不是最终结果。

W1 完成20盘：1胜2和17负，得分率10%。不采用扩大模型；模型与源码保存于 `experiments/wide/`，原始对局和汇总保留。

## 实验 K1：王棋置换表评分

恢复原普通子模型，保留此前王棋学习模型。单独允许王棋位置复用置换表评分，但若本次子树搜索遇到路径重复则不保存评分；遇到当前路径重复仍立即返回和棋分。其他搜索参数、缓存容量与预算不变。此策略不能完全消除不同路径上的重复依赖风险，需规则和参考搜索检查及实战验证；不是残局精确解。

K1 已通过完整 CLI 检查（`build/master-kingtt-verify.log`），20盘对照正在会话83653运行；日志 `results-master-kingtt-vs-scan.jsonl`，冻结配置 `metadata-master-kingtt.json`。先轮询该会话，期间不运行其他重任务。W1 的 Swift/资源暂仍在 App 目录与基准编译列表，但不参与 StrongAI 评分，最终采纳方案时应清理无用打包资源。

K1 完成20盘：2胜1和16负1未决（达到240半步且特殊残局复核后仍未决），保守得分率12.5%，未达到目标。撤回王棋缓存评分；源码保存在 `experiments/kingtt/StrongAI.swift.snapshot`。

## 实验 N1：带复核的空步剪枝

基于最初王棋学习候选，未叠加 W1 或 K1。仅无王、双方至少5个子、双方无强制吃子、非主变窗口、深度至少4且静态分超过边界200单位时进行空步界限探测；探测通过后对真实行棋方再做缩减深度复核。不是合法走法，也不作为根节点返回值。不用于稀疏残局。先检查后实战。

N1 已通过完整 CLI 校验（`build/master-null-verify.log`），20盘对照正在会话57802运行，日志 `results-master-null-vs-scan.jsonl`，冻结配置 `metadata-master-null.json`。继续前先轮询该会话；勿在对局期间训练、编译或运行模拟器。目标尚未达到。

N1 完成20盘：{'loss': 15, 'draw': 4, 'win': 1}，得分率15.0%。未达目标，撤回空步剪枝以隔离后续训练实验；源码保存在 `experiments/null/StrongAI.swift.snapshot`。

## 实验 P1：分阶段普通子棋形

复用W1的198万去重局面，4×4棋形的两个阶段头（8、40子插值），209952个参数、419904字节。同一202564局面验证集RMSE：旧模型26.2125，新模型16.9538。训练元数据与独立投影样本在 `training/phase/`；Swift推理和完整CLI校验通过（`build/master-phase-verify.log`）。

当前仅应用P1普通子模型，原搜索策略（无N1空步、无K1王棋缓存评分），保留先前王棋学习模型的原特征。W1文件已移出App目录，留在 `experiments/wide/`，CLI仍编译其用于验证历史投影。

P1 的20盘Scan开发对照正在会话24444运行。日志 `results-master-phase-vs-scan.jsonl`，冻结配置 `metadata-master-phase.json`。先轮询该会话，不要重复启动，不要在比赛期间执行训练/编译/模拟器。目标仍未达成；如开发组超过30%，需另一批未参与优化的开局复测及App最终验证。

P1 完成20盘：{'loss': 14, 'draw': 2, 'win': 4}，得分率25.0%，尚未达标。作为当前开发对照保留，源码与模型快照在 `experiments/phase/`。下一项P2结合两阶段与5×4区域，训练使用同一数据/划分，不混入比赛棋谱。

## 实验 P2：分阶段5×4棋形

训练完成，同一验证集RMSE13.0040（P1为16.9538，原模型26.2125）；模型2834352参数/5668704字节，SHA256 `0ed5bf77cda732ab06e2135df4adfecbf8fa2119ecb7e95100b3e667126e9109`。完整CLI检查和32个独立投影通过（`build/master-phasewide-verify.log`）。当前StrongAI仅把P1普通子评估换为P2；原搜索与王棋评估不变。

P2对Scan的20盘开发对照正在会话39855运行；日志 `results-master-phasewide-vs-scan.jsonl`，冻结配置 `metadata-master-phasewide.json`。下一步先轮询该会话，勿重复启动；比赛期间不训练、不编译、不跑模拟器。P1最终25%是当前最佳开发结果；目标30%+尚未完成。达到后仍需独立开局复测与最终App验证。App中P1旧候选资源暂保留用于CLI校验，最终采纳时清理无用打包资源。

P2 完成20盘：3胜4和13负，25%。与P1得分持平，未达到目标；快照在 `experiments/phasewide/`。预先登记的最终独立开局为 `master-holdout-plan.json` 中1000–1019号，共40盘，尚未运行。

下一项P3：以P1较小棋形为先验，训练5×4棋形对剩余误差的修正，并将先验精确折入同一组5×4权重。意图是在稀少/未见的大棋形上保留小棋形知识，避免从零拟合大表。运行时结构/搜索不变，只改拟合约束。

## P3运行状态

残差训练完成，验证RMSE10.2686，先验精确嵌入的全局数值检查与Swift独立投影/完整CLI检查通过（`build/master-residualwide-verify.log`）。App继续使用同一个PhaseWidePatternEvaluation实现，仅 `PhaseWidePatterns.bin` 换为P3融合权重，SHA256 `32dd684d86a676a6e52cfc100f6d073090ff36c6bd3fcf71f4658aee720c12d6`；其余搜索和王棋模型未改变。

当前20盘开发对照正在会话54452运行，日志 `results-master-residualwide-vs-scan.jsonl`，冻结配置 `metadata-master-residualwide.json`。下一步先轮询会话，不重复启动，不在对局期间训练、编译或跑模拟器。P1/P2最佳开发得分仍25%，目标未完成；独立40盘计划尚未使用。

P3完成20盘：3胜3和14负，22.5%。RMSE最低但实战未优于P1/P2，暂不采用；完整快照在 `experiments/residualwide/`。

下一项N2：恢复P2模型（SHA256 `0ed5bf77cda732ab06e2135df4adfecbf8fa2119ecb7e95100b3e667126e9109`），叠加N1中已验证能增加深度的带复核空步剪枝。检验更准确的模型是否能让选择性搜索产生实际收益，其他搜索/王棋策略不变。

N2 已通过现有CLI检查（`build/master-phase-null-verify.log`），20盘开发对照正在会话43016运行；日志 `results-master-phase-null-vs-scan.jsonl`，冻结配置 `metadata-master-phase-null.json`。下一步先轮询，不重复启动，不在对局期间运行其他重任务。注意：现有独立Minimax检查是2–3层稀疏局面，不直接覆盖空步剪枝触发条件；最终验证和报告不可夸大此检查的覆盖范围。当前最佳开发得分25%，目标尚未完成，40盘独立开局仍未使用。

N2开发组完成：4胜3和13负，27.5%，为当前最佳。决定在看到任何独立组结果前冻结并验证这版，而不是继续针对20盘调参。最终标准：独立40盘与开发+独立合计60盘的得分率均 >30%；否则仍未完成目标。

## 最终候选验证与当前任务

- 保留N2的P2权重和空步参数；仅增加nullProbes/nullCutoffs诊断计数、Scan info日志，以及清理App中未使用的P1资源。CLI历史模型仍从experiments目录编译校验。
- 完整CLI验证通过 `build/master-final-verify.log`；三个冷启动选招0.300057292/0.300106042/0.300100792秒、均完成深度10。
- Release App验证16单元+1中英文大师落子UI全部通过；日志 `build/master-goal-xcode-tests.log`，结果包 `build/MasterGoal-Tests.xcresult`。新增测试确认真实触发空步探测、王棋局面禁用；独立Minimax检查仍只覆盖2–3层稀疏局面，不声称证明选择性剪枝总是精确。
- 当前40盘独立组（预登记开局1000–1019、各双方颜色、6个随机半步）正在会话94633运行。日志 `results-master-final-holdout.jsonl`，冻结指纹 `metadata-master-final-holdout.json`。**继续前先轮询94633，不重复启动，比赛期间不训练/编译/跑模拟器。**
- 未修改搜索/权重后再冻结；比赛过程中只允许文档整理等轻量操作。40盘完成后总结复核，验证独立与合计都>30%；检查40个唯一颜色开局、冻结源/模型/二进制哈希、原Scan/原205KiB模型未变，更新完整最终报告与README。未达标则保留全部结果继续优化，不可宣布完成。独立开局一旦看到结果不能再当盲测复用。
- 如果达标，最终还需清理未执行的calibration工具（仅草稿，无校准结果）、文档一致性、git diff --check，验证App大师调用实际StrongAI默认300ms/32层；无发布/提交授权。

## N2独立验证最终结果与后续N3

N2的40盘独立组已完整结束：6胜9和25负，26.25%；与20盘开发组合计10胜12和38负，26.67%。目标明确未达到。40个开局/颜色组合、冻结哈希、App/基准模型一致性已核对。完整报告 `master-n2-validation-report.md`（`master-30pct-report.md`目前也是这次未通过报告）；`summary-master-goal.json` 的bothTargetsPassed为false。1000–1019开局已被观察，后续不能再当新的盲测。

负局阶段诊断：25盘负局中24盘，Scan首次给出+1.00评分时棋盘仍无王；这是引擎评分线索，不是证明当时必败。明细 `build/holdout-loss-stages.json`。

已完成1200个生成游戏的独立取样搜索校准：2/6层和3/7层，1199个非终局量级样本。97.5分位加100并向上整百得到余量1600/1500。详情与来源限制见 `calibration/README.md`、`calibration/metadata.json`；原始输出 `build/search-calibration-scores.txt`、`build/search-calibration-3-7.txt`。校准已完成，无运行中的采样作业。

N3当前代码：保留P2模型与N2空步，在6/7层普通子非主变节点加入校准界限探测。探测子树禁用空步和再次概率剪枝；其他路径维持N2行为。新增probCutProbes/probCutCutoffs诊断字段。CLI检查已通过 `build/master-probcut-verify.log`。**N2的16+1 App测试不能作为N3的最终App验证**。N2完整源快照在 `experiments/phase-null-final/StrongAI.swift.snapshot`，原二进制在 `build/master-n2-final/ai-benchmark`。

当前N3的20盘开发对照正在会话24495运行；日志 `results-master-probcut-vs-scan.jsonl`，冻结元数据 `metadata-master-probcut.json`。**下一步先轮询24495，不重复启动，比赛期间不训练/编译/跑模拟器**。完成后复核结果并确认概率剪枝实际触发。如果改进足够，必须重新冻结、跑App验证，并预先登记一批未用过的新独立开局（例如2000–2019）；不能用失败的N2独立组充当新验证。目标保持active，未完成、未发布。

## N3结果与N4局内缓存

N3完整20盘：3胜3和14负，22.5%，未采用。日志/汇总 `results-master-probcut-vs-scan.jsonl`、`summary-master-probcut-vs-scan.json`；快照在 `experiments/probcut/`，包含撤回Session时所需的Engine/ViewController/测试/main旧版（Engine和ViewController在N4前均与HEAD相同）。

当前N4基于N2，不含ProbCut逻辑（Result里的probCut诊断字段仅保留为0以兼容日志）。保持P2模型、带复核空步，新增StrongAI.Session：同一局保留TT与衰减历史，TT由65536扩大到262144；仅普通子局面复用分数，王棋仍只利用排序。每次选招重设deadline、节点计数、ancestors、killers；generation跨步递增。Session的NSLock串行化访问；Search惰性创建，首次分配仍计入选招预算。

App接入已完成：Engine.chooseAIMove新增默认nil的masterSession参数；ViewController按局持有Session，resetBoard置nil，异步闭包捕获旧会话并继续受aiGeneration隔离。基准每个颜色开局创建独立Session，实际调用同一接口，不跨局共享。reusedScores统计确实从上一轮搜索取回的分数，排除本轮内部迭代加深命中。

CLI全部验证通过 `build/master-session-verify.log`，包含重复调用产生跨步命中、新Session不继承、终局不返回旧走法。Release App验证17单元+2UI全部通过：`build/master-session-xcode-tests.log`、`build/MasterSession-Tests.xcresult`，UI覆盖中英文落子以及重开局后棋盘不受旧回复污染。无需在代码未变时重复测试。

**当前N4的20盘开发对照正在会话14308运行**。原始日志 `results-master-session-vs-scan.jsonl`，冻结指纹 `metadata-master-session.json`。下一步先轮询14308，不重复启动；比赛期间不训练/编译/跑模拟器。应检查reusedScores在真实游戏中确实为正。当前最好已独立验证的N2只有26.25%，目标仍未完成；新方案若有效，需预登记未用过的独立开局（2000–2019尚未用过）复测。不要复用1000–1019当盲测。

## N4结果与N5等价提速

N4完整20盘为2胜7和11负，27.5%，未达到目标。汇总 `summary-master-session-vs-scan.json`；基准源快照 `experiments/session/StrongAI.swift.snapshot` 与 `main.swift.snapshot`。实际对局观察到跨步分数缓存命中。

N5保留N4搜索和模型，仅优化叶节点的走法生成（只生成吃子，无吃子用位棋盘检测可动性）、原地排序，以及48字节的精确棋盘键TT条目。CLI检查通过 `build/master-leaf-verify.log`，包括6500局面的吃子集合和可动性对照。

当前正在进行固定深度与会话等价/速度测试，会话96905，结果目标 `leaf-equivalence-results.json`，工具 `equivalence/main.swift`；旧引擎由N4快照重命名生成 `build/LeafBaselineAI.swift`。下一步先检查该进程，若结果等价且提速，再做Release App验证和20盘开发比赛。不要在计时等价测试或比赛期间运行编译/模拟器等重任务。N4 App验证不能替代N5验证。

N5等价测试完成：1200局面/20,658,910节点完全一致，速度比1.692；96次Session决策走法/节点/命中一致，速度比1.615。详见 `equivalence/README.md`。Release App 17单元+2UI通过，`build/MasterLeaf-Tests.xcresult`。

N5的20盘开发对照已启动，会话73923；`results-master-leaf-vs-scan.jsonl`、`metadata-master-leaf.json`。未改变双方300ms预算。比赛期间不做重计算，完成后先汇总再决定下一轮。2000–2019独立开局仍未使用。目标未完成。

N5开发组完整20盘：4胜3和13负，27.5%，与最佳持平；实际大师节点吞吐3.708M/s，非强制深度中位11，最大300.200ms。所有冻结哈希复核一致。结果 `summary-master-leaf-vs-scan.json`，源快照 `experiments/leaf/`。

决定冻结N5并进行新的独立验证，避免继续自适应开发组：已先登记 `master-leaf-holdout-plan.json`，2000–2019号开局、双方颜色、40盘；门槛仍为独立40与开发+独立60都>30%。`metadata-master-leaf-holdout.json` 含冻结哈希及计划指纹。

**当前独立40盘运行会话59535**，日志 `results-master-leaf-holdout.jsonl`、`build/master-leaf-holdout.log`。下一步先轮询，不重复启动；比赛期间不训练、编译或跑模拟器，不改引擎/模型/基准源。N5已有CLI、1200+96等价检查、17单元+2UI Release验证。目标仍active，不宣布达标。独立组一旦查看结果以后不能再当盲测使用。若通过，更新最终报告、README、资源/代码/二进制指纹复核；如果未通过，保留结果继续研究，不用追加对局凑过线。

N5独立40盘已结束：6胜7和27负，23.75%；与开发组合计10胜10和40负，25%，未达标。全部40个唯一开局颜色与冻结哈希复核通过。完整证据 `master-n5-validation-report.md`，汇总 `summary-master-leaf-validation.json`。2000–2019已使用，之后不能再当盲测。

当前开始N6：保留N5模型/Session/紧凑TT/空步，迭代深度>=3使用上一完整层评分±400的窗口；fail-low/high时半径乘4，在同一深度重算，超时仅保留上一完整层。最大窗口自动覆盖所有合法分数。加入score与aspirationFailLow/High诊断，useAspiration参数仅供对照测试，App默认开启。窗口选择参考此前校准6/7层的1199非终局样本，绝对差中位173、90分位475，86.24%在400内；不是完美搜索或强度保证。

N6 CLI验证已通过 `build/master-aspiration-verify.log`。正在编译额外正确性/速度工具 `Benchmarks/aspiration/main.swift` 会话17055，编译成功后运行 `build/aspiration-check build/search-calibration-positions.txt > Benchmarks/aspiration-results.json`。该工具在深度4（子搜索不触发null/LMR）比较窄窗与完整窗评分，并要求覆盖两种扩窗；深度6统计选择性搜索的分数差和节点/耗时，不声称应完全等价。N6还未比赛、未跑App验证。下一步先轮询编译进程；无比赛运行。

N6追加检查中发现生产配置4层有1/1200评分不同，原因隔离为更深缓存分数复用改变实际视野；同深度缓存诊断副本1200评分全部一致，24个独立无缓存Minimax参考也一致，并覆盖293次fail-high/236次fail-low。实际配置6层节点减少3.19%，约1.032倍提速，15/1200评分不同；没有声称深层等价。工具与详解 `aspiration/README.md`，两份结果 `aspiration-results.json`、`aspiration-strict-results.json`。

当前N6正在Release App验证，会话99091，结果 `build/MasterAspiration-Tests.xcresult`。通过后再冻结20盘开发对照，不与模拟器测试同时跑比赛。下一批独立开局可用3000–3019，尚未使用；2000–2019已用于失败N5，1000–1019用于失败N2。目标仍未完成。

N6 Release App 17单元+2UI已通过，`build/MasterAspiration-Tests.xcresult`。**当前20盘开发对照正在会话51614运行**，`results-master-aspiration-vs-scan.jsonl`、`metadata-master-aspiration.json`；源快照在 `experiments/aspiration/`。下一步先轮询，不重复启动，比赛期间不编译/训练/跑模拟器。完成后汇总、核验冻结哈希、确认扩窗诊断实际触发。若候选有效，必须用尚未观察的3000–3019新独立组验证。目标仍未完成，无提交或发布。

N6开发组完整结束：4胜5和11负，32.5%，首次开发组超过30%。冻结哈希全部核验一致；实际大师吞吐3.708M/s、非强制深度中位11、最长300.172ms。

在读取任何新独立结果前已登记 `master-aspiration-holdout-plan.json`：3000–3019号开局、双方颜色、40盘，门槛仍为独立40与开发+独立60都>30%。冻结指纹 `metadata-master-aspiration-holdout.json`。**当前独立赛会话83473**，日志 `results-master-aspiration-holdout.jsonl`、`build/master-aspiration-holdout.log`。下一步先轮询，不重复启动；期间不训练、编译、跑模拟器，不改引擎/模型/基准。N6的17+2 App验证已通过无需重跑。

完成后：汇总特殊残局、核验40个唯一开局/颜色、冻结文件哈希及App/基准/源码模型一致，统计门槛。若达标再更新最终报告/README与实际算法说明并检查diff；若未达标保存全记录继续，不追加比赛凑过线。不要把开发32.5%直接宣称目标完成。3000–3019一旦被观察，不能再当新盲测。无发布或提交授权。

N6独立40盘完整结果：3胜9和27负1未决，保守18.75%；开发+独立60盘7胜14和38负1未决，23.33%。未达标。冻结哈希、App/源码/基准模型一致性、唯一40颜色开局已核验；报告 `master-n6-validation-report.md`、汇总 `summary-master-aspiration-validation.json`。已生成 `master-30pct-report.md` 与 `summary-master-goal.json` 为此次失败验收，不能声称目标完成。3000–3019已用过，后续新独立组需换编号。

当前N7：仅将普通子模型由P2换为P1（此前P1与P2开发组都25%，但P1未与当前搜索组合测试）。P1为16个4×4棋形、两阶段、209952个Int16参数419904字节；P2为24个5×4棋形、两阶段、5668704字节。保留N6搜索所有设置与预算。`PhasePatternEvaluation.swift`、`PhasePatterns.bin`从experiments/phase复制回App；run.sh改为编译App这份，避免重复定义。P2目前仍留App供原测试/对照，若最终采用P1需清理未使用App大模型并重做必要资源验证。

N7新增App测试验证P1模型黄金值及StrongAI.Position.evaluation实际路由；已有P2测试暂保留，预期18单元+2UI。CLI已通过 `build/master-smallphase-verify.log`。评估吞吐工具 `Benchmarks/model-speed/main.swift`，当前执行会话91364，结果目标 `model-speed-results.json`；下一步先确认完成，再跑Release App测试，避免同时进行计时测量。N7尚未比赛。目标active，未发布/提交。

N7模型查表微基准完成：720万次/模型，P1 0.2414s、P2 0.4360s，约1.806倍，详见 `model-speed/README.md`。只代表预热评估函数，不是完整搜索/棋力倍数。

N7 Release App18单元+2UI通过（`build/MasterSmallPhase-Tests.xcresult`）。**当前N7开发20盘会话31961**，`results-master-smallphase-vs-scan.jsonl`、`metadata-master-smallphase.json`；源/运行脚本/单元测试快照在 `experiments/smallphase/`。下一步先轮询，不重复启动，比赛期间不训练/编译/跑模拟器。N7仅将P2换为P1；P2资源暂留App作对照测试，最终采用P1时需清理。

N6全部报告已经生成并标记失败；`master-30pct-report.md`顶端有当前N7进度提示。若N7合适，新的独立组可用4000–4019（尚未观察）；1000、2000、3000各20组均已经用过。目标仍active，未达到30%+，无发布或提交。

N7完整20盘：3胜5和12负，27.5%。实际吞吐3.686M/s、非强制深度中位11，没有把查表微基准1.81倍转化为整体收益，不采用。结果 `summary-master-smallphase-vs-scan.json`；冻结哈希已核验。

当前N8恢复N6（P2＋Session＋N5提速＋空步＋窄窗口），仅新增一层晚序缩减：原reduce条件仍成立，且depth>=6、i>=6（第7招起）、p无王、双方>=5子时缩减2层，其余仍1层；只有改善alpha才以完整深度复查。当前有doubleReductions/doubleResearches诊断。不是早期search-v2中depth/8+i/12最高3层的宽泛条件；该早期混合改动失败记录仍保留。

N7的App P1源码/资源副本已删除（在experiments/phase仍完整保留）；run.sh、原单元测试从N6快照恢复，新增N8触发/合法走法检查。CLI通过 `build/master-lmr-verify.log`。**当前Release App测试会话12294**，使用新DerivedData `build/MasterLMR-DerivedData`，避免旧P1资源残留；结果 `build/MasterLMR-Tests.xcresult`，预期18单元+2UI。下一步先轮询，未比赛；通过后冻结20盘开发组并运行。4000–4019仍未用过，可作后续独立组。

现有浅层Minimax不触发额外缩减，不可声称证明选择性搜索正确；实战诊断确认路径触发并完整记录败局。目标仍active未完成，不发布/提交。

N8 Release18单元+2UI通过，实际新增缩减路径测试通过；新构建App只有原/P2/王棋三个模型，P1资源无残留，各模型哈希与源码一致。**当前N8开发20盘会话65592**，`results-master-lmr-vs-scan.jsonl`、`metadata-master-lmr.json`；冻结源快照 `experiments/lmr/`。下一步先轮询，不重复启动；比赛期间不训练、编译、跑模拟器。完成后汇总并检查doubleReductions/doubleResearches真实触发，核验冻结哈希。目标active未完成；新独立4000–4019仍未使用。

N8完整开发20盘：4胜6和10负，35%，当前最高开发得分；吞吐3.657M/s、非强制深度中位11、最长300.208ms。新增2层缩减共1,166,219次，改善alpha后完整深度复查10,881次。冻结哈希复核一致。

已在新独立结果出现前预登记 `master-lmr-holdout-plan.json`：4000–4019号开局，每组双方颜色，共40盘；要求独立40和合计60都>30%。冻结指纹 `metadata-master-lmr-holdout.json`。**当前N8独立赛会话25575**，`results-master-lmr-holdout.jsonl`、`build/master-lmr-holdout.log`。下一步先轮询，不重复启动；期间不训练、编译、跑模拟器、不改引擎/模型/基准。N8已有Release18单元+2UI，无需重跑。

完成后核验唯一40组、冻结哈希与App/基准/源码模型，汇总特殊残局及门槛。若通过更新最终报告和README并做diff审计；不通过仍需继续，不能用开发35%宣布完成。之前N2/N5/N6独立失败全保留。若N8失败，后续值得研究的是基于独立生成局面使用Scan固定深度搜索标签（当前模型仅静态标签）进行残差蒸馏；此方向目前只有思路，尚无新样本/工具/训练，不可说已经完成。比赛结束前不要进行重采样。Scan原目录protocol.txt确认Hub支持level depth=...及go analyze，score单位为men。现有200万样本本来已经过滤无吃子、无王，不要误以为需修复这项过滤。

## 用户最新指令：本轮40盘结束后停止并汇报

用户明确要求“这次40盘跑完之后停下来汇报”。当前独立赛会话25575仍在运行，刚检查已完成30/40盘。必须让本轮完整结束，然后仅做最终统计、规则/指纹核验及报告，停止后续优化；不要启动新训练、新候选或新比赛。若目标仍未达到，在最终结果核验后按用户要求将goal设为paused，再汇报。若本轮已经满足既定目标且报告完成，可标记complete，但仍不得启动额外工作。不要把旧的“继续研究”计划当作授权越过这条最新指令。


## 最终停止点（用户要求）

N8独立40盘已完整结束：5胜12和23负，27.5%；开发20盘4胜6和10负，35%；合计60盘9胜18和33负，30%。原定条件是独立40与合计60均>30%，因此目标未通过。没有新增比赛、训练或候选。

最终审计：40个唯一开局/颜色组合，双方300ms预算，全部冻结源码/模型/二进制哈希一致；App/源码/基准三个模型哈希相同，无小模型残留。完整报告 `master-30pct-report.md` / `master-n8-validation-report.md`；统计 `summary-master-lmr-validation.json` / `summary-master-goal.json`；棋谱 `results-master-lmr-holdout.jsonl`。工作树保留N8候选，未提交、推送或发布。用户已明确要求本轮40盘后停止，后续优化应保持暂停，直到用户另行指示。
