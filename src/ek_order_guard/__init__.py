# SPDX-License-Identifier: MIT
"""Ek Order Guard: cross-channel duplicate COD order detection."""

from .core import analyze, load_orders, normalize_phone, score_pair

__version__ = "0.1.0"
__all__ = ["analyze", "load_orders", "normalize_phone", "score_pair", "__version__"]
