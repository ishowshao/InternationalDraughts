# 扩大普通子棋形模型实验

目标：保持双方每步 300 ms 的条件，提升大师对未修改 Scan 3.1 的得分率到 30% 以上，再用独立开局复测。当前尚未达到目标。

模型为本项目的 24 个 5×4 棋形区域，每区 10 个有效格、3^10 个配置，共 1,417,176 个 Int16 参数，2,834,352 字节。旋转棋盘并交换颜色后取反；运行时折叠两份查表贡献。普通子使用新模型，王棋保留上一轮独立评估；后者仍读取原 4×4 普通子模型，因此未覆盖原资源。

训练教师固定为 Scan 提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`。独立训练目录 `build/scan-wide-teacher`，不改比赛用 `build/scan-original`。采样种子 2026103101，请求 2,000,000 个普通子局面，以静态评分监督。采样器为随机探索和吃子搜索，不是完整搜索强度的自我对弈。全局棋盘去重，按生成游戏 ID 留出验证集。岭回归 damping=3，最多 180 次 LSMR 迭代。

```sh
git clone https://github.com/rhalbersma/scan.git build/scan-wide-teacher
git -C build/scan-wide-teacher checkout 7aae17e7b7bfc47744601afb1ee7655e18983ce5
python3 Benchmarks/training/wide/prepare_teacher.py build/scan-wide-teacher
make -C build/scan-wide-teacher/src -j8 CXX=clang++ \
  CXXFLAGS='-pthread -std=c++14 -fno-rtti -O3 -DNDEBUG' LDFLAGS='-pthread -O3'
(cd build/scan-wide-teacher && ./src/scan samples > ../wide-samples.txt)
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 python3 Benchmarks/training/wide/train.py \
  build/wide-samples.txt build/WidePatterns.bin
```

回归误差只衡量教师拟合质量；是否采用模型由实战决定。固定开局 0–9 为开发对照集，后续独立复测不得用来调参。保留全部已完成对局，不挑选有利结果。
