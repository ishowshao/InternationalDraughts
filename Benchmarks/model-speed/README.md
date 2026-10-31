# P1/P2 评估查表成本

对搜索校准工具的1200个普通子局面，各模型调用720万次；分6轮交替运行先后顺序，预热后测量，累加校验值防止结果未使用。只测评估函数，不含模型加载、走法生成、排序、缓存或完整搜索。

结果 `../model-speed-results.json`：P1 0.2414秒、P2 0.4360秒，约1.806倍；这是短微基准，会受缓存/机器负载影响，不代表搜索或棋力同倍数提升。

P1为209952个Int16参数，419904字节；P2为2834352个Int16参数，5668704字节。P1在独立静态标签验证中的RMSE为16.9538；P2为13.0040。选择较小模型是在评估精度与查表成本之间作实战实验，不是声称小模型精度更高。

重现：
```sh
swiftc -O Benchmarks/experiments/phase/PhasePatternEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift Benchmarks/model-speed/main.swift -o build/model-speed
# 模型资源的复制可由Benchmarks/run.sh --verify-only完成
build/model-speed build/search-calibration-positions.txt
```

测试期间不要同时运行比赛/训练/编译/模拟器。当前两模型代码位置以仓库实际状态为准；归档模型在experiments目录。
