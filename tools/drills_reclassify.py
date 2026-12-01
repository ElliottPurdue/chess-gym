"""Split the "Is it safe?" blunders into moves that really were unsafe and moves that only missed a win.

A move from his games was stored as a blunder when the engine scored it 2+ pawns below the best move. That mixes two
different things: a move that hangs something (the opponent's reply wins material or mates) and a safe move that just
missed a tactic of his own (a free piece, a fork). The drill asks "Is it safe?", so the second kind must count as safe.

For every stored blunder: play the move, follow the engine's best line for a few plies and compare the material with
the position before the move. If he ends up down 1.5+ pawns, gets mated, or is left clearly worse (-1.5 or less), it stays a blunder. Otherwise it becomes
safe: true with `missed` = the best move he had (SAN, UCI) and how much it was worth, which the drill shows after the answer.

Usage: python3 tools/drills_reclassify.py drills.json
"""
import json, sys, chess, chess.engine

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
def mat(b, me): return sum(VAL[p.piece_type] * (1 if p.color == me else -1) for p in b.piece_map().values())

eng = chess.engine.SimpleEngine.popen_uci('/usr/games/stockfish'); eng.configure({'Threads': 4, 'Hash': 256})
path = sys.argv[1]; D = json.load(open(path)); n_keep = n_flip = 0
for x in D['safe']:
    if x.get('safe') and not x.get('missed'): continue
    if x.get('missed'): continue  # already reclassified
    b = chess.Board(x['fen']); me = b.turn; m0 = mat(b, me)
    best = eng.analyse(b, chess.engine.Limit(depth=18))
    bm = best['pv'][0]
    a = b.copy(); a.push_uci(x['move'])
    info = eng.analyse(a, chess.engine.Limit(depth=18)); sc = info['score'].pov(me)
    mated = sc.is_mate() and sc.mate() < 0
    c = a.copy()
    for mv in info.get('pv', [])[:6]:
        c.push(mv)
        if c.is_game_over(): break
    lost = m0 - mat(c, me)
    cp = sc.score(mate_score=10000)
    if mated or lost >= 1.5 or cp <= -150 or (c.is_checkmate() and c.turn == me):  # loses material, or leaves him clearly worse
        n_keep += 1; continue
    x['safe'] = True
    x['missed'] = dict(uci=bm.uci(), san=b.san(bm), loss=x['loss'], after=cp)
    x.pop('reply', None); x.pop('replySan', None); x.pop('line', None)
    n_flip += 1
    print('missed win, move safe:', x['id'], x['moveSan'], '-> best', x['missed']['san'], flush=True)
eng.quit()
json.dump(D, open(path, 'w'), separators=(',', ':'))
print(f'kept {n_keep} real blunders, relabelled {n_flip} as safe (missed a win)')
