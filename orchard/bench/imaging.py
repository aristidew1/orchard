"""Screenshot comparison: SSIM, pixel difference, mean absolute error and a diff heat map.

Both images are compared at the reference's pixel size. A candidate of another size is resampled
(and the size mismatch is reported: it is itself a fidelity defect). Regions can be masked (status bar,
home indicator) so that system chrome and app content can be scored separately.
LPIPS is optional (needs torch + the `lpips` package) and reported as null when unavailable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

try:
    from skimage.metrics import structural_similarity as _sk_ssim
except ImportError:  # pragma: no cover
    _sk_ssim = None


def _load(path: str | Path) -> Image.Image:
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (0, 0, 0))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB")


def _ssim_gray(a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray]:
    if _sk_ssim is not None:
        score, smap = _sk_ssim(a, b, data_range=255, gaussian_weights=True, sigma=1.5,
                               use_sample_covariance=False, full=True)
        return float(score), smap
    # Fallback: Wang et al. 2004 with an 8x8 uniform window (coarser, documented as such in the result).
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    k = 8
    h, w = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    a, b = a[:h, :w], b[:h, :w]
    A = a.reshape(h // k, k, w // k, k)
    B = b.reshape(h // k, k, w // k, k)
    ma, mb = A.mean((1, 3)), B.mean((1, 3))
    va, vb = A.var((1, 3)), B.var((1, 3))
    cov = ((A - ma[:, None, :, None]) * (B - mb[:, None, :, None])).mean((1, 3))
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    smap = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma ** 2 + mb ** 2 + c1) * (va + vb + c2))
    return float(smap.mean()), np.kron(smap, np.ones((k, k)))


def compare_images(reference: str | Path, candidate: str | Path, diff_out: str | Path | None = None,
                   mask_top_pt: float = 0, mask_bottom_pt: float = 0, scale: float = 3,
                   threshold: int = 24) -> dict[str, Any]:
    ref = _load(reference)
    cand = _load(candidate)
    res: dict[str, Any] = {"reference_size": list(ref.size), "candidate_size": list(cand.size),
                           "size_match": ref.size == cand.size}
    if cand.size != ref.size:
        cand = cand.resize(ref.size, Image.LANCZOS)
    a = np.asarray(ref, dtype=np.int16)
    b = np.asarray(cand, dtype=np.int16)
    h = a.shape[0]
    top = int(round(mask_top_pt * scale))
    bottom = h - int(round(mask_bottom_pt * scale))
    region = slice(top, max(top + 1, bottom))
    a, b = a[region], b[region]
    diff = np.abs(a - b).max(axis=2)
    res["pixel_diff_ratio"] = round(float((diff > threshold).mean()), 5)
    res["mae"] = round(float(np.abs(a - b).mean()), 3)
    gray_a = np.asarray(Image.fromarray(a.astype(np.uint8)).convert("L"))
    gray_b = np.asarray(Image.fromarray(b.astype(np.uint8)).convert("L"))
    score, smap = _ssim_gray(gray_a, gray_b)
    res["ssim"] = round(score, 5)
    res["ssim_impl"] = "skimage-gaussian" if _sk_ssim is not None else "uniform8"
    res["lpips"] = _lpips(reference, candidate)
    if diff_out:
        heat = np.zeros((*diff.shape, 3), dtype=np.uint8)
        base = (gray_a * 0.35).astype(np.uint8)
        heat[..., 0] = np.maximum(base, np.clip(diff * 4, 0, 255)).astype(np.uint8)
        heat[..., 1] = base
        heat[..., 2] = base
        Image.fromarray(heat).save(diff_out, optimize=True)
        res["diff_image"] = str(diff_out)
    return res


_LPIPS_MODEL = None


def _lpips(ref: str | Path, cand: str | Path) -> float | None:
    global _LPIPS_MODEL
    try:
        import lpips  # type: ignore
        import torch  # type: ignore
    except ImportError:
        return None
    if _LPIPS_MODEL is None:
        _LPIPS_MODEL = lpips.LPIPS(net="alex", verbose=False)
    def t(p):
        im = _load(p).resize((402, 874))
        x = torch.from_numpy(np.asarray(im)).permute(2, 0, 1).float()[None] / 127.5 - 1
        return x
    with torch.no_grad():
        return round(float(_LPIPS_MODEL(t(ref), t(cand))), 5)
