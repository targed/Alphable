from pathlib import Path
import numpy as np
from alphable.training.generate_pimc_dataset import generate_pimc_distillation_dataset


def test_generate_pimc_dataset_game_disjoint(tmp_path: Path):
    stats = generate_pimc_distillation_dataset(
        num_games=4,
        output_dir=str(tmp_path),
        max_candidates=6,
        sim_iterations=10,
        workers=2,
        start_seed=910000,
        sample_every_n_turns=3,
    )
    assert stats["total_samples"] > 20

    train_path = tmp_path / "train_pimc.npz"
    val_path = tmp_path / "val_pimc.npz"
    test_path = tmp_path / "test_pimc.npz"
    assert train_path.exists()
    assert val_path.exists()
    assert test_path.exists()

    train = np.load(train_path)
    val = np.load(val_path)
    test = np.load(test_path)

    required_keys = (
        "board_tensors",
        "state_vectors",
        "static_equities",
        "delta_targets",
        "win_prob_targets",
        "game_ids",
        "turn_ids",
    )

    for split_name, split_data in (("train", train), ("val", val), ("test", test)):
        for key in required_keys:
            assert key in split_data.files, f"Missing {key} in {split_name}"
        n = len(split_data["game_ids"])
        assert n > 0, f"Empty split {split_name}"
        assert split_data["board_tensors"].shape == (n, 32, 15, 15)
        assert split_data["state_vectors"].shape == (n, 64)
        for key in ("static_equities", "delta_targets", "win_prob_targets", "game_ids", "turn_ids"):
            assert split_data[key].shape == (n,)

        for key in ("board_tensors", "state_vectors", "static_equities", "delta_targets", "win_prob_targets"):
            assert np.all(np.isfinite(split_data[key])), f"Non-finite values in {split_name}.{key}"

        assert np.all(split_data["delta_targets"] >= -1.0)
        assert np.all(split_data["delta_targets"] <= 1.0)
        assert np.all(split_data["win_prob_targets"] >= 0.0)
        assert np.all(split_data["win_prob_targets"] <= 1.0)

    train_games = set(train["game_ids"].tolist())
    val_games = set(val["game_ids"].tolist())
    test_games = set(test["game_ids"].tolist())

    assert train_games.isdisjoint(val_games)
    assert train_games.isdisjoint(test_games)
    assert val_games.isdisjoint(test_games)
