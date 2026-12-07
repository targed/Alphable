"""Reproducibility checks for install.sh, doc links, and shipped SLURM logs."""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_install_sh_syntax_and_magpie_pin():
    install_sh = REPO_ROOT / "install.sh"
    res = subprocess.run(["bash", "-n", str(install_sh)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    text = install_sh.read_text(encoding="utf-8")
    assert 'MAGPIE_REPO="https://github.com/jvc56/MAGPIE.git"' in text
    assert 'MAGPIE_COMMIT="537c90c9"' in text
    assert 'if [ ! -d "$MAGPIE_DIR" ]; then' in text
    assert 'git clone "$MAGPIE_REPO" "$MAGPIE_DIR"' in text
    assert 'git -C "$MAGPIE_DIR" checkout "$MAGPIE_COMMIT"' in text
    assert 'scripts/patch_magpie_cluster.py' in text
    assert 'make -C "$MAGPIE_DIR" CC="${CC:-gcc}" libmagpie' in text
    assert "exit 1" in text


def test_install_sh_doc_paths_exist():
    text = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
    doc_paths = [
        "docs/tutorials/GETTING_STARTED.md",
        "docs/how_to/USER_GUIDE.md",
        "docs/reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md",
    ]
    for rel in doc_paths:
        assert rel in text
        assert (REPO_ROOT / rel).is_file()


def test_benchmark2_slurm_logs_exist_and_unignored():
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "slurm/logs/*" in gitignore
    for name in ("Mill-2747300.out", "Mill-2748707.out", "Mill-2750570.out"):
        rel = f"slurm/logs/{name}"
        assert f"!{rel}" in gitignore
        assert (REPO_ROOT / rel).is_file()
