# International Draughts

An iOS implementation of International Draughts (10x10), written with UIKit and Swift. The app supports local play against an AI opponent and nearby two-player matches over MultipeerConnectivity.

## Features

- 10x10 International Draughts board with playable-square coordinates.
- Standard move generation with mandatory captures, maximum-capture selection, multi-jump sequences, flying kings, and promotion.
- Choose White or Black against the AI, with easy, medium, hard, and master difficulty levels. Changing color starts a new game; White moves first.
- Hard uses AdvancedAI (300 ms target budget, up to 12 plies). Master uses the StrongAI bitboard engine: iterative-deepening principal-variation search, forced-reply extensions, capture quiescence, history/killer ordering, verified late-move reductions, fast pattern lookup and capture detection, and locally trained man/king evaluators (300 ms target budget, up to 32 decision plies). Easy and Medium retain the original engine.
- Nearby two-player mode using local peer discovery, without an internet connection.
- Rotated board for the Black player in nearby matches.
- Adaptive layouts for narrow windows, wide screens, and iPhone Duo folds; the board stays square and controls remain scrollable.
- App Store review link and occasional native rating requests after three completed games, regardless of outcome; at most once per version and at least 120 days apart. Counters stay on-device.
- UI tests for core gameplay, layout, and nearby-match automation hooks.

## Requirements

- Xcode 27.1 or newer (iOS 27.1 SDK); deployment still supports iOS 17.6.
- iOS 17.6 or newer.
- A simulator or device capable of running the `InternationalDraughts` scheme.

Nearby matches use local network peer discovery. On real devices, allow the local network permission prompt when creating or joining a room.

## Run

Open the project in Xcode:

```sh
open InternationalDraughts.xcodeproj
```

Select the `InternationalDraughts` scheme, choose a simulator or connected device, then run.

From the command line:

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  build
```

## Test

Compile the app and test targets:

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  build-for-testing
```

Run the standard test suite:

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  test
```

The nearby-match UI tests are designed to run with a host test on one simulator and a joiner test on another simulator at the same time:

- `testNearbyMatchHost`
- `testNearbyMatchJoin`

Those tests use launch arguments (`-mpAutoHost` and `-mpAutoJoin`) to create and join a local MultipeerConnectivity session automatically.

## Project Layout

- `InternationalDraughts/Engine.swift`: rules engine, legal move generation, board updates, and AI routing.
- `InternationalDraughts/StrongAI.swift`: optimized master-mode search; `AdvancedAI.swift` powers Hard.
- `InternationalDraughts/BoardView.swift`: board rendering and tap-to-square mapping.
- `InternationalDraughts/ViewController.swift`: main game UI, AI mode, nearby-match flow, and game state.
- `InternationalDraughts/MultipeerService.swift`: local peer discovery, connection lifecycle, and JSON message transport.
- `InternationalDraughtsUITests/`: UI tests for gameplay and nearby-match flows.

## Notes

The app uses `NSLocalNetworkUsageDescription` and Bonjour service declarations in `Info.plist` for local peer discovery. The Bonjour service type is `_intl-draughts._tcp` / `_intl-draughts._udp`, matching `MultipeerService.serviceType`.

---

# 国际跳棋

这是一个使用 UIKit 和 Swift 编写的 iOS 国际跳棋（10x10）应用。应用支持本地人机对战，也支持通过 MultipeerConnectivity 进行附近双人对战。

## 功能

- 10x10 国际跳棋棋盘，并显示可行棋格的坐标。
- 标准走法生成：强制吃子、最大吃子数优先、连续跳吃、王棋长距离移动和升王。
- 人机对战可选择执白或执黑，支持简单、中等、困难、大师四档难度；切换颜色开始新游戏，白方先行。
- 困难模式使用 AdvancedAI（目标预算 300 毫秒，最多 12 层）。大师模式采用 StrongAI 位棋盘引擎：迭代加深主变搜索、强制应招延伸、吃子静态搜索、历史与杀手走法排序、带复核的迟着缩减、快速棋形查表与吃子起点筛选、本地训练的普通子及王棋评估；目标预算 300 毫秒，最多 32 个决策层。简单和中等保留原引擎。
- 附近双人对战，通过本地设备发现建立连接，无需互联网。
- 附近对战中，执黑玩家看到旋转后的棋盘。
- 支持窄窗口、宽屏和 iPhone Duo 折叠布局；棋盘保持正方形，操作面板可滚动。
- 提供 App Store 评分入口；完成三局后适时请求系统评分，不区分输赢，同一版本最多一次，至少间隔 120 天。计数仅保存在本机。
- 包含核心对局、布局和附近对战自动化钩子的 UI 测试。

## 运行要求

- Xcode 27.1 或更新版本（iOS 27.1 SDK），最低运行系统仍为 iOS 17.6。
- iOS 17.6 或更新版本。
- 可运行 `InternationalDraughts` scheme 的模拟器或真机。

附近对战依赖本地网络设备发现。在真机上创建或加入房间时，需要允许系统弹出的本地网络权限。

## 运行

用 Xcode 打开项目：

```sh
open InternationalDraughts.xcodeproj
```

选择 `InternationalDraughts` scheme，再选择模拟器或连接的真机运行。

也可以从命令行构建：

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  build
```

