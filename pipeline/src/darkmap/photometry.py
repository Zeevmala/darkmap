"""Units of sky brightness and the Bortle scale.

Luminance in mcd/m² and surface brightness in V mag/arcsec² are the same
quantity: ``cd/m² = 10.8e4 · 10^(−0.4 · mag)``. Bortle classes are a
naked-eye scale; the thresholds here are the commonly used mapping to zenith
brightness and are a convenience for readers, not a measurement.
"""

from __future__ import annotations

import numpy as np

from darkmap.atmosphere import FloatArray

NATURAL_SKY_MAG = 22.0
"""Zenith brightness of a moonless sky with no artificial light, mag/arcsec².
Falchi et al. (2016) use 174 µcd/m², the same sky."""

_BORTLE_UPPER_MAG = np.array([18.38, 18.94, 19.50, 20.49, 21.69, 21.89, 21.99])
"""Ascending class boundaries: brighter than 18.38 is class 8-9. Darker than 21.99 is class 1,
which is artificial light under 1 % of the natural sky."""


def mag_from_mcd(luminance_mcd_m2: FloatArray) -> FloatArray:
    """Surface brightness in mag/arcsec² from luminance in mcd/m². Luminance must be positive."""
    result: FloatArray = -2.5 * np.log10(np.asarray(luminance_mcd_m2, dtype=np.float64) * 1e-3 / 10.8e4)
    return result


def mcd_from_mag(mag_arcsec2: FloatArray) -> FloatArray:
    """Luminance in mcd/m² from surface brightness in mag/arcsec²."""
    result: FloatArray = 10.8e4 * 10.0 ** (-0.4 * np.asarray(mag_arcsec2, dtype=np.float64)) * 1e3
    return result


NATURAL_SKY_MCD_M2 = float(mcd_from_mag(np.array(NATURAL_SKY_MAG)))
"""The natural sky in mcd/m², from ``NATURAL_SKY_MAG``, so no artificial light reads exactly 22.0."""


def total_mag(artificial_mcd_m2: FloatArray) -> FloatArray:
    """Zenith brightness in mag/arcsec² of the natural sky plus an artificial part in mcd/m²."""
    return mag_from_mcd(np.asarray(artificial_mcd_m2, dtype=np.float64) + NATURAL_SKY_MCD_M2)


def bortle_class(mag_arcsec2: FloatArray) -> FloatArray:
    """Bortle class 1 (darkest) to 8 (city; classes 8 and 9 are not separable by zenith brightness)."""
    brighter_than = np.searchsorted(
        _BORTLE_UPPER_MAG, np.asarray(mag_arcsec2, dtype=np.float64), side="right"
    )
    result: FloatArray = (8 - brighter_than).astype(np.float64)
    return result
