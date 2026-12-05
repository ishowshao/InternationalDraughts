//
//  ViewController.swift
//  InternationalDraughts
//
//  Game screen: board + side panel. Ported from the web version (src/App.tsx).
//  Layout adapts to available space and active display folds.
//
//  Two game modes:
//  - .ai   人机对战：player chooses a color, minimax AI plays the opposite color.
//  - .peer 附近对战：MultipeerConnectivity match; the room host plays White,
//    the joiner plays Black and sees the board rotated 180°.
//

import AudioToolbox
import MultipeerConnectivity
import UIKit
import StoreKit

class ViewController: UIViewController {

    private enum GameMode {
        case ai
        case peer
    }

    // MARK: - Game state

    private var game = DraughtsGame()
    private var board: Board { game.board }
    private var turn: PieceColor { game.turn }
    private let reviewPrompt = ReviewPromptPolicy()
    private var gameID = UUID()
    private var status: GameStatus { game.status }
    private var difficulty: Difficulty = .medium

    private var mode: GameMode = .ai
    /// The color this device plays.
    private var localColor: PieceColor = .white

    // Current selection / in-progress capture sequence (path of squares).
    private var selected: Int?
    private var partialPath: [Int] = []
    private var moveHistory: [[Int]] = []
    private var recentReplay = GameReplay.load()
    private var replayIndex: Int?
    private let replayButton = UIButton(configuration: .bordered())
    private let replayControls = UIStackView()
    private let liveControls = UIStackView()
    private let stepLabel = UILabel()
    private let previousButton = UIButton(configuration: .bordered())
    private let nextButton = UIButton(configuration: .bordered())

    private var lastMove: [Int] = []

    // Invalidates in-flight AI searches when a new game starts mid-think.
    private var aiGeneration = 0
    private var masterSession: StrongAI.Session?

    private var thinking: Bool { mode == .ai && turn == localColor.opponent && status == .playing }

    private var playerMoves: [Move] {
        turn == localColor && status == .playing
            ? Engine.legalMoves(board: board, color: localColor) : []
    }

    private var movable: Set<Int> { Set(playerMoves.map { $0.from }) }

    // Moves consistent with the currently selected piece + in-progress path.
    private var activeMoves: [Move] {
        guard let selected else { return [] }
        return playerMoves.filter { m in
            m.from == selected && partialPath.enumerated().allSatisfy { k, sq in
                k < m.path.count && m.path[k] == sq
            }
        }
    }

    private var targets: Set<Int> {
        let step = partialPath.count // index of the next square in the path
        var s = Set<Int>()
        for m in activeMoves where m.path.count > step {
            s.insert(m.path[step])
        }
        return s
    }

    // MARK: - Multipeer

    private let multipeer = MultipeerService()
    /// Color this device will take when the pending connection completes.
    private var pendingRole: PieceColor = .white
    private var isHostingRoom = false

    // MARK: - Views

    private let boardView = BoardView()
    private let panelScroll = UIScrollView()
    private let panelStack = UIStackView()
    private let statusLabel = PaddedLabel()
    private let whiteNameLabel = UILabel()
    private let blackNameLabel = UILabel()
    private let whiteCountLabel = UILabel()
    private let blackCountLabel = UILabel()
    private let difficultyControl = UISegmentedControl(items: Difficulty.allCases.map { $0.label })
    private var difficultySection = UIView()
    private let colorControl = UISegmentedControl(items: [
        String(localized: "White"), String(localized: "Black"),
    ])
    private var colorSection = UIView()
    private let peerStatusLabel = UILabel()
    private let hostButton = UIButton(configuration: .bordered())
    private let joinButton = UIButton(configuration: .bordered())

    private var boardPosition: [NSLayoutConstraint] = []
    private var panelPosition: [NSLayoutConstraint] = []

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .appBackground
        buildViews()
        buildConstraints()
        boardView.onCellTap = { [weak self] index in self?.handleCellTap(index) }
        configureMultipeer()
        updateUI()
        updatePeerUI()