## 测试

编译应用和测试 target：

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  build-for-testing
```

运行标准测试套件：

```sh
xcodebuild \
  -project InternationalDraughts.xcodeproj \
  -scheme InternationalDraughts \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  test
```

附近对战 UI 测试需要在两个模拟器上同时运行：一个运行房主测试，一个运行加入者测试。

- `testNearbyMatchHost`
- `testNearbyMatchJoin`

这两个测试通过启动参数（`-mpAutoHost` 和 `-mpAutoJoin`）自动创建和加入本地 MultipeerConnectivity 会话。

## 项目结构

- `InternationalDraughts/Engine.swift`：规则引擎、合法走法生成、棋盘更新和 AI 搜索。
- `InternationalDraughts/BoardView.swift`：棋盘绘制和点击坐标映射。
- `InternationalDraughts/ViewController.swift`：主游戏界面、人机模式、附近对战流程和游戏状态。
- `InternationalDraughts/MultipeerService.swift`：本地设备发现、连接生命周期和 JSON 消息传输。
- `InternationalDraughtsUITests/`：对局流程和附近对战流程的 UI 测试。

## 说明

应用在 `Info.plist` 中声明了 `NSLocalNetworkUsageDescription` 和 Bonjour 服务，用于本地设备发现。Bonjour 服务类型是 `_intl-draughts._tcp` / `_intl-draughts._udp`，与 `MultipeerService.serviceType` 保持一致。

## AI benchmark / AI 对战测试

See [Benchmarks/README.md](Benchmarks/README.md) for the original experiments, and [StrongAI report](Benchmarks/strong-ai-report.md) for the new algorithm, comparisons against the uncommitted AdvancedAI, reproducible commands, and adjudication limits.

The initial Master v2 experiments are documented in [Master v2 report](Benchmarks/master-v2-report.md). The latest N8 validation scored 27.5% in 40 independent games and 30% across all 60 games; it did not pass the independent >30% target. Work has stopped at the user’s request. See the [latest report](Benchmarks/master-30pct-report.md) and [experiment record](Benchmarks/master-30pct-progress.md).

本地大师 N8 已完成评估，尚未发布：对 Scan 3.1 开发组 20 盘得分率 35%，独立组 40 盘 27.5%，合计 60 盘 30%。独立组未超过 30%，未通过原定目标；已按用户要求停止后续优化。完整结果见 [最新报告](Benchmarks/master-30pct-report.md)，全部实验见 [记录](Benchmarks/master-30pct-progress.md)。
