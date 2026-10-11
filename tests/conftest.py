import numpy as np
import pandas as pd
import pytest

from gridwatch.config import protocol
from gridwatch.timeline import Timeline


@pytest.fixture(scope="session")
def proto():
    return protocol()


@pytest.fixture(scope="session")
def tl(proto):
    return Timeline(proto)


@pytest.fixture(scope="session")
def synth(tl):
    """Synthetic positive demand on the full grid with daily/weekly structure and noise."""
    g = tl.grid()
    t = np.arange(len(g))
    rng = np.random.default_rng(7)
    y = 50000 + 8000 * np.sin(2 * np.pi * t / 24) + 3000 * np.sin(2 * np.pi * t / 168) + rng.normal(0, 500, len(g))
    return pd.Series(y, index=g, name="y")
