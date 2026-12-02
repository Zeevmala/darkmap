"""The point-spread function of skyglow.

``zenith_kernel`` answers: a small patch of ground that shines straight up with
intensity 1 (radiance times area), how bright is the zenith for someone standing
a given distance away? The answer is one line-of-sight integral: walk up the
observer's vertical, and at each height add the light the patch sends there
that the air scatters straight down, dimmed by extinction on the way in and
the way down.

Units: per square kilometre. Radiance (any unit) times area (km²) times the
kernel gives zenith brightness in the same radiance unit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from darkmap.atmosphere import (
    EARTH_RADIUS_KM,
    Atmosphere,
    Emission,
    FloatArray,
    aerosol_phase,
    rayleigh_phase,
)

_HEIGHTS_KM = np.geomspace(1e-4, 120.0, 480)
_PATH_NODES, _PATH_WEIGHTS = np.polynomial.legendre.leggauss(24)
_PATH_NODES = 0.5 * (_PATH_NODES + 1.0)
_PATH_WEIGHTS = 0.5 * _PATH_WEIGHTS


def zenith_kernel(
    distance_km: FloatArray, atmosphere: Atmosphere | None = None, emission: Emission | None = None
) -> FloatArray:
    """Zenith brightness per unit upward intensity, for a sea-level source and observer.

    Args:
        distance_km: Great-circle distances between source and observer, all positive.
        atmosphere: The air. Defaults to Garstang's clear atmosphere, K = 1.
        emission: The source's angular pattern. Defaults to Garstang's city.

    Returns:
        The kernel at each distance, per km².
    """
    air = atmosphere or Atmosphere()
    source = emission or Emission()
    distance = np.asarray(distance_km, dtype=np.float64)
    if np.any(distance <= 0.0):
        raise ValueError("distances must be positive; average over the pixel for a co-located source")

    radius = EARTH_RADIUS_KM
    d = distance.reshape(-1, 1)
    h = _HEIGHTS_KM.reshape(1, -1)
    # Spherical triangle Earth centre - source - scattering point, written with
    # sin²(θ/2) so nearby sources do not lose precision.
    half = np.sin(0.5 * d / radius) ** 2
    slant_sq = h**2 + 4.0 * radius * (radius + h) * half
    slant = np.sqrt(slant_sq)
    cos_emission = (h - 2.0 * (radius + h) * half) / slant
    cos_scatter = -(h + 2.0 * radius * half) / slant
    lit = cos_emission > 0.0  # below this the point is behind the Earth's curve

    t = _PATH_NODES.reshape(1, 1, -1)
    chord = 4.0 * t * (1.0 - t) * radius * (radius + h[..., None]) * half[..., None]
    along = radius + t * h[..., None]
    path_height = (2.0 * radius * t * h[..., None] + (t * h[..., None]) ** 2 - chord) / (
        np.sqrt(np.maximum(along**2 - chord, 0.0)) + radius
    )
    molecules, aerosol = air.scattering_per_km(np.maximum(path_height, 0.0))
    depth_in = slant * np.sum((molecules + aerosol) * _PATH_WEIGHTS, axis=-1)
    depth_down = air.vertical_optical_depth(h)

    molecules_here, aerosol_here = air.scattering_per_km(h)
    scatter_angle = np.arccos(np.clip(cos_scatter, -1.0, 1.0))
    scattered = molecules_here * rayleigh_phase(cos_scatter) + aerosol_here * aerosol_phase(scatter_angle)
    emission_angle = np.arccos(np.clip(cos_emission, 0.0, 1.0))
    depth = depth_in + depth_down
    integrand = np.where(
        lit,
        source.relative_intensity(emission_angle)
        / slant_sq
        * scattered
        * np.exp(-depth)
        * (1.0 + air.double_scattering * depth),
        0.0,
    )
    # Trapezoid in ln(h): the integrand peaks where h is about the distance.
    result: FloatArray = np.trapezoid(integrand * h, np.log(_HEIGHTS_KM), axis=1)
    return result.reshape(distance.shape)


@dataclass(frozen=True)
class KernelTable:
    """The kernel tabulated once, interpolated in log-log space.

    Attributes:
        min_km: Shortest tabulated distance. Closer sources are evaluated here; rasterising
            code averages over the pixel, so this only bounds the sub-pixel sampling.
        max_km: Cut-off. Sources farther away contribute nothing.
    """

    atmosphere: Atmosphere = field(default_factory=Atmosphere)
    emission: Emission = field(default_factory=Emission)
    min_km: float = 0.01
    max_km: float = 300.0
    samples: int = 400
    _log_distance: FloatArray = field(init=False, repr=False, compare=False)
    _log_kernel: FloatArray = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        distances = np.geomspace(self.min_km, self.max_km, self.samples)
        object.__setattr__(self, "_log_distance", np.log(distances))
        object.__setattr__(
            self, "_log_kernel", np.log(zenith_kernel(distances, self.atmosphere, self.emission))
        )

    def __call__(self, distance_km: FloatArray) -> FloatArray:
        """Kernel at the given distances; zero beyond the cut-off."""
        distance = np.asarray(distance_km, dtype=np.float64)
        clipped = np.log(np.clip(distance, self.min_km, self.max_km))
        values = np.exp(np.interp(clipped, self._log_distance, self._log_kernel))
        return np.where(distance <= self.max_km, values, 0.0)
