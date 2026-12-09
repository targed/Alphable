"""
Self-play PIMC residual dataset generator grouped strictly by game_id.

Generates (post-move board_tensor, state_vector, static_equity, delta_target,
win_prob_target, game_id, turn_id) samples using fast MAGPIE-PAT self-play and
native C Monte Carlo rollouts (`simulate -`), then writes game-disjoint
train/val/test compressed `.npz` splits.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gc
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from alphable.engine.game_state import GameState, Move
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.platform.eval import ScrabbleBag

_WORKER_ENGINE: Optional[MagpieEngine] = None
_WORKER_LEXICON: Optional[str] = None


def _get_worker_engine(lexicon: str) -> MagpieEngine:
    """Returns a process-local cached MagpieEngine with PAT enabled."""
    global _WORKER_ENGINE, _WORKER_LEXICON
    if _WORKER_ENGINE is None or _WORKER_LEXICON != lexicon:
        if _WORKER_ENGINE is not None:
            _WORKER_ENGINE.close()
        os.environ.setdefault("MAGPIE_THREADS", "1")
        engine = MagpieEngine(lexicon=lexicon, use_pat=True)
        engine.set_pat(lexicon)
        _WORKER_ENGINE = engine
        _WORKER_LEXICON = lexicon
    return _WORKER_ENGINE


def _apply_move_to_game(
    state: GameState,
    move: Move,
    rack: List[str],
    bag: ScrabbleBag,
    score: int,
    scoreless_turns: int,
) -> Tuple[List[List[Optional[str]]], List[str], int, int]:
    """Applies a move to the mutable game state and draws replacement tiles."""
    board = state.board
    new_rack = list(rack)
    new_score = score
    new_scoreless = scoreless_turns

    if move.is_placement:
        board = state.apply_move(move).board
        new_score += move.score
        if move.leave is not None and len(move.leave) <= len(new_rack):
            new_rack = list(move.leave)
        else:
            for tile in move.word:
                if tile in new_rack:
                    new_rack.remove(tile)
                elif "?" in new_rack:
                    new_rack.remove("?")
        new_rack.extend(bag.draw(7 - len(new_rack)))
        new_scoreless = 0
    elif move.is_exchange:
        if move.leave is not None and len(move.leave) < len(new_rack):
            exch_tiles = list(new_rack)
            for tile in move.leave:
                if tile in exch_tiles:
                    exch_tiles.remove(tile)
        else:
            exch_tiles = [t.upper() for t in move.word if t.upper() in new_rack]

        if bag.count >= len(exch_tiles) and exch_tiles:
            for tile in exch_tiles:
                new_rack.remove(tile)
            new_rack.extend(bag.exchange(exch_tiles))
        new_scoreless += 1
    else:
        new_scoreless += 1

    return board, new_rack, new_score, new_scoreless


def _play_and_sample_game(
    task: Tuple[int, int, int, int, int, str],
) -> List[Dict[str, Any]]:
    """Plays one self-play game and returns sampled PIMC residual records."""
    game_idx, seed, max_candidates, sim_iterations, sample_every_n_turns, lexicon = task
    engine = _get_worker_engine(lexicon)

    bag = ScrabbleBag(seed=seed)
    board: List[List[Optional[str]]] = [[None for _ in range(15)] for _ in range(15)]
    racks = [bag.draw(7), bag.draw(7)]
    scores = [0, 0]
    scoreless_turns = 0
    samples: List[Dict[str, Any]] = []

    max_turns = 60
    for turn_idx in range(max_turns):
        player = turn_idx % 2
        opp = 1 - player

        public_state = GameState(
            board=board,
            rack=list(racks[player]),
            opp_rack=[],
            score=scores[player],
            opp_score=scores[opp],
            scoreless_turns=scoreless_turns,
            bag_count=bag.count,
            lexicon=lexicon,
        )

        chosen_move: Optional[Move] = None
        if bag.count > 0 and turn_idx % sample_every_n_turns == 0:
            cands = engine.generate_moves(
                game_state=public_state,
                max_candidates=max_candidates,
            )
            if cands:
                sim_results = engine.simulate_candidates(
                    iterations=sim_iterations,
                    candidate_moves=cands,
                    game_state=public_state,
                )
                for r in sim_results:
                    move = r["move"]
                    post_state = public_state.after_move_self_view(move)
                    static_equity = float(
                        r.get(
                            "static_equity",
                            move.equity if move.equity is not None else 0.0,
                        )
                    )
                    sim_equity = float(r["sim_equity"])
                    delta_target = float(
                        np.clip((sim_equity - static_equity) / 25.0, -1.0, 1.0)
                    )
                    win_prob_target = float(np.clip(r["win_prob"], 0.0, 1.0))

                    samples.append(
                        {
                            "board_tensor": post_state.to_board_tensor().numpy().astype(np.uint8),
                            "state_vector": post_state.to_state_vector().numpy().astype(np.float32),
                            "static_equity": np.float32(static_equity),
                            "delta_target": np.float32(delta_target),
                            "win_prob_target": np.float32(win_prob_target),
                            "game_id": np.int64(game_idx),
                            "turn_id": np.int64(turn_idx),
                        }
                    )

                if sim_results:
                    chosen_move = sim_results[0]["move"]
                else:
                    chosen_move = cands[0]
        else:
            eval_state = (
                public_state
                if bag.count > 0
                else GameState(
                    board=board,
                    rack=list(racks[player]),
                    opp_rack=list(racks[opp]),
                    score=scores[player],
                    opp_score=scores[opp],
                    scoreless_turns=scoreless_turns,
                    bag_count=bag.count,
                    lexicon=lexicon,
                )
            )
            cands = engine.generate_moves(game_state=eval_state, max_candidates=1)
            if cands:
                chosen_move = cands[0]

        if chosen_move is None:
            chosen_move = Move.create_pass()

        board, racks[player], scores[player], scoreless_turns = _apply_move_to_game(
            public_state,
            chosen_move,
            racks[player],
            bag,
            scores[player],
            scoreless_turns,
        )

        if (len(racks[player]) == 0 and bag.count == 0) or scoreless_turns >= 6:
            break

    return samples


def _split_game_ids(
    unique_games: List[int],
) -> Tuple[set[int], set[int], set[int]]:
    """Deterministically splits sorted game IDs into 80/10/10 train/val/test."""
    n_games = len(unique_games)
    if n_games >= 3:
        n_val = max(1, int(round(n_games * 0.1)))
        n_test = max(1, int(round(n_games * 0.1)))
        if n_val + n_test >= n_games:
            n_val = 1
            n_test = 1
        n_train = n_games - n_val - n_test
        return (
            set(unique_games[:n_train]),
            set(unique_games[n_train : n_train + n_val]),
            set(unique_games[n_train + n_val :]),
        )
    if n_games == 2:
        return {unique_games[0]}, {unique_games[1]}, set()
    if n_games == 1:
        return {unique_games[0]}, set(), set()
    return set(), set(), set()


def _save_split_npz(path: Path, records: List[Dict[str, Any]]) -> None:
    """Saves a list of sample dicts to a compressed .npz archive (uint8 board tensors)."""
    if records:
        board_tensors = np.stack([r["board_tensor"] for r in records], axis=0).astype(np.uint8)
        state_vectors = np.stack([r["state_vector"] for r in records], axis=0).astype(np.float32)
        static_equities = np.array([r["static_equity"] for r in records], dtype=np.float32)
        delta_targets = np.array([r["delta_target"] for r in records], dtype=np.float32)
        win_prob_targets = np.array([r["win_prob_target"] for r in records], dtype=np.float32)
        game_ids = np.array([r["game_id"] for r in records], dtype=np.int64)
        turn_ids = np.array([r["turn_id"] for r in records], dtype=np.int64)
    else:
        board_tensors = np.empty((0, 32, 15, 15), dtype=np.uint8)
        state_vectors = np.empty((0, 64), dtype=np.float32)
        static_equities = np.empty((0,), dtype=np.float32)
        delta_targets = np.empty((0,), dtype=np.float32)
        win_prob_targets = np.empty((0,), dtype=np.float32)
        game_ids = np.empty((0,), dtype=np.int64)
        turn_ids = np.empty((0,), dtype=np.int64)

    np.savez_compressed(
        path,
        board_tensors=board_tensors,
        state_vectors=state_vectors,
        static_equities=static_equities,
        delta_targets=delta_targets,
        win_prob_targets=win_prob_targets,
        game_ids=game_ids,
        turn_ids=turn_ids,
    )


def _merge_shards_for_split(
    shard_paths: List[Path],
    target_game_ids: set[int],
    out_file: Path,
) -> Tuple[int, set[int]]:
    """Streams shard files one split at a time to bound peak RAM."""
    bt_chunks, sv_chunks, se_chunks, dt_chunks, wp_chunks, gid_chunks, tid_chunks = (
        [], [], [], [], [], [], []
    )
    seen_games: set[int] = set()
    for sp in shard_paths:
        with np.load(sp) as d:
            gids = d["game_ids"]
            if len(gids) == 0:
                continue
            mask = np.isin(gids, list(target_game_ids))
            if not np.any(mask):
                continue
            bt_chunks.append(d["board_tensors"][mask].astype(np.uint8))
            sv_chunks.append(d["state_vectors"][mask].astype(np.float32))
            se_chunks.append(d["static_equities"][mask].astype(np.float32))
            dt_chunks.append(d["delta_targets"][mask].astype(np.float32))
            wp_chunks.append(d["win_prob_targets"][mask].astype(np.float32))
            sel_gids = gids[mask]
            gid_chunks.append(sel_gids)
            tid_chunks.append(d["turn_ids"][mask])
            seen_games.update(int(x) for x in np.unique(sel_gids))

    if bt_chunks:
        bt = np.concatenate(bt_chunks, axis=0)
        sv = np.concatenate(sv_chunks, axis=0)
        se = np.concatenate(se_chunks, axis=0)
        dt = np.concatenate(dt_chunks, axis=0)
        wp = np.concatenate(wp_chunks, axis=0)
        gid = np.concatenate(gid_chunks, axis=0)
        tid = np.concatenate(tid_chunks, axis=0)
        order = np.lexsort((tid, gid))
        bt, sv, se, dt, wp, gid, tid = (
            bt[order], sv[order], se[order], dt[order], wp[order], gid[order], tid[order]
        )
    else:
        bt = np.empty((0, 32, 15, 15), dtype=np.uint8)
        sv = np.empty((0, 64), dtype=np.float32)
        se = np.empty((0,), dtype=np.float32)
        dt = np.empty((0,), dtype=np.float32)
        wp = np.empty((0,), dtype=np.float32)
        gid = np.empty((0,), dtype=np.int64)
        tid = np.empty((0,), dtype=np.int64)

    n_samples = len(gid)
    np.savez_compressed(
        out_file,
        board_tensors=bt,
        state_vectors=sv,
        static_equities=se,
        delta_targets=dt,
        win_prob_targets=wp,
        game_ids=gid,
        turn_ids=tid,
    )
    del bt_chunks, sv_chunks, se_chunks, dt_chunks, wp_chunks, gid_chunks, tid_chunks
    gc.collect()
    return n_samples, seen_games


def generate_pimc_distillation_dataset(
    num_games: int,
    output_dir: str,
    max_candidates: int = 24,
    sim_iterations: int = 200,
    workers: int = 16,
    start_seed: int = 900000,
    sample_every_n_turns: int = 1,
    lexicon: str = "CSW24",
    shard_games: int = 50,
    resume: bool = False,
) -> Dict[str, Any]:
    """
    Generates a game-disjoint PIMC residual dataset via streaming parallel self-play.

    Writes incremental shards to `output_dir/shards/` every `shard_games` games
    to bound RAM usage, prints live progress, and produces `train_pimc.npz`,
    `val_pimc.npz`, and `test_pimc.npz`.
    """
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    shards_dir = out_path / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)

    existing_shards = sorted(shards_dir.glob("shard_*.npz"))
    completed_games: set[int] = set()
    total_samples = 0
    if resume and existing_shards:
        for sp in existing_shards:
            with np.load(sp) as d:
                gids = d["game_ids"]
                completed_games.update(int(x) for x in np.unique(gids))
                total_samples += len(gids)
        next_shard_idx = len(existing_shards)
    else:
        for sp in existing_shards:
            sp.unlink()
        next_shard_idx = 0

    tasks = [
        (
            game_idx,
            start_seed + game_idx * 31,
            max_candidates,
            sim_iterations,
            sample_every_n_turns,
            lexicon,
        )
        for game_idx in range(num_games)
        if game_idx not in completed_games
    ]

    buffer: List[Dict[str, Any]] = []
    games_done = len(completed_games)
    t0 = time.time()

    def _flush_buffer() -> None:
        nonlocal next_shard_idx
        if not buffer:
            return
        shard_path = shards_dir / f"shard_{next_shard_idx:04d}.npz"
        _save_split_npz(shard_path, buffer)
        next_shard_idx += 1
        buffer.clear()
        gc.collect()

    def _on_game_done(game_samples: List[Dict[str, Any]]) -> None:
        nonlocal games_done, total_samples
        buffer.extend(game_samples)
        total_samples += len(game_samples)
        games_done += 1
        if games_done % 10 == 0 or games_done == num_games:
            elapsed = max(1e-6, time.time() - t0)
            new_done = max(1, games_done - len(completed_games))
            rate = new_done / elapsed
            eta = (num_games - games_done) / rate if rate > 0 else 0.0
            print(
                f"[generate_pimc_dataset] {games_done}/{num_games} games | "
                f"{total_samples:,} samples | {elapsed/60:.1f}m elapsed | ETA {eta/60:.1f}m",
                flush=True,
            )
        if games_done % max(1, shard_games) == 0:
            _flush_buffer()

    if workers <= 1:
        for task in tasks:
            _on_game_done(_play_and_sample_game(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(_play_and_sample_game, task) for task in tasks]
            for fut in as_completed(futures):
                _on_game_done(fut.result())

    _flush_buffer()

    all_shards = sorted(shards_dir.glob("shard_*.npz"))
    all_game_ids = sorted(range(num_games))
    train_games, val_games, test_games = _split_game_ids(all_game_ids)

    n_test, seen_test = _merge_shards_for_split(all_shards, test_games, out_path / "test_pimc.npz")
    n_val, seen_val = _merge_shards_for_split(all_shards, val_games, out_path / "val_pimc.npz")
    n_train, seen_train = _merge_shards_for_split(all_shards, train_games, out_path / "train_pimc.npz")

    return {
        "total_samples": n_train + n_val + n_test,
        "train_samples": n_train,
        "val_samples": n_val,
        "test_samples": n_test,
        "num_games": len(seen_train | seen_val | seen_test),
        "train_games": len(seen_train),
        "val_games": len(seen_val),
        "test_games": len(seen_test),
        "output_dir": str(out_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate game-disjoint PIMC residual dataset via MAGPIE-PAT self-play."
    )
    parser.add_argument("--games", type=int, default=2000, help="Number of self-play games.")
    parser.add_argument("--workers", type=int, default=16, help="Number of worker processes.")
    parser.add_argument("--max-candidates", type=int, default=24, help="Max candidates per sampled turn.")
    parser.add_argument("--iterations", type=int, default=200, help="PIMC simulation iterations per turn.")
    parser.add_argument("--start-seed", type=int, default=900000, help="Starting bag seed.")
    parser.add_argument("--sample-every", type=int, default=1, help="Sample every N turns.")
    parser.add_argument("--output-dir", type=str, default="data/pimc_v5", help="Output directory for .npz splits.")
    parser.add_argument("--lexicon", type=str, default="CSW24", help="Scrabble lexicon.")
    parser.add_argument("--shard-games", type=int, default=50, help="Flush shard to disk every N games.")
    parser.add_argument("--resume", action="store_true", help="Resume from existing shards in output-dir/shards.")
    args = parser.parse_args()

    stats = generate_pimc_distillation_dataset(
        num_games=args.games,
        output_dir=args.output_dir,
        max_candidates=args.max_candidates,
        sim_iterations=args.iterations,
        workers=args.workers,
        start_seed=args.start_seed,
        sample_every_n_turns=args.sample_every,
        lexicon=args.lexicon,
        shard_games=args.shard_games,
        resume=args.resume,
    )
    print(f"Generated PIMC dataset: {stats}")


if __name__ == "__main__":
    main()
