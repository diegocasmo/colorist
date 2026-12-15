"""Compile a shot's HLG to SDR color transform into a 3D table."""

import numpy as np


STOPS = (-12, -8, -6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 6)
NEUTRAL = [0.018, 0.029, 0.044, 0.057, 0.076, 0.098, 0.139, 0.193,
           0.272, 0.383, 0.540, 0.721, 0.854, 0.958]
GAMMA = 2.15
RGB_2020_TO_709 = np.array([
    [1.660491, -0.587641, -0.072850],
    [-0.124550, 1.132900, -0.008350],
    [-0.018151, -0.100579, 1.118730],
])
RGB_TO_LMS = np.array([
    [0.4122214708, 0.5363325363, 0.0514459929],
    [0.2119034982, 0.6806995451, 0.1073969566],
    [0.0883024619, 0.2817188376, 0.6299787005],
])
ROOT_TO_LAB = np.array([
    [0.2104542553, 0.7936177850, -0.0040720468],
    [1.9779984951, -2.4285922050, 0.4505937099],
    [0.0259040371, 0.7827717662, -0.8086757660],
])
LAB_TO_ROOT = np.linalg.inv(ROOT_TO_LAB)
LMS_TO_RGB = np.linalg.inv(RGB_TO_LMS)


def inverse_hlg(code):
    a = 0.17883277
    b = 1 - 4 * a
    c = 0.5 - a * np.log(4 * a)
    return np.where(code <= 0.5, code * code / 3, (np.exp((code - c) / a) + b) / 12)


def scene(rgb, balance=(0, 0, 0)):
    # Going straight to LMS keeps saturated lights outside Rec.709 until the final fit.
    matrix = RGB_TO_LMS @ RGB_2020_TO_709
    lab = np.cbrt((inverse_hlg(rgb) * np.exp2(balance)) @ matrix.T) @ ROOT_TO_LAB.T
    lightness, a, b = np.moveaxis(lab, -1, 0)
    stops = np.log2(np.maximum(lightness ** 3, 1e-9) / 0.05)
    hue = np.degrees(np.arctan2(b, a)) % 360
    chroma = np.hypot(a, b) / np.maximum(lightness, 0.02)
    return stops, hue, chroma


def smooth(start, end, x):
    t = np.clip((x - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def spline(x, values):
    # Positive harmonic tangents preserve detail without ringing at the shoulder.
    k, v = np.asarray(STOPS), np.asarray(values)
    d = np.diff(v) / np.diff(k)
    if np.any(d <= 0):
        raise ValueError("Tone values must be strictly increasing")
    slopes = np.r_[d[0], 2 * d[1:] * d[:-1] / (d[1:] + d[:-1]), d[-1]]
    i = np.clip(np.searchsorted(k, x, side="right") - 1, 0, len(d) - 1)
    h = k[i + 1] - k[i]
    t = np.clip((x - k[i]) / h, 0, 1)
    return (v[i] + (v[i + 1] - v[i]) * t * t * (3 - 2 * t)
            + h * t * (1 - t) * ((1 - t) * slopes[i] - t * slopes[i + 1]))


def angle(deg):
    return (deg + 180) % 360 - 180


def qualify(key, stops, hue, chroma):
    weight = np.ones_like(hue)
    if "hue" in key:
        center, inside, outside = key["hue"]
        weight *= 1 - smooth(inside, outside, np.abs(angle(hue - center)))
        # Hue is poorly defined in pale fabric and near black.
        weight *= smooth(0.008, 0.055, chroma) * smooth(-7, -3, stops)
    for name, value in (("chroma", chroma), ("stops", stops)):
        if name in key:
            a, b, c, d = key[name]
            weight *= smooth(a, b, value) * (1 - smooth(c, d, value))
    return weight


def fit_gamut(lightness, a, b):
    # Find the sRGB/709 boundary along a constant lightness and hue ray.
    root = lightness[:, None] * LAB_TO_ROOT[:, 0]
    off = a[:, None] * LAB_TO_ROOT[:, 1] + b[:, None] * LAB_TO_ROOT[:, 2]

    def decode(r):
        return (r * r * r) @ LMS_TO_RGB.T

    knee = 0.80
    test = decode(root + off / knee)
    outside = ((test.min(axis=1) < 0) | (test.max(axis=1) > 1))
    if np.any(outside):
        mid, delta = root[outside], off[outside]
        low, high = np.zeros(len(mid)), np.full(len(mid), 1 / knee)
        for _ in range(13):
            ratio = (low + high) * 0.5
            sample = decode(mid + delta * ratio[:, None])
            inside = (sample.min(axis=1) >= 0) & (sample.max(axis=1) <= 1)
            low, high = np.where(inside, ratio, low), np.where(inside, high, ratio)
        u = 1 / np.maximum(low, 1e-7)
        compressed = 1 - (1 - knee) * np.exp((knee - u) / (1 - knee))
        off[outside] *= (compressed * low)[:, None]
    return np.clip(decode(root + off), 0, 1)


def transform(rgb, grade):
    stops, hue, chroma = scene(rgb, grade.get("balance", (0, 0, 0)))
    matte = qualify(grade.get("key", {}), stops, hue, chroma)
    exposure = stops + grade.get("exposure", 0)
    saturation = grade.get("saturation", 1.0) * np.ones_like(chroma)
    rotation = np.zeros_like(hue)
    for band in grade.get("bands", []):
        weight = qualify(band, stops, hue, chroma)
        exposure += weight * band.get("exposure", 0)
        saturation *= 1 + weight * (band.get("saturation", 1) - 1)
        rotation += weight * band.get("rotate", 0)
        if "toward" in band:
            target, fraction = band["toward"]
            rotation += weight * angle(target - hue) * fraction
    tone = spline(exposure, grade.get("tone", NEUTRAL))
    lightness = tone ** (GAMMA / 3)
    hue = np.radians(hue + rotation)
    radius = chroma * saturation * lightness * smooth(-10, -3, stops)
    a, b = radius * np.cos(hue), radius * np.sin(hue)
    for key, intensity in (("shadows", 1 - smooth(0.10, 0.48, tone)),
                           ("lights", smooth(0.33, 0.76, tone))):
        da, db = grade.get(key, (0, 0))
        strength = intensity * smooth(0, 0.15, tone) * (1 - smooth(0.80, 1, tone))
        a += strength * da
        b += strength * db
    linear = fit_gamut(lightness, a, b)
    return np.column_stack((linear ** (1 / GAMMA), matte)).astype("<f4")


def cube(grade, size):
    samples = np.linspace(0, 1, size)
    b, g, r = np.meshgrid(samples, samples, samples, indexing="ij")
    return transform(np.column_stack([v.ravel() for v in (r, g, b)]), grade)
