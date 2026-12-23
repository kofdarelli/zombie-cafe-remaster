"""Scripted pixel edits for single HD pictures, named in settings.json under "fix": [...].

Each function gets the finished HD picture and the original (both RGBA uint8 arrays, the HD one N times the size, N = out.shape[1] // orig.shape[1])
and returns the HD picture. They run after every other step, so a re-run never loses them. Ready-made ones:
hd/post.py BUILTIN_FIXES (e.g. no_new_dark_rim). Every use is explained in LOG.md.
"""
import numpy as np


def example_clear_dust(out, orig):
    """EXAMPLE: alpha under 8 becomes 0 (loose dust around a sprite)."""
    out = out.copy()
    out[..., 3][out[..., 3] < 8] = 0
    return out