        // Test hooks for driving a nearby match from UI tests.
        if CommandLine.arguments.contains("-mpAutoHost") {
            multipeer.autoAcceptInvitations = true
            hostTapped()
        } else if CommandLine.arguments.contains("-mpAutoJoin") {
            pendingRole = .black
            multipeer.startAutoJoin()
        }
    }

    override func viewWillLayoutSubviews() {
        super.viewWillLayoutSubviews()
        let divisions: [CGRect]
        if #available(iOS 27.1, *) {
            divisions = view.reservedRegions(kind: .division).map(\.frame)
        } else {
            divisions = []
        }
        let layout = GameScreenLayout(safeArea: view.safeAreaLayoutGuide.layoutFrame,
                                      divisions: divisions)
        for (constraints, frame) in [(boardPosition, layout.board), (panelPosition, layout.panel)] {
            for (constraint, value) in zip(constraints, [frame.minX, frame.minY, frame.width, frame.height]) {
                if constraint.constant != value { constraint.constant = value }
            }
        }
    }

    // MARK: - View construction

    private func buildViews() {
        statusLabel.font = .systemFont(ofSize: 16, weight: .semibold)
        statusLabel.textColor = .appHeading
        statusLabel.textAlignment = .center
        statusLabel.numberOfLines = 0
        statusLabel.backgroundColor = .accentBackground
        statusLabel.layer.cornerRadius = 10
        statusLabel.layer.borderWidth = 1
        statusLabel.layer.masksToBounds = true
        statusLabel.accessibilityIdentifier = "status"

        difficultyControl.selectedSegmentIndex = difficulty.rawValue
        difficultyControl.addTarget(self, action: #selector(difficultyChanged), for: .valueChanged)

        colorControl.selectedSegmentIndex = 0
        colorControl.accessibilityIdentifier = "playerColor"
        colorControl.addTarget(self, action: #selector(colorChanged), for: .valueChanged)
        colorSection = labeledControl(
            title: String(localized: "Your color (changing starts a new game)"), control: colorControl
        )

        var newGameConfig = UIButton.Configuration.filled()
        newGameConfig.title = String(localized: "New Game")
        newGameConfig.baseBackgroundColor = .accent
        newGameConfig.baseForegroundColor = .white
        newGameConfig.cornerStyle = .medium
        newGameConfig.contentInsets = NSDirectionalEdgeInsets(top: 12, leading: 12, bottom: 12, trailing: 12)
        let newGameButton = UIButton(configuration: newGameConfig)
        newGameButton.addTarget(self, action: #selector(newGameTapped), for: .touchUpInside)
        newGameButton.accessibilityIdentifier = "newGame"

        difficultySection = labeledControl(title: String(localized: "Difficulty"), control: difficultyControl)

        panelStack.axis = .vertical
        panelStack.spacing = 14
        panelStack.addArrangedSubview(statusLabel)
        configureReplayControls()
        liveControls.axis = .vertical
        liveControls.spacing = panelStack.spacing
        panelStack.addArrangedSubview(liveControls)
        liveControls.addArrangedSubview(scoreRow(color: .white, nameLabel: whiteNameLabel, countLabel: whiteCountLabel))
        liveControls.addArrangedSubview(scoreRow(color: .black, nameLabel: blackNameLabel, countLabel: blackCountLabel))
        liveControls.addArrangedSubview(colorSection)
        liveControls.addArrangedSubview(difficultySection)
        liveControls.addArrangedSubview(peerCard())
        liveControls.addArrangedSubview(newGameButton)
        liveControls.addArrangedSubview(rulesCard())
        var reviewConfig = UIButton.Configuration.plain()
        reviewConfig.title = String(localized: "Rate this app")
        reviewConfig.image = UIImage(systemName: "star")
        reviewConfig.imagePadding = 8
        reviewConfig.baseForegroundColor = .accent
        let reviewButton = UIButton(configuration: reviewConfig)
        reviewButton.accessibilityIdentifier = "rateApp"
        reviewButton.addTarget(self, action: #selector(rateAppTapped), for: .touchUpInside)
        liveControls.addArrangedSubview(reviewButton)

        for v in [boardView, panelScroll, panelStack] {
            v.translatesAutoresizingMaskIntoConstraints = false
        }
        panelScroll.addSubview(panelStack)
        for v in [boardView, panelScroll] {
            view.addSubview(v)
        }
    }

    private func configureReplayControls() {
        replayButton.accessibilityIdentifier = "openReplay"
        replayButton.addTarget(self, action: #selector(openReplay), for: .touchUpInside)
        panelStack.addArrangedSubview(replayButton)
        replayControls.axis = .vertical
        replayControls.spacing = 8
        stepLabel.textAlignment = .center
        stepLabel.numberOfLines = 0
        stepLabel.accessibilityIdentifier = "replayStep"
        replayControls.addArrangedSubview(stepLabel)

        let buttons = UIStackView(arrangedSubviews: [previousButton, nextButton])
        buttons.distribution = .fillEqually
        buttons.spacing = 8
        previousButton.configuration?.title = String(localized: "Previous")
        nextButton.configuration?.title = String(localized: "Next")
        previousButton.accessibilityIdentifier = "replayPrevious"
        nextButton.accessibilityIdentifier = "replayNext"
        previousButton.addTarget(self, action: #selector(previousStep), for: .touchUpInside)
        nextButton.addTarget(self, action: #selector(nextStep), for: .touchUpInside)
        replayControls.addArrangedSubview(buttons)

        let done = UIButton(configuration: .bordered())
        done.configuration?.title = String(localized: "Close replay")
        done.accessibilityIdentifier = "closeReplay"
        done.addTarget(self, action: #selector(closeReplay), for: .touchUpInside)
        replayControls.addArrangedSubview(done)
        panelStack.addArrangedSubview(replayControls)
    }

    @objc private func openReplay() {
        guard let recentReplay else { return }
        replayIndex = recentReplay.frames.count - 1
        updateUI()
    }

    @objc private func previousStep() {
        guard let index = replayIndex, index > 0 else { return }
        replayIndex = index - 1
        updateUI()
    }

    @objc private func nextStep() {
        guard let index = replayIndex, let recentReplay, index + 1 < recentReplay.frames.count else { return }
        replayIndex = index + 1
        updateUI()
    }

    @objc private func closeReplay() {
        replayIndex = nil
        updateUI()
    }

    private func scoreRow(color: PieceColor, nameLabel: UILabel, countLabel: UILabel) -> UIView {
        let row = UIView()
        row.layer.cornerRadius = 10
        row.layer.borderWidth = 1
        row.layer.borderColor = UIColor.appBorder.cgColor

        let chip = ChipView(color: color)
        nameLabel.font = .systemFont(ofSize: 15)
        nameLabel.textColor = .appText

        countLabel.font = .systemFont(ofSize: 18, weight: .bold)
        countLabel.textColor = .appHeading
        countLabel.accessibilityIdentifier = color == .white ? "whiteCount" : "blackCount"

        let stack = UIStackView(arrangedSubviews: [chip, nameLabel, countLabel])
        stack.axis = .horizontal
        stack.alignment = .center
        stack.spacing = 10
        stack.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(stack)
        NSLayoutConstraint.activate([
            chip.widthAnchor.constraint(equalToConstant: 20),
            chip.heightAnchor.constraint(equalToConstant: 20),
            stack.topAnchor.constraint(equalTo: row.topAnchor, constant: 10),
            stack.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -10),
            stack.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 14),
            stack.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -14),
        ])
        return row
    }

    private func labeledControl(title: String, control: UIView) -> UIView {
        let label = UILabel()
        label.text = title
        label.numberOfLines = 0
        label.font = .systemFont(ofSize: 14)
        label.textColor = .appText
        let stack = UIStackView(arrangedSubviews: [label, control])
        stack.axis = .vertical
        stack.spacing = 8
        return stack
    }

    private func peerCard() -> UIView {
        peerStatusLabel.text = String(localized: "Not connected")
        peerStatusLabel.font = .systemFont(ofSize: 13)
        peerStatusLabel.textColor = .appText
        peerStatusLabel.numberOfLines = 0
        peerStatusLabel.accessibilityIdentifier = "peerStatus"

        hostButton.configuration?.title = String(localized: "Create Room")
        hostButton.addTarget(self, action: #selector(hostTapped), for: .touchUpInside)
        hostButton.accessibilityIdentifier = "hostRoom"
        joinButton.configuration?.title = String(localized: "Find Room")
        joinButton.addTarget(self, action: #selector(joinTapped), for: .touchUpInside)
        joinButton.accessibilityIdentifier = "joinRoom"

        let buttons = UIStackView(arrangedSubviews: [hostButton, joinButton])
        buttons.axis = .horizontal
        buttons.distribution = .fillEqually
        buttons.spacing = 6

        let stack = UIStackView(arrangedSubviews: [peerStatusLabel, buttons])
        stack.axis = .vertical
        stack.spacing = 8
        return labeledControl(title: String(localized: "Nearby Match (No Internet Required)"), control: stack)
    }

    private func rulesCard() -> UIView {
        let card = UIView()
        card.layer.cornerRadius = 10
        card.layer.borderWidth = 1
        card.layer.borderColor = UIColor.appBorder.cgColor

        let heading = UILabel()
        heading.text = String(localized: "Rules")
        heading.font = .systemFont(ofSize: 16, weight: .semibold)
        heading.textColor = .appHeading

        let body = UILabel()
        body.numberOfLines = 0
        let rules = [
            String(localized: "The board is 10×10. Each side has 20 pieces and plays only on dark squares."),
            String(localized: "Men move one square diagonally forward and may capture in any diagonal direction."),
            String(localized: "Captures are mandatory, and the move capturing the most pieces must be chosen."),
            String(localized: "A man reaching the far edge becomes a king, which can move and capture over long distances."),
            String(localized: "A player with no legal move loses."),
        ]
        let paragraphStyle = NSMutableParagraphStyle()
        paragraphStyle.lineSpacing = 4
        paragraphStyle.paragraphSpacing = 4
        body.attributedText = NSAttributedString(
            string: rules.map { "• \($0)" }.joined(separator: "\n"),
            attributes: [
                .font: UIFont.systemFont(ofSize: 13),
                .foregroundColor: UIColor.appText,
                .paragraphStyle: paragraphStyle,
            ]
        )

        let stack = UIStackView(arrangedSubviews: [heading, body])
        stack.axis = .vertical
        stack.spacing = 8
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 14),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -14),
            stack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 16),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -16),
        ])
        return card
    }

    private func buildConstraints() {
        panelScroll.accessibilityIdentifier = "gamePanel"
        // Position the two containers independently; the panel's contents still use Auto Layout.
        func position(_ child: UIView) -> [NSLayoutConstraint] {
            [child.leftAnchor.constraint(equalTo: view.leftAnchor),
             child.topAnchor.constraint(equalTo: view.topAnchor),
             child.widthAnchor.constraint(equalToConstant: 0),
             child.heightAnchor.constraint(equalToConstant: 0)]
        }
        boardPosition = position(boardView)
        panelPosition = position(panelScroll)
        NSLayoutConstraint.activate(boardPosition + panelPosition + [
            panelStack.topAnchor.constraint(equalTo: panelScroll.contentLayoutGuide.topAnchor, constant: 4),
            panelStack.bottomAnchor.constraint(equalTo: panelScroll.contentLayoutGuide.bottomAnchor, constant: -16),
            panelStack.leadingAnchor.constraint(equalTo: panelScroll.contentLayoutGuide.leadingAnchor),
            panelStack.trailingAnchor.constraint(equalTo: panelScroll.contentLayoutGuide.trailingAnchor),
            panelStack.widthAnchor.constraint(equalTo: panelScroll.frameLayoutGuide.widthAnchor),
        ])
    }

    // MARK: - Interaction

    private func handleCellTap(_ i: Int) {
        guard turn == localColor, status == .playing else { return }
        if mode == .peer && !multipeer.isConnected { return }

        // Nothing selected yet: pick up a movable piece.
        guard selected != nil else {
            if movable.contains(i) {
                selected = i
                partialPath = [i]
                updateUI()
            }
            return
        }

        // Tap a highlighted target: advance the move / sequence.
        if targets.contains(i) {
            let newPath = partialPath + [i]
            let matching = activeMoves.filter { $0.path[partialPath.count] == i }
            // Under the maximum-capture rule all matching moves share a length, so
            // a path that reaches that length is a complete move.
            if let complete = matching.first(where: { $0.path.count == newPath.count }) {
                commit(complete)
            } else {
                partialPath = newPath
                updateUI()
            }
            return
        }

        // Otherwise: re-select another piece, or cancel (only at sequence start).
        if movable.contains(i) && partialPath.count <= 1 {
            selected = i
            partialPath = [i]
            updateUI()
        } else if partialPath.count <= 1 {
            selected = nil
            partialPath = []
            updateUI()
        }
    }

    private func commit(_ move: Move) {
        let mover = turn
        guard game.play(move) else { return }
        moveHistory.append(move.path)
        lastMove = move.path
        selected = nil
        partialPath = []

        if status != .playing, let replay = GameReplay(paths: moveHistory, flipped: localColor == .black) {
            recentReplay = replay
            replay.save()
        }
        updateUI()
        if status != .playing {
            reviewPrompt.recordCompletedGame()
            scheduleReviewIfEligible()
        }

        switch mode {
        case .ai:
            scheduleAIMoveIfNeeded()
        case .peer:
            if mover == localColor {
                multipeer.send(.move(move))
            } else if status == .playing {
                // Opponent's move arrived and it is our turn now.
                playYourTurnSound()
            }
        }
    }

    /// Short cue for the nearby match; muted by the ring/silent switch.
    private func playYourTurnSound() {
        AudioServicesPlaySystemSound(1057) // "Tink"
    }

    /// Drive the AI when it is the computer's turn. The search runs off the main thread;
    /// the short delay mirrors the web version and lets the move land naturally.
    private func scheduleAIMoveIfNeeded() {
        guard thinking else { return }
        aiGeneration += 1
        let generation = aiGeneration
        let snapshot = board
        let level = difficulty
        let aiColor = localColor.opponent
        if level == .master && masterSession == nil { masterSession = StrongAI.Session() }
        let session = level == .master ? masterSession : nil
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.35) { [weak self] in
            let move = Engine.chooseAIMove(board: snapshot, difficulty: level, color: aiColor, masterSession: session)
            DispatchQueue.main.async {
                guard let self, generation == self.aiGeneration, self.mode == .ai,
                      self.turn == aiColor, self.thinking else { return }
                if let move { self.commit(move) }
            }
        }
    }

    @objc private func colorChanged() {
        guard mode == .ai else { return }
        localColor = colorControl.selectedSegmentIndex == 0 ? .white : .black
        resetBoard()
    }

    @objc private func difficultyChanged() {
        difficulty = Difficulty(rawValue: difficultyControl.selectedSegmentIndex) ?? .medium
    }

    @objc private func newGameTapped() {
        if mode == .peer && multipeer.isConnected {
            multipeer.send(NetMessage(kind: .restart))
        }
        resetBoard()
    }

    @objc private func rateAppTapped() {
        UIApplication.shared.open(ReviewPromptPolicy.reviewURL)
    }

    private func scheduleReviewIfEligible() {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
        guard reviewPrompt.isEligible(version: version) else { return }
        let completedGame = gameID
        // Allow the final move/result to settle; never interrupt a new game or a modal.
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self, self.gameID == completedGame, self.status != .playing, self.replayIndex == nil,
                  self.presentedViewController == nil,
                  let scene = self.viewIfLoaded?.window?.windowScene,
                  scene.activationState == .foregroundActive,
                  self.reviewPrompt.isEligible(version: version) else { return }
            self.reviewPrompt.recordRequest(version: version)
            if #available(iOS 18.0, *) {
                AppStore.requestReview(in: scene)
            } else {
                SKStoreReviewController.requestReview(in: scene)
            }
        }
    }

    private func resetBoard() {
        gameID = UUID()
        aiGeneration += 1 // discard any in-flight AI search
        masterSession = nil // an older callback retains only its old game session
        game = DraughtsGame()
        selected = nil
        partialPath = []
        replayIndex = nil
        moveHistory = []
        lastMove = []
        boardView.flipped = localColor == .black
        updateUI()
        scheduleAIMoveIfNeeded()
    }

    // MARK: - Multipeer flow

    private func configureMultipeer() {
        multipeer.onInvitation = { [weak self] peerName, respond in
            guard let self else { return respond(false) }
            let alert = UIAlertController(
                title: String(localized: "Match Invitation"),
                message: String(
                    format: String(localized: "“%@” wants to join your match."),
                    peerName
                ),
                preferredStyle: .alert
            )
            alert.addAction(UIAlertAction(title: String(localized: "Decline"), style: .cancel) { _ in respond(false) })
            alert.addAction(UIAlertAction(title: String(localized: "Accept"), style: .default) { _ in respond(true) })
            self.present(alert, animated: true)
        }

        multipeer.onPeerConnected = { [weak self] peerName in
            self?.peerDidConnect(peerName)
        }

        multipeer.onPeerDisconnected = { [weak self] _ in
            guard let self, self.mode == .peer else { return }
            self.leavePeerMode(message: String(localized: "The connection was lost. You have returned to AI mode."))
        }

        multipeer.onMessage = { [weak self] message in
            self?.handleMessage(message)
        }
    }

    @objc private func hostTapped() {
        if multipeer.isConnected || isHostingRoom {
            // Button doubles as 断开连接 / 取消.
            if multipeer.isConnected {
                multipeer.disconnect()
                leavePeerMode(message: nil)
            } else {
                multipeer.stopDiscovery()
                isHostingRoom = false
                updatePeerUI()
            }
            return
        }
        isHostingRoom = true
        pendingRole = .white
        multipeer.startHosting()
        updatePeerUI()
    }

    @objc private func joinTapped() {
        pendingRole = .black
        let browser = multipeer.makeBrowserViewController()
        browser.delegate = self
        present(browser, animated: true)
    }

    private func peerDidConnect(_ peerName: String) {
        if presentedViewController is MCBrowserViewController {
            dismiss(animated: true)
        }
        isHostingRoom = false
        mode = .peer
        localColor = pendingRole
        boardView.flipped = localColor == .black
        difficultySection.isHidden = true
        colorSection.isHidden = true
        resetBoard()
        updatePeerUI()
    }

    private func handleMessage(_ message: NetMessage) {
        guard mode == .peer else { return }
        switch message.kind {
        case .restart:
            resetBoard()
            // Opponent restarted; White (the host) moves first.
            if localColor == .white {
                playYourTurnSound()
            }
        case .move:
            guard status == .playing, turn == localColor.opponent,
                  let path = message.path else { return }
            // Only apply a move our own engine agrees is legal right now.
            let legal = Engine.legalMoves(board: board, color: turn)
            guard let match = legal.first(where: { $0.path == path }) else { return }
            commit(match)
        }
    }

    private func leavePeerMode(message: String?) {
        multipeer.disconnect()
        isHostingRoom = false
        mode = .ai
        localColor = colorControl.selectedSegmentIndex == 0 ? .white : .black
        difficultySection.isHidden = false
        colorSection.isHidden = false
        resetBoard()
        updatePeerUI()
        if let message {
            let alert = UIAlertController(
                title: String(localized: "Connection Lost"),
                message: message,
                preferredStyle: .alert
            )
            alert.addAction(UIAlertAction(title: String(localized: "OK"), style: .default))
            present(alert, animated: true)
        }
    }

    // MARK: - UI refresh

    private func updateUI() {
        replayButton.isHidden = recentReplay == nil || replayIndex != nil ||
            (status == .playing && (mode == .peer || !moveHistory.isEmpty || thinking))
        replayButton.configuration?.title = status == .playing
            ? String(localized: "Review last game") : String(localized: "Review this game")
        replayControls.isHidden = replayIndex == nil
        liveControls.isHidden = replayIndex != nil
        boardView.isUserInteractionEnabled = replayIndex == nil
        statusLabel.layer.borderColor = UIColor.accentBorder.cgColor
        if let index = replayIndex, let replay = recentReplay {
            let frame = replay.frames[index]
            let path = frame.move?.path ?? []
            boardView.board = frame.board
            boardView.flipped = replay.flipped
            boardView.selected = nil
            boardView.movable = []
            boardView.targets = []
            boardView.lastMove = Set(path)
            boardView.replayPath = path
            let notation = path.map { String($0 / 2 + 1) }
                .joined(separator: frame.move?.captures.isEmpty == false ? "×" : "–")
            let progress = String(format: String(localized: "Move %d of %d"), index, replay.frames.count - 1)
            let detail = index == 0 ? String(localized: "Starting position") : notation
            stepLabel.text = progress + " · " + detail
            boardView.accessibilityValue = stepLabel.text
            statusLabel.text = replay.resultText + "\n" + replay.reason.explanation
            previousButton.isEnabled = index > 0
            nextButton.isEnabled = index < replay.frames.count - 1
            return
        }
        boardView.replayPath = []
        boardView.flipped = localColor == .black
        boardView.board = board
        boardView.selected = selected
        boardView.targets = targets
        boardView.lastMove = Set(lastMove)
        boardView.movable = movable
        // Machine-readable state for UI tests (board is a single AX element).
        boardView.accessibilityValue = "turn:\(turn == .white ? "w" : "b")"
            + " last:" + lastMove.map(String.init).joined(separator: "-")

        whiteCountLabel.text = "\(Engine.countPieces(board: board, color: .white))"
        blackCountLabel.text = "\(Engine.countPieces(board: board, color: .black))"
        switch mode {
        case .ai:
            whiteNameLabel.text = localColor == .white
                ? String(localized: "You (White)") : String(localized: "Computer (White)")
            blackNameLabel.text = localColor == .black
                ? String(localized: "You (Black)") : String(localized: "Computer (Black)")
        case .peer:
            whiteNameLabel.text = localColor == .white
                ? String(localized: "You (White)") : String(localized: "Opponent (White)")
            blackNameLabel.text = localColor == .black
                ? String(localized: "You (Black)") : String(localized: "Opponent (Black)")
        }

        statusLabel.text = [statusText(), game.endReason?.explanation].compactMap { $0 }.joined(separator: "\n")
        statusLabel.font = status == .playing
            ? .systemFont(ofSize: 16, weight: .semibold)
            : .systemFont(ofSize: 20, weight: .semibold)
    }

    private func statusText() -> String {
        let localWon = (status == .whiteWin && localColor == .white)
            || (status == .blackWin && localColor == .black)
        switch status {
        case .whiteWin, .blackWin:
            if mode == .ai {
                return localWon
                    ? String(localized: "🎉 You won!") : String(localized: "💻 Computer wins")
            }
            return localWon
                ? String(localized: "🎉 You won!") : String(localized: "Opponent wins")
        case .draw:
            return String(localized: "Draw")
        case .playing:
            let side = localColor == .white
                ? String(localized: "White") : String(localized: "Black")
            if turn == localColor {
                return String(
                    format: String(localized: "Your turn (%@)"),
                    side
                )
            }
            return mode == .ai
                ? String(localized: "Computer is thinking…")
                : String(localized: "Waiting for opponent…")
        }
    }

    private func updatePeerUI() {
        joinButton.isHidden = multipeer.isConnected || isHostingRoom
        if multipeer.isConnected {
            let side = localColor == .white
                ? String(localized: "You are White and move first")
                : String(localized: "You are Black and move second")
            peerStatusLabel.text = String(
                format: String(localized: "Connected to %@ (%@)"),
                multipeer.connectedPeerName ?? String(localized: "Opponent"),
                side
            )
            hostButton.configuration?.title = String(localized: "Disconnect")
        } else if isHostingRoom {
            peerStatusLabel.text = String(localized: "Waiting for an opponent… They can find you by choosing Find Room.")
            hostButton.configuration?.title = String(localized: "Cancel")
        } else {
            peerStatusLabel.text = String(localized: "Not connected")
            hostButton.configuration?.title = String(localized: "Create Room")
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        // CGColor-based borders don't track dynamic colors automatically.
        if traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            statusLabel.layer.borderColor = UIColor.accentBorder.cgColor
            for row in liveControls.arrangedSubviews where row.layer.borderWidth > 0 {
                row.layer.borderColor = UIColor.appBorder.cgColor
            }
        }
    }
}

