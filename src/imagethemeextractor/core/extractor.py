"""Tri-axis perceptual color palette extraction from photographs."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from imagethemeextractor.core.color_space import (
    oklab_to_oklch,
    oklab_to_srgb,
    oklch_to_srgb_gamut_mapped,
    srgb_to_oklab,
)
from imagethemeextractor.core.models import ExtractionConfig, ExtractionDriver, PaletteResult, RGB, ThemeBias


def load_image_pixels(
    source: Path | str | Image.Image, max_dim: int = 200, *, keep_mask: Image.Image | None = None
) -> np.ndarray:
    """Sample RGB pixels. A display-oriented L mask includes pixels with nonzero values."""
    if isinstance(source, Image.Image):
        img = ImageOps.exif_transpose(source)
    else:
        with Image.open(source) as opened:
            img = ImageOps.exif_transpose(opened)

    if img.mode != "RGB":
        img = img.convert("RGB")
    if keep_mask is not None:
        if keep_mask.size != img.size or keep_mask.mode != "L":
            raise ValueError("Expected an L mask matching the display-oriented image size")
        bounds = keep_mask.getbbox()
        if bounds is None:
            raise ValueError("The mask excludes every pixel")
        # Select before reducing the sample so background colors cannot bleed
        # across the silhouette during thumbnail interpolation.
        included = np.asarray(keep_mask.crop(bounds)) != 0
        pixels = np.asarray(img.crop(bounds))[included]
        limit = max_dim * max_dim
        if len(pixels) > limit:
            rng = np.random.default_rng(42)
            return pixels[rng.choice(len(pixels), size=limit, replace=False)]
        return pixels
    img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    arr = np.asarray(img, dtype=np.uint8)
    return arr.reshape(-1, 3)


def _kmeans_oklab(
    pixels_lab: np.ndarray,
    k_clusters: int,
    seed: int = 42,
    max_iter: int = 25,
) -> tuple[np.ndarray, np.ndarray]:
    """Run deterministic K-Means++ in OKLab space, returning (centers_lab, cluster_weights)."""
    n_pixels = len(pixels_lab)
    if n_pixels == 0:
        raise ValueError("Cannot cluster empty pixel array")

    unique_colors, inverse_idx, counts = np.unique(
        np.round(pixels_lab, 5), axis=0, return_inverse=True, return_counts=True
    )
    if len(unique_colors) <= k_clusters:
        weights = counts.astype(np.float64) / float(n_pixels)
        order = np.argsort(-weights)
        return unique_colors[order], weights[order]

    # Sample if very dense (already thumbnailed <= 40k pixels, fast in NumPy)
    rng = np.random.default_rng(seed)

    # K-Means++ initialization
    centers = np.empty((k_clusters, 3), dtype=np.float64)
    first_idx = int(rng.integers(0, n_pixels))
    centers[0] = pixels_lab[first_idx]
    min_sq_dist = np.sum((pixels_lab - centers[0]) ** 2, axis=1)

    for c_idx in range(1, k_clusters):
        total_dist = float(np.sum(min_sq_dist))
        if total_dist <= 1e-12:
            pick = int(rng.integers(0, n_pixels))
        else:
            probs = min_sq_dist / total_dist
            pick = int(rng.choice(n_pixels, p=probs))
        centers[c_idx] = pixels_lab[pick]
        sq_dist = np.sum((pixels_lab - centers[c_idx]) ** 2, axis=1)
        min_sq_dist = np.minimum(min_sq_dist, sq_dist)

    labels = np.zeros(n_pixels, dtype=np.int32)
    for _ in range(max_iter):
        # Compute squared distances (n_pixels x k_clusters)
        dists = np.sum((pixels_lab[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels

        new_centers = np.empty_like(centers)
        for c_idx in range(k_clusters):
            mask = labels == c_idx
            if np.any(mask):
                new_centers[c_idx] = pixels_lab[mask].mean(axis=0)
            else:
                # Re-seed empty cluster to farthest pixel
                furthest = int(np.argmax(np.min(dists, axis=1)))
                new_centers[c_idx] = pixels_lab[furthest]
        if np.allclose(new_centers, centers, atol=1e-5):
            centers = new_centers
            break
        centers = new_centers

    counts_final = np.bincount(labels, minlength=k_clusters).astype(np.float64)
    non_empty = counts_final > 0
    centers = centers[non_empty]
    weights = counts_final[non_empty] / float(n_pixels)
    return centers, weights


def _pad_palette_colors(colors: list[RGB], prominences: list[float], target_count: int) -> tuple[list[RGB], list[float]]:
    """Pad palette to target_count via smooth OKLCH lightness steps when image has too few unique colors."""
    if len(colors) >= target_count:
        return colors[:target_count], prominences[:target_count]

    base_rgb = colors[0]
    base_lch = oklab_to_oklch(srgb_to_oklab(np.array(base_rgb, dtype=np.uint8)))
    L0, C0, H0 = float(base_lch[0]), float(base_lch[1]), float(base_lch[2])

    existing = set(colors)
    padded_colors = list(colors)
    padded_prom = list(prominences)

    step = 0
    while len(padded_colors) < target_count:
        step += 1
        offset = 0.14 * ((step + 1) // 2) * (1 if step % 2 == 1 else -1)
        candidate_l = max(0.08, min(0.92, L0 + offset))
        candidate = oklch_to_srgb_gamut_mapped(candidate_l, C0, H0)
        if candidate in existing:
            candidate_l = max(
                0.06,
                min(0.94, 0.06 + 0.88 * (len(padded_colors) / max(1, target_count - 1))),
            )
            candidate = oklch_to_srgb_gamut_mapped(candidate_l, max(0.02, C0), H0)
        if candidate in existing:
            # Deterministic fallback sweep across lightness and subtle hue/chroma offsets
            for probe in range(1, 64):
                probe_l = 0.04 + 0.92 * ((probe * 7 % 29) / 28.0)
                probe_c = max(0.015, C0 + 0.02 * (probe // 29))
                probe_h = H0 + 0.35 * (probe // 10)
                probe_rgb = oklch_to_srgb_gamut_mapped(probe_l, probe_c, probe_h)
                if probe_rgb not in existing:
                    candidate = probe_rgb
                    break
        existing.add(candidate)
        padded_colors.append(candidate)
        padded_prom.append(0.0)

    return padded_colors, padded_prom


def extract_palette(
    source: Path | str | Image.Image,
    config: ExtractionConfig,
    locked_colors: dict[int, RGB] | None = None,
    *,
    keep_mask: Image.Image | None = None,
) -> PaletteResult:
    """Extract a calibrated color theme using Dominant / Disparate / Gradient weights."""
    valid_locked: dict[int, RGB] = {
        idx: (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        for idx, rgb in (locked_colors or {}).items()
        if 0 <= idx < config.num_colors
    }
    if len(valid_locked) == config.num_colors:
        return PaletteResult(
            raw_colors=[valid_locked[i] for i in range(config.num_colors)],
            prominences=[0.0] * config.num_colors,
            config=config,
        )

    pixels_rgb = load_image_pixels(source, keep_mask=keep_mask)
    pixels_lab = srgb_to_oklab(pixels_rgb)

    weights_cfg = config.weights.normalized()
    w_dom = weights_cfg.dominant
    w_disp = weights_cfg.disparate
    w_grad = weights_cfg.gradient

    m_clusters = min(64, max(28, config.num_colors * 6))
    centers_lab, cluster_weights = _kmeans_oklab(pixels_lab, k_clusters=m_clusters, seed=config.seed)

    # Convert candidate centers to sRGB and deduplicate identical quantized colors
    centers_rgb = oklab_to_srgb(centers_lab)
    merged_weights: dict[RGB, float] = {}
    for rgb_arr, w in zip(centers_rgb, cluster_weights):
        key = (int(rgb_arr[0]), int(rgb_arr[1]), int(rgb_arr[2]))
        merged_weights[key] = merged_weights.get(key, 0.0) + float(w)

    cand_rgbs = list(merged_weights.keys())
    cand_weights = np.array([merged_weights[c] for c in cand_rgbs], dtype=np.float64)
    cand_lab = srgb_to_oklab(np.array(cand_rgbs, dtype=np.uint8))
    cand_lch = oklab_to_oklch(cand_lab)
    cand_L = cand_lch[:, 0]
    cand_C = cand_lch[:, 1]
    cand_H = cand_lch[:, 2]

    n_cand = len(cand_rgbs)
    need_count = config.num_colors - len(valid_locked)
    if not valid_locked and n_cand < config.num_colors:
        order = np.argsort(-cand_weights)
        ordered_rgbs = [cand_rgbs[i] for i in order]
        ordered_prom = [float(cand_weights[i]) for i in order]
        padded_rgbs, padded_prom = _pad_palette_colors(ordered_rgbs, ordered_prom, config.num_colors)
        return PaletteResult(raw_colors=padded_rgbs, prominences=padded_prom, config=config)

    # Normalized perceptual & frequency features
    log_freq = np.log1p(cand_weights * 200.0)
    max_log = float(np.max(log_freq)) if float(np.max(log_freq)) > 1e-12 else 1.0
    norm_freq = log_freq / max_log

    max_c = float(np.max(cand_C))
    norm_chroma = cand_C / max(max_c, 0.08)
    norm_chroma = np.clip(norm_chroma, 0.0, 1.0)

    # Filter tiny noise clusters when selecting anchor if substantial clusters exist
    non_noise = cand_weights >= 0.002
    if not np.any(non_noise):
        non_noise = np.ones(n_cand, dtype=bool)

    selected: list[int] = []
    selected_mask = np.zeros(n_cand, dtype=bool)

    if valid_locked:
        locked_keys = sorted(valid_locked.keys())
        locked_rgbs = [valid_locked[k] for k in locked_keys]
        ref_lab = srgb_to_oklab(np.array(locked_rgbs, dtype=np.uint8))
        locked_lch = oklab_to_oklch(ref_lab)
        ref_L = locked_lch[:, 0].copy()
        anchor_L = float(locked_lch[0, 0])
        anchor_C = float(locked_lch[0, 1])
        anchor_H = float(locked_lch[0, 2])
    else:
        # Hue-family total weight helps Gradient mode anchor on the richest tonal family
        hue_pairwise = 0.5 * (1.0 + np.cos(cand_H[:, None] - cand_H[None, :]))
        hue_family_weights = np.where(
            cand_C[:, None] < 0.03,
            np.where(cand_C[None, :] < 0.04, cand_weights[None, :], 0.0),
            np.where(hue_pairwise >= 0.80, cand_weights[None, :], 0.0),
        ).sum(axis=1)
        max_hfw = float(np.max(hue_family_weights)) if float(np.max(hue_family_weights)) > 1e-12 else 1.0
        norm_hue_family = hue_family_weights / max_hfw

        anchor_scores = (
            w_dom * norm_freq
            + w_disp * (0.45 * norm_freq + 0.55 * norm_chroma)
            + w_grad * (0.45 * norm_freq + 0.55 * norm_hue_family)
        )
        if config.theme_bias is ThemeBias.LIGHT:
            anchor_scores = anchor_scores + 0.65 * cand_L - 0.10 * norm_chroma
        elif config.theme_bias is ThemeBias.DARK:
            anchor_scores = anchor_scores + 0.65 * (1.0 - cand_L) - 0.10 * norm_chroma
        anchor_scores = np.where(non_noise, anchor_scores, anchor_scores - 10.0)
        anchor_idx = int(np.argmax(anchor_scores))

        selected.append(anchor_idx)
        selected_mask[anchor_idx] = True
        ref_lab = cand_lab[anchor_idx : anchor_idx + 1].copy()
        ref_L = np.array([float(cand_L[anchor_idx])], dtype=np.float64)
        anchor_L = float(cand_L[anchor_idx])
        anchor_C = float(cand_C[anchor_idx])
        anchor_H = float(cand_H[anchor_idx])

    # Gradient reference bounds around the anchor hue neighborhood
    hue_sim_all = 0.5 * (1.0 + np.cos(cand_H - anchor_H))
    if anchor_C < 0.03:
        # Achromatic anchor -> reward low-chroma neutral tonal ramp
        hue_sim_all = 1.0 - norm_chroma
    hue_sim_sharp = np.power(np.clip(hue_sim_all, 0.0, 1.0), 1.5)

    hue_neighbors = hue_sim_all >= 0.72
    if np.sum(hue_neighbors) >= config.num_colors:
        L_min = float(np.min(cand_L[hue_neighbors]))
        L_max = float(np.max(cand_L[hue_neighbors]))
    else:
        L_min = float(np.min(cand_L))
        L_max = float(np.max(cand_L))
    if L_max - L_min < 0.15:
        L_min = max(0.05, anchor_L - 0.25)
        L_max = min(0.95, anchor_L + 0.25)
    target_L_slots = np.linspace(L_min, L_max, config.num_colors)

    steps_needed = need_count if valid_locked else (config.num_colors - 1)
    for _ in range(steps_needed):
        remaining = np.where(~selected_mask)[0]
        if len(remaining) == 0:
            break

        dist_to_ref = np.linalg.norm(cand_lab[remaining, None, :] - ref_lab[None, :, :], axis=2)
        min_dists = np.min(dist_to_ref, axis=1)
        min_dL = np.min(np.abs(cand_L[remaining, None] - ref_L[None, :]), axis=1)

        max_min_d = float(np.max(min_dists))
        norm_min_d = min_dists / max(max_min_d, 1e-6)
        max_min_dL = float(np.max(min_dL))
        norm_min_dL = min_dL / max(max_min_dL, 1e-6)

        # Dominant score: favor high cluster frequency while avoiding near-duplicates
        score_dom = norm_freq[remaining] * np.clip((min_dists - 0.02) / 0.12, 0.0, 1.0)

        # Disparate score: maximize perceptual spread + lightness contrast + chroma
        speckle_penalty = np.where(cand_weights[remaining] >= 0.0015, 1.0, 0.55)
        score_disp = (
            0.50 * norm_min_d
            + 0.22 * norm_min_dL
            + 0.18 * norm_chroma[remaining]
            + 0.10 * norm_freq[remaining]
        ) * speckle_penalty

        # Gradient score: hue cohesion around anchor + filling uncovered lightness steps
        span = max(0.15, L_max - L_min)
        cover_tol = max(0.04, 0.45 * span / max(1, config.num_colors - 1))
        slot_gaps = np.min(np.abs(target_L_slots[:, None] - ref_L[None, :]), axis=1)
        uncovered_slots = target_L_slots[slot_gaps >= cover_tol]
        if len(uncovered_slots) == 0:
            uncovered_slots = np.array([target_L_slots[int(np.argmax(slot_gaps))]])
        dist_to_slot = np.min(np.abs(cand_L[remaining, None] - uncovered_slots[None, :]), axis=1)
        lightness_step_score = np.exp(-((dist_to_slot / (0.35 * span)) ** 2))
        distinct_factor = np.minimum(1.0, min_dists / 0.045)
        score_grad = (0.70 * hue_sim_sharp[remaining] + 0.30 * lightness_step_score) * distinct_factor

        total_score = w_dom * score_dom + w_disp * score_disp + w_grad * score_grad
        if config.theme_bias is ThemeBias.LIGHT:
            if float(np.max(ref_L)) < 0.70:
                total_score = total_score + 0.60 * cand_L[remaining]
            elif float(np.min(ref_L)) > 0.45:
                total_score = total_score + 0.45 * (1.0 - cand_L[remaining])
            else:
                total_score = total_score + 0.40 * cand_L[remaining]
        elif config.theme_bias is ThemeBias.DARK:
            if float(np.min(ref_L)) > 0.35:
                total_score = total_score + 0.60 * (1.0 - cand_L[remaining])
            elif float(np.max(ref_L)) < 0.65:
                total_score = total_score + 0.45 * cand_L[remaining]
            else:
                total_score = total_score + 0.40 * (1.0 - cand_L[remaining])
        total_score = np.where(min_dists < 0.015, total_score - 1e6, total_score)

        best_local = int(np.argmax(total_score))
        best_idx = int(remaining[best_local])
        selected.append(best_idx)
        selected_mask[best_idx] = True
        ref_lab = np.vstack([ref_lab, cand_lab[best_idx : best_idx + 1]])
        ref_L = np.append(ref_L, cand_L[best_idx])

    # Sort newly selected candidates consistently
    if w_grad >= w_dom and w_grad >= w_disp:
        selected.sort(key=lambda idx: float(cand_L[idx]))
    else:
        selected.sort(key=lambda idx: -float(cand_weights[idx]))

    chosen_rgbs = [cand_rgbs[idx] for idx in selected]
    chosen_prom = [float(cand_weights[idx]) for idx in selected]

    if not valid_locked:
        return PaletteResult(raw_colors=chosen_rgbs, prominences=chosen_prom, config=config)

    if len(chosen_rgbs) < need_count:
        seed_rgbs = chosen_rgbs if chosen_rgbs else [valid_locked[min(valid_locked.keys())]]
        seed_prom = chosen_prom if chosen_prom else [0.0]
        padded_rgbs, padded_prom = _pad_palette_colors(seed_rgbs, seed_prom, need_count + (0 if chosen_rgbs else 1))
        if not chosen_rgbs:
            padded_rgbs = padded_rgbs[1:]
            padded_prom = padded_prom[1:]
        chosen_rgbs, chosen_prom = padded_rgbs[:need_count], padded_prom[:need_count]

    final_colors: list[RGB] = []
    final_prominences: list[float] = []
    open_iter = iter(zip(chosen_rgbs, chosen_prom))
    for slot in range(config.num_colors):
        if slot in valid_locked:
            final_colors.append(valid_locked[slot])
            final_prominences.append(0.0)
        else:
            rgb_val, prom_val = next(open_iter)
            final_colors.append(rgb_val)
            final_prominences.append(prom_val)

    return PaletteResult(raw_colors=final_colors, prominences=final_prominences, config=config)


def run_extraction(
    source: Path | str | Image.Image,
    config: ExtractionConfig,
    locked_colors: dict[int, RGB] | None = None,
    *,
    keep_mask: Image.Image | None = None,
) -> PaletteResult:
    """Extract with the driver in `config`: balance (`extract_palette`) or slots.

    Slot-driven results (slots and terminal) carry `roles`, one per color in swatch order;
    locks pin that slot's color.
    """
    if config.driver is ExtractionDriver.TERMINAL:
        from imagethemeextractor.core.slot_extraction import extract_terminal_slots
        from imagethemeextractor.core.theme_roles import TERMINAL_ROLES

        term = extract_terminal_slots(
            source,
            config.theme_bias,
            weights=config.weights,
            keep_mask=keep_mask,
            seed=config.seed,
            locked=locked_colors,
        )
        colors = [s.rgb for s in term.slot_colors()]
        return PaletteResult(raw_colors=colors, prominences=[0.0] * len(colors), config=config, roles=TERMINAL_ROLES)
    if config.driver is not ExtractionDriver.SLOTS:
        return extract_palette(source, config, locked_colors, keep_mask=keep_mask)
    from imagethemeextractor.core.slot_extraction import extract_ui_slots

    slots = extract_ui_slots(
        source,
        config.num_colors,
        config.theme_bias,
        weights=config.weights,
        keep_mask=keep_mask,
        seed=config.seed,
        locked=locked_colors,
    )
    return PaletteResult(
        raw_colors=list(slots.colors),
        prominences=[0.0] * len(slots.colors),
        config=config,
        roles=tuple(slots.roles),
    )
