"""More Lucena and Philidor positions for the Gym's rook-ending studies.

Builds the classic positions on several files and with colours swapped, checks each with Stockfish
(Lucena must be winning, Philidor drawn), then records an engine-checked line the same way as
study_rook_lines.py: for every step, `acc` = all moves that keep the result, `play` = the textbook move
the line follows, `reply` = the opponent's best answer. Writes study.json in place.

Usage: python3 tools/study_rook_variants.py study.json [lucena|philidor|all] [only,these,ids]
"""
import json, sys, chess, chess.engine

ENG = chess.engine.SimpleEngine.popen_uci('/usr/games/stockfish'); ENG.configure({'Threads': 4, 'Hash': 512})
FILES = 'abcdefgh'


def ev(b, me, d=16):
    if b.is_checkmate(): return 30000 if b.turn != me else -30000
    if b.is_game_over() or b.can_claim_draw(): return 0
    return ENG.analyse(b, chess.engine.Limit(depth=d))['score'].pov(me).score(mate_score=30000)


def flip_fen(fen):
    """Swap colours: mirror ranks, swap piece case, swap side to move."""
    b = chess.Board(fen); return b.mirror().fen()


def lucena(p):
    """White king on the queening square of a pawn on the 7th, black king cut off by the rook, black rook checking from the side."""
    pf = FILES[p]
    if p <= 3: bk, wr, br = FILES[p + 3], FILES[p + 2], 'h' if p == 0 else 'a'
    else: bk, wr, br = FILES[p - 3], FILES[p - 2], 'h'
    if p <= 3 and br == 'a' and p == 0: br = 'h'
    pos = {pf + '8': 'K', pf + '7': 'P', bk + '7': 'k', wr + '1': 'R', br + '2': 'r'}
    b = chess.Board(None); [b.set_piece_at(chess.parse_square(s), chess.Piece.from_symbol(c)) for s, c in pos.items()]
    b.turn = chess.WHITE; return b.fen()


def philidor(p):
    """Black king on the queening square, black rook on its 3rd rank, white pawn on the 5th with its king beside it, black to move."""
    pf = FILES[p]; wk = FILES[p + 1] if p < 7 else FILES[p - 1]
    br = 'a' if p >= 4 else 'h'; wr = 'h' if br == 'a' else 'a'
    pos = {pf + '8': 'k', br + '6': 'r', wk + '5': 'K', pf + '5': 'P', wr + '7': 'R'}
    b = chess.Board(None); [b.set_piece_at(chess.parse_square(s), chess.Piece.from_symbol(c)) for s, c in pos.items()]
    b.turn = chess.BLACK; return b.fen()


def rel_rank(sq, color):
    r = chess.square_rank(sq); return r if color == chess.WHITE else 7 - r


def pref_phil(b, acc):
    me = b.turn; them = not me
    pawns = list(b.pieces(chess.PAWN, them))
    if not pawns: return None
    pr = rel_rank(pawns[0], them)  # how far their pawn has come, from their side
    pfile = chess.square_file(pawns[0])
    best = None
    for u in acc:
        m = chess.Move.from_uci(u)
        if b.piece_type_at(m.from_square) != chess.ROOK: continue
        tr = rel_rank(m.to_square, them)  # rank seen from the attacker
        if pr <= 4 and tr == 5: score = abs(chess.square_file(m.to_square) - pfile)
        elif pr >= 5 and tr <= 1: score = abs(chess.square_file(m.to_square) - pfile)
        else: continue
        if best is None or score > best[0]: best = (score, u)
    return best[1] if best else None


def pref_luc(b, acc):
    me = b.turn; rooks = list(b.pieces(chess.ROOK, me))
    if not rooks: return None
    r = rooks[0]
    if b.is_check():  # the bridge: block the check with the rook
        for u in acc:
            m = chess.Move.from_uci(u)
            if m.from_square == r: return u
    if rel_rank(r, me) < 3:  # lift the rook to the 4th rank first: the bridge
        for u in acc:
            m = chess.Move.from_uci(u)
            if m.from_square == r and chess.square_file(m.to_square) == chess.square_file(r) and rel_rank(m.to_square, me) == 3: return u
    return None


