#!/usr/bin/env python3
"""Replay matches; apply FMJD Annex 1 (2024) special-ending move limits.
Raw logs retain moves after any retrospectively detected draw.
"""
import collections
import json
import statistics
import sys
from summarize_strong import initial_board, apply, summarize


def ending_limits(board):
    limits = []
    for sign in [-1, 1]:
        own = [(s, p) for s, p in board.items() if p * sign > 0]
        other = [(s, p) for s, p in board.items() if p * sign < 0]
        if len(own) != 1 or abs(own[0][1]) != 2 or not any(abs(p) == 2 for s, p in other):
            continue
        if len(other) == 3:
            limits.append((32, '6.3: 16 moves each'))
            # The sole king occupies the long diagonal (PDN 5--46), with no opponent on it.
            if sum(divmod(own[0][0], 10)) == 9 and all(sum(divmod(s, 10)) != 9 for s, p in other):
                limits.append((10, '6.3: sole occupation of long diagonal, 5 moves each'))
        elif 1 <= len(other) <= 2:
            limits.append((10, '6.4: 5 moves each'))
    return limits


def adjudicate(game):
    board = initial_board()
    for path in game['openingPaths']:
        apply(board, path)
    deadline = 10**9
    rule = None
    first_special = None
    for ply in range(len(game['moves']) + 1):
        if ply:
            apply(board, game['moves'][ply - 1])
        # A terminal win reached on the final permitted move takes precedence.
        terminal = ply == len(game['moves']) and game['outcome'] in ['win', 'loss']
        if ply >= deadline and not terminal:
            return {'outcome': 'draw', 'effectivePlies': ply, 'rule': rule, 'firstSpecialPly': first_special}
        for remaining, candidate_rule in ending_limits(board):
            if first_special is None:
                first_special = ply
            # Captures/promotions do not reset an existing 16-move deadline.
            if ply + remaining < deadline:
                deadline, rule = ply + remaining, candidate_rule
    return {'outcome': game['outcome'], 'effectivePlies': len(game['moves']),
            'rule': game['reason'], 'firstSpecialPly': first_special}


if __name__ == '__main__':
    assert ending_limits({9: -2, 10: 2, 12: 2, 14: 1}) == [(32, '6.3: 16 moves each'), (10, '6.3: sole occupation of long diagonal, 5 moves each')]
    assert ending_limits({9: -2, 18: 2, 12: 2, 14: 1}) == [(32, '6.3: 16 moves each')]
    assert ending_limits({9: -2, 10: 2}) == [(10, '6.4: 5 moves each'), (10, '6.4: 5 moves each')]
    assert ending_limits({9: -2, 10: 1, 12: 1, 14: 1}) == []
    games = [json.loads(line) for name in sys.argv[1:] for line in open(name) if line.strip()]
    result = summarize(games)
    details = [{'opening': g['opening'], 'color': g['newColor'], 'raw': g['outcome'], **adjudicate(g)} for g in games]
    counts = collections.Counter(d['outcome'] for d in details)
    result['adjudicated'] = dict(counts)
    result['adjudicatedScorePercent'] = 100 * (counts['win'] + counts['draw'] / 2) / len(games)
    result['adjudicatedByColor'] = {c: dict(collections.Counter(d['outcome'] for d in details if d['color'] == c)) for c in ['white', 'black']}
    result['adjudicationDetails'] = details
    # Speed calculated before the adjudicated endpoint, excluding post-draw play.
    for candidate, name in [(True, 'masterBeforeAdjudication'), (False, 'scanBeforeAdjudication')]:
        ds = [d for g, a in zip(games, details) for d in g['decisions'][:a['effectivePlies']] if d['candidate'] == candidate]
        result[name] = {'moves': len(ds), 'meanMilliseconds': statistics.mean(d['seconds'] for d in ds)*1000,
                        'maxMilliseconds': max(d['seconds'] for d in ds)*1000,
                        'medianNonforcedDepth': statistics.median(d['depth'] for d in ds if d['legalMoves'] > 1),
                        'nodesPerSecond': sum(d['nodes'] for d in ds)/sum(d['seconds'] for d in ds)}
    print(json.dumps(result, indent=2))
