"""Pinned Chronos-2 adapter: grouping isolation, native quantile mapping, finite outputs.

Requires the verified local weight cache (skipped otherwise). Runs in its own process via pytest;
this module never imports LightGBM.
"""
import numpy as np
import pytest

from gridwatch.chronos_adapter import MODEL_CACHE, forecast, native_quantile_indices
from gridwatch.config import protocol

CFG = protocol()["models"]["chronos2"]
PATH = MODEL_CACHE / f"{CFG['model_id'].replace('/', '__')}__{CFG['revision']}"
pytestmark = pytest.mark.skipif(not (PATH / "model.safetensors").exists(), reason="pinned weights not cached")
LEVELS = CFG["quantiles"]


def _reshape(ctx):
    """Shape-changing mutation (per-series scaling would hide an affine change): square wave + trend."""
    t = np.arange(ctx.shape[1])
    return np.stack([50000 + 15000 * np.sign(np.sin(2 * np.pi * t / 37)) + 30 * t for _ in ctx])


@pytest.fixture(scope="module")
def pipe():
    from gridwatch.chronos_adapter import load_pipeline
    return load_pipeline(PATH, threads=4)


@pytest.fixture(scope="module")
def contexts():
    t = np.arange(504 + 3 * 24)
    rng = np.random.default_rng(3)
    y = 50000 + 9000 * np.sin(2 * np.pi * t / 24) + 2000 * np.sin(2 * np.pi * t / 168) + rng.normal(0, 400, len(t))
    return np.stack([y[i * 24: i * 24 + 504] for i in range(4)])  # 4 consecutive daily origins


def test_native_quantile_mapping(pipe):
    native = [round(q, 6) for q in pipe.quantiles]
    idx = native_quantile_indices(pipe, LEVELS)
    assert [native[i] for i in idx] == LEVELS
    assert native_quantile_indices(pipe, [0.5]) == [native.index(0.5)]
    with pytest.raises(ValueError):
        native_quantile_indices(pipe, [0.025])  # never fabricate a non-native tail


def test_outputs_finite_ordered_and_median_matches_pipeline(pipe, contexts):
    import torch
    out = forecast(pipe, contexts[:1], 48, LEVELS)
    assert out.shape == (1, 48, len(LEVELS)) and np.isfinite(out).all()
    assert (np.diff(out, axis=2) >= -1e-3).all()  # quantiles non-crossing (tolerance for float32)
    q, mean = pipe.predict_quantiles([torch.tensor(contexts[0], dtype=torch.float32)], prediction_length=48,
                                     quantile_levels=[0.5])
    assert np.allclose(out[0, :, LEVELS.index(0.5)], mean[0][0].numpy(), rtol=1e-6)


def test_no_cross_origin_information_sharing(pipe, contexts):
    solo = forecast(pipe, contexts[:1], 48, LEVELS, batch_size=1)[0]
    batched = forecast(pipe, contexts, 48, LEVELS, batch_size=4)[0]
    assert np.allclose(solo, batched, rtol=1e-4, atol=1e-2)
    # mutate later origins drastically: earlier prediction in the same batch must not move
    mutated = contexts.copy()
    mutated[1:] = _reshape(mutated[1:])
    batched_mut = forecast(pipe, mutated, 48, LEVELS, batch_size=4)[0]
    assert np.allclose(batched, batched_mut, rtol=1e-4, atol=1e-2)


def test_positive_control_cross_learning_would_leak(pipe, contexts):
    """Sanity: with grouped (cross-learning) attention the same mutation does change the earlier origin,
    so the isolation test above is capable of detecting leakage."""
    import torch
    items = [torch.tensor(c, dtype=torch.float32) for c in contexts]
    mutated = [items[0]] + [torch.tensor(m, dtype=torch.float32) for m in _reshape(contexts[1:])]
    with torch.inference_mode():
        a = pipe.predict(items, prediction_length=48, batch_size=4, cross_learning=True)[0].numpy()
        b = pipe.predict(mutated, prediction_length=48, batch_size=4, cross_learning=True)[0].numpy()
    assert not np.allclose(a, b, rtol=1e-4, atol=1e-2)