// MARK: - MCBrowserViewControllerDelegate (manual join flow)

extension ViewController: MCBrowserViewControllerDelegate {

    func browserViewControllerDidFinish(_ browserViewController: MCBrowserViewController) {
        dismiss(animated: true)
    }

    func browserViewControllerWasCancelled(_ browserViewController: MCBrowserViewController) {
        multipeer.stopDiscovery()
        dismiss(animated: true)
    }
}

// MARK: - Small helper views

/// Label with the web version's status-box padding.
final class PaddedLabel: UILabel {
    private let insets = UIEdgeInsets(top: 14, left: 16, bottom: 14, right: 16)

    override func drawText(in rect: CGRect) {
        super.drawText(in: rect.inset(by: insets))
    }

    override var intrinsicContentSize: CGSize {
        let size = super.intrinsicContentSize
        return CGSize(
            width: size.width + insets.left + insets.right,
            height: size.height + insets.top + insets.bottom
        )
    }
}

/// A small round chip matching the piece colors, for the scoreboard.
final class ChipView: UIView {
    private let pieceColor: PieceColor

    init(color: PieceColor) {
        self.pieceColor = color
        super.init(frame: .zero)
        backgroundColor = .clear
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func draw(_ rect: CGRect) {
        guard let ctx = UIGraphicsGetCurrentContext() else { return }
        let circle = UIBezierPath(ovalIn: bounds)
        ctx.saveGState()
        circle.addClip()
        let stops: [UInt32] = pieceColor == .white
            ? [0xffffff, 0xc9cdd6, 0xaeb4c0]
            : [0x5a5f6b, 0x23262e, 0x14161b]
        let colors = stops.map { UIColor(rgb: $0).cgColor } as CFArray
        if let gradient = CGGradient(
            colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [0, 0.7, 1]
        ) {
            let center = CGPoint(x: bounds.width * 0.35, y: bounds.height * 0.3)
            ctx.drawRadialGradient(
                gradient,
                startCenter: center, startRadius: 0,
                endCenter: center, endRadius: bounds.width * 0.9,
                options: .drawsAfterEndLocation
            )
        }
        ctx.restoreGState()
    }
}

/// Geometry only: resizing never replaces the controller or changes the game state.
struct GameScreenLayout {
    let board: CGRect
    let panel: CGRect