def trying_reply(b):
    """The attacker's most testing try in a Philidor: push the pawn if it doesn't drop it, else a rook check."""
    me = b.turn
    pawns = list(b.pieces(chess.PAWN, me))
    if not pawns or rel_rank(pawns[0], me) >= 5: return None  # past the defender's 3rd rank: let the engine play
    for m in b.legal_moves:
        if b.piece_type_at(m.from_square) == chess.PAWN and not b.is_capture(m):
            b2 = b.copy(); b2.push(m)
            if not b2.is_attacked_by(not me, m.to_square) or b2.is_attacked_by(me, m.to_square): return m
    checks = [m for m in b.legal_moves if b.piece_type_at(m.from_square) == chess.ROOK and b.gives_check(m)]
    return checks[0] if checks else None


def study(fen, goal, nsteps, prefer):
    b = chess.Board(fen); me = b.turn; steps = []
    for _ in range(nsteps):
        vals = []
        for m in b.legal_moves:
            b2 = b.copy(); b2.push(m); vals.append((ev(b2, me), m))
        vals.sort(key=lambda x: -x[0]); best = vals[0][0]
        if goal == 'win': acc = [m.uci() for v, m in vals if v >= 400]  # any move that keeps a clearly winning position
        else: acc = [m.uci() for v, m in vals if v >= -120 and v >= best - 80]
        if not acc: break
        info = ENG.analyse(b, chess.engine.Limit(depth=20)); play = info['pv'][0]
        if play.uci() not in acc: play = chess.Move.from_uci(acc[0])
        pm = prefer(b, acc) if prefer else None
        if pm: play = chess.Move.from_uci(pm)
        b.push(play)
        if b.is_game_over(): steps.append(dict(acc=acc, play=play.uci(), reply=None, n=len(acc), tot=len(vals))); break
        rep = ENG.analyse(b, chess.engine.Limit(depth=20))['pv'][0]
        if goal == 'draw': rep = trying_reply(b) or rep
        steps.append(dict(acc=acc, play=play.uci(), reply=rep.uci(), n=len(acc), tot=len(vals)))
        b.push(rep)
    return steps


WHY_L = "The Lucena position: your king sits on the queening square and your rook cuts their king off. Lift the rook to your 4th rank. When the side checks come, walk your king out toward the rook and block the last check with it: that's the bridge."
WHY_P = "The Philidor defence: keep your rook on your 3rd rank so their king can't come forward. The moment the pawn steps onto that rank, swing the rook to your back ranks and check from behind: the king has nowhere to hide."

if __name__ == '__main__':
    path, which = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'all')
    S = json.load(open(path))
    jobs = []
    if which in ('lucena', 'all'):
        for p in (2, 3, 4, 5, 6):  # c to g pawns (the b pawn is the original st-lucena)
            jobs.append(('st-lucena-' + FILES[p], 'Lucena: build a bridge', lucena(p), 'win', 7, pref_luc, WHY_L, f'{FILES[p]}-pawn'))
        for p in (3, 4):
            jobs.append(('st-lucena-' + FILES[p] + 'b', 'Lucena: build a bridge', flip_fen(lucena(p)), 'win', 7, pref_luc, WHY_L, f'{FILES[p]}-pawn, as Black'))
    if which in ('philidor', 'all'):
        for p in (2, 4, 5):  # c, e, f pawns (the d pawn is the original st-philidor)
            jobs.append(('st-philidor-' + FILES[p], 'Philidor: hold the draw', philidor(p), 'draw', 5, pref_phil, WHY_P, f'{FILES[p]}-pawn'))
        for p in (3, 4):
            jobs.append(('st-philidor-' + FILES[p] + 'w', 'Philidor: hold the draw', flip_fen(philidor(p)), 'draw', 5, pref_phil, WHY_P, f'{FILES[p]}-pawn, as White'))
    have = {e['id'] for e in S['endings']}
    for id_, name, fen, goal, n, pref, why, tag in jobs:
        if len(sys.argv) > 3 and id_ not in sys.argv[3].split(','): continue
        b = chess.Board(fen); assert b.is_valid(), (id_, fen)
        e0 = ev(b, b.turn, 24)
        ok = e0 >= 500 if goal == 'win' else abs(e0) <= 120
        print(id_, fen, 'eval', e0, 'OK' if ok else 'SKIP', flush=True)
        if not ok: continue
        st = study(fen, goal, n, pref)
        print('   line', [s['play'] + '/' + str(s['reply']) for s in st], [s['n'] for s in st], flush=True)
        S['endings'] = [e for e in S['endings'] if e['id'] != id_]
        S['endings'].append(dict(id=id_, group='Rook endings', name=name, tag=tag, fen=fen, side='w' if b.turn else 'b', goal=goal, steps=st, why=why))
        json.dump(S, open(path, 'w'), separators=(',', ':'))
    ENG.quit()
