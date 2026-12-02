"""The atmosphere and the light source of the skyglow model.

Follows Garstang (1986, PASP 98, 364; 1989, PASP 101, 306): an exponential
molecular atmosphere, an exponential aerosol layer whose amount is set by one
clarity parameter K, and a city that sends light upward as a Lambertian part
plus a part that peaks near the horizon. All lengths are kilometres, all
angles radians unless a name says degrees.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]

EARTH_RADIUS_KM = 6371.0088
"""Mean radius of the sphere every distance in the model is measured on."""


@dataclass(frozen=True)
class Atmosphere:
    """A clear, horizontally uniform atmosphere seen from sea level.

    Attributes:
        rayleigh_km: Molecular scattering coefficient at sea level, per km (V band).
        rayleigh_inverse_scale_km: Inverse scale height of the molecules, per km.
        clarity: Garstang's K. 1 is clean air; larger is hazier.
        double_scattering: Weight of the first-order correction for light scattered twice.
    """

    rayleigh_km: float = 1.173e-2
    rayleigh_inverse_scale_km: float = 0.104
    clarity: float = 1.0
    double_scattering: float = 1.0 / 3.0

    @property
    def aerosol_km(self) -> float:
        """Aerosol scattering coefficient at sea level, per km."""
        return 11.11 * self.clarity * self.rayleigh_km

    @property
    def aerosol_inverse_scale_km(self) -> float:
        """Inverse scale height of the aerosol layer, per km. Hazier air sits lower."""
        return 0.657 + 0.059 * self.clarity

    def scattering_per_km(self, height_km: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Molecular and aerosol scattering coefficients at a height above sea level."""
        molecules = self.rayleigh_km * np.exp(-self.rayleigh_inverse_scale_km * height_km)
        aerosol = self.aerosol_km * np.exp(-self.aerosol_inverse_scale_km * height_km)
        return molecules, aerosol

    def vertical_optical_depth(self, height_km: FloatArray) -> FloatArray:
        """Optical depth of the vertical column from sea level up to a height."""
        molecules = self.rayleigh_km * -np.expm1(-self.rayleigh_inverse_scale_km * height_km)
        aerosol = self.aerosol_km * -np.expm1(-self.aerosol_inverse_scale_km * height_km)
        return molecules / self.rayleigh_inverse_scale_km + aerosol / self.aerosol_inverse_scale_km


def rayleigh_phase(cos_angle: FloatArray) -> FloatArray:
    """Molecular phase function per steradian; integrates to 1 over the sphere."""
    return 3.0 * (1.0 + cos_angle**2) / (16.0 * np.pi)


def aerosol_phase(angle: FloatArray) -> FloatArray:
    """Garstang's aerosol phase function per steradian: a strong forward peak, weak backscatter.

    The published coefficients already integrate to 1 over the sphere.
    """
    degrees = np.degrees(angle)
    forward = 7.5 * np.exp(-0.1249 * degrees**2 / (1.0 + 0.04996 * degrees**2))
    side = 1.88 * np.exp(-0.07226 * degrees + 0.0002406 * degrees**2)
    back = 0.025 + 0.015 * np.sin(np.radians(2.25 * degrees - 369.0))
    return np.where(degrees <= 10.0, forward, np.where(degrees <= 124.0, side, back))


@dataclass(frozen=True)
class Emission:
    """How upward intensity varies with zenith angle, relative to straight up.

    Garstang's city: a fraction ``reflected`` of the light leaves the ground as a
    Lambertian reflector, a fraction ``direct`` leaves fixtures just above the
    horizontal. A satellite looking straight down sees the first; most distant
    skyglow comes from the second.
    """

    reflected: float = 0.15
    direct: float = 0.15

    def relative_intensity(self, zenith_angle: FloatArray) -> FloatArray:
        """Intensity toward a zenith angle divided by intensity toward the zenith."""
        lambertian = 2.0 * self.reflected * (1.0 - self.direct)
        return np.cos(zenith_angle) + 0.554 * self.direct * zenith_angle**4 / lambertian
