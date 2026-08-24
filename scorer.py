"""
scorer.py — Conversion score algorithm (0-100).

Formula:
  review_score  (0-50)  — logarithmic scale; more reviews = more active business
  rating_score  (0-35)  — linear from 3.0★; >4★ without web is the ideal prospect
  verified_score (0-15) — Google-verified listing signals real business + budget
"""

import math
from typing import Optional


def calculate_score(
    rating: Optional[float],
    user_ratings: Optional[int],
    verified: bool = False,
) -> float:
    """Returns a float 0-100 representing the likelihood of conversion."""

    # ── Reviews component (0-50 pts) ──────────────────────────────────────────
    count = user_ratings or 0
    if count > 0:
        # log2 scale: 10 reviews ≈ 19 pts, 50 ≈ 32, 100 ≈ 37, 500 ≈ 50
        review_score = min(50.0, math.log2(count + 1) / math.log2(501) * 50)
    else:
        review_score = 0.0

    # ── Rating component (0-35 pts) ───────────────────────────────────────────
    # Gives 0 pts at 3.0★, 17.5 pts at 4.0★, 35 pts at 5.0★
    # Negative scores are clamped to 0 (below 3★ = risky prospect)
    r = rating or 0.0
    if r > 0:
        rating_score = max(0.0, min(35.0, (r - 3.0) / 2.0 * 35.0))
    else:
        rating_score = 0.0

    # ── Verified badge (0-15 pts) ─────────────────────────────────────────────
    verified_score = 15.0 if verified else 0.0

    total = review_score + rating_score + verified_score
    return round(min(100.0, total), 2)
