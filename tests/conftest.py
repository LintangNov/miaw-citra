"""Fixture sintetis bersama untuk unit test miaw-citra."""

from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture
def gradient_bgr_frame() -> np.ndarray:
    """Mengembalikan frame BGR sintetis uint8 (120, 160, 3) dengan gradien terstruktur."""
    height, width = 120, 160
    x = np.linspace(0, 255, width, dtype=np.uint8)
    y = np.linspace(0, 255, height, dtype=np.uint8)
    xv = np.tile(x, (height, 1))
    yv = np.tile(y[:, np.newaxis], (1, width))
    zv = ((xv.astype(np.uint16) + yv.astype(np.uint16)) // 2).astype(np.uint8)
    return np.stack([xv, yv, zv], axis=-1)


@pytest.fixture
def grayscale_frame() -> np.ndarray:
    """Mengembalikan frame grayscale sintetis uint8 (120, 160) berbentuk gradien dan kotak."""
    height, width = 120, 160
    x = np.linspace(20, 235, width, dtype=np.uint8)
    frame = np.tile(x, (height, 1))
    frame[30:90, 50:110] = 40
    frame[45:75, 65:95] = 210
    return frame


@pytest.fixture
def constant_bgr_frame() -> np.ndarray:
    """Mengembalikan frame BGR sintetis uint8 (64, 64, 3) bernilai konstan 128."""
    return np.full((64, 64, 3), 128, dtype=np.uint8)
