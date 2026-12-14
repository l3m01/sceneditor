from __future__ import annotations

import os

import pytest

from sceneditor import model_cache


@pytest.fixture()
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    return tmp_path


def test_model_dir_follows_hub_layout(cache):
    assert model_cache.model_dir("Lightricks/LTX-Video") == cache / "models--Lightricks--LTX-Video"


def test_snapshot_dir_is_none_before_download(cache):
    assert model_cache.snapshot_dir() is None


def test_snapshot_dir_picks_newest(cache):
    snapshots = model_cache.model_dir() / "snapshots"
    old = snapshots / "aaa"
    new = snapshots / "bbb"
    old.mkdir(parents=True)
    new.mkdir()
    os.utime(old, (1_000, 1_000))
    os.utime(new, (2_000, 2_000))
    assert model_cache.snapshot_dir().name == "bbb"


def test_reset_removes_weights(cache):
    blob = model_cache.model_dir() / "blobs" / "abc"
    blob.parent.mkdir(parents=True)
    blob.write_bytes(b"x" * 2048)

    path, removed = model_cache.reset()

    assert removed is True
    assert path == cache / "models--Lightricks--LTX-Video"
    assert not path.exists()
    assert model_cache.reset() == (path, False)


def test_damage_detection_matches_cache_errors():
    from sceneditor.backends.ltx import _cache_is_damaged

    assert _cache_is_damaged(
        ValueError("Error parsing line b'\\x0e' in /root/.cache/x/tokenizer/spiece.model")
    )
    assert _cache_is_damaged(OSError("invalid header: buffer is too short"))
    assert not _cache_is_damaged(RuntimeError("CUDA out of memory"))