    init(safeArea: CGRect, divisions: [CGRect] = []) {
        let margin: CGFloat = 16
        let gap: CGFloat = 16
        let content = safeArea.insetBy(dx: min(margin, safeArea.width / 4),
                                      dy: min(margin, safeArea.height / 4))
        var boardArea = content
        var panelArea = content
        var divided = false
        for region in divisions {
            let fold = region.intersection(content)
            guard !fold.isNull else { continue }
            if fold.height > fold.width, fold.minX > content.minX, fold.maxX < content.maxX {
                boardArea.size.width = max(0, fold.minX - gap / 2 - content.minX)
                panelArea.origin.x = fold.maxX + gap / 2
                panelArea.size.width = max(0, content.maxX - panelArea.minX)
                divided = true
            } else if fold.width >= fold.height, fold.minY > content.minY, fold.maxY < content.maxY {
                boardArea.size.height = max(0, fold.minY - gap / 2 - content.minY)
                panelArea.origin.y = fold.maxY + gap / 2
                panelArea.size.height = max(0, content.maxY - panelArea.minY)
                divided = true
            }
            if divided { break }
        }
        if !divided {
            // Keep controls readable and prefer a large board over a narrow side column.
            let sideBySide = content.width >= 520 &&
                (content.width > content.height * 1.1 || content.width >= 760)
            if sideBySide {
                let panelWidth = min(320, max(240, content.width * 0.32))
                boardArea.size.width = content.width - panelWidth - gap
                panelArea.origin.x = content.maxX - panelWidth
                panelArea.size.width = panelWidth
            } else {
                let side = min(content.width, 560, max(0, (content.height - gap) * 0.60))
                boardArea.size.height = side
                panelArea.origin.y = content.minY + side + gap
                panelArea.size.height = max(0, content.maxY - panelArea.minY)
            }
        }
        let side = max(0, min(boardArea.width, boardArea.height))
        board = CGRect(x: boardArea.midX - side / 2, y: boardArea.midY - side / 2,
                       width: side, height: side)
        let panelWidth = min(560, panelArea.width)
        panel = CGRect(x: panelArea.midX - panelWidth / 2, y: panelArea.minY,
                       width: panelWidth, height: panelArea.height)
    }
}
