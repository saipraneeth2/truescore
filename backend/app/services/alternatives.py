"""Better options: same-category products, scored by the same method, that out-score
the current one."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models import Product, ScoreRecord
from app.scoring.config import ScoringConfig
from app.services.scoring import current_score, current_scores, product_query


@dataclass(frozen=True)
class Alternative:
    product: Product
    record: ScoreRecord
    delta: int | None
    reason: str
    reason_key: str | None


def _sub_scores(payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    items: Sequence[Mapping[str, Any]] = payload.get("subScores", [])
    return {str(item["key"]): item for item in items}


def biggest_advantage(current: Mapping[str, Any], alternative: Mapping[str, Any]) -> tuple[str, str | None]:
    """The sub-score that adds the most weighted points to the alternative over the
    current product, phrased for the user, and its key."""
    mine = _sub_scores(current)
    best: tuple[float, str, str] | None = None
    for key, theirs in _sub_scores(alternative).items():
        their_score = theirs.get("score")
        weight = float(theirs.get("weight", 0.0))
        if their_score is None or weight <= 0:
            continue
        label = str(theirs["label"])
        lowered = label[:1].lower() + label[1:]
        own = mine.get(key, {}).get("score")
        if own is None:
            gain = weight * float(their_score)
            text = f"Has {lowered} data ({float(their_score):.0f}/100); this product has none"
        else:
            gain = weight * (float(their_score) - float(own))
            text = f"Better {lowered} ({float(their_score):.0f} vs {float(own):.0f})"
        if best is None or gain > best[0]:
            best = (gain, text, key)
    if best is None or best[0] <= 0:
        score = alternative.get("trueScore")
        return f"Higher overall TrueScore ({score})", None
    return best[1], best[2]


def find_alternatives(
    session: Session, product: Product, config: ScoringConfig, limit: int
) -> tuple[ScoreRecord, list[Alternative]]:
    """Up to ``limit`` products in the same category and subcategory, scored by the
    same method, with a TrueScore above the current product's, best first. Scores from
    different methods (full food vs label-only) are not comparable, so they never meet
    here. When the current product has no score, every scored peer qualifies and the
    delta is None."""
    current = current_score(session, product, config)
    peers = list(
        session.scalars(
            product_query().where(
                Product.category == product.category,
                Product.subcategory == product.subcategory,
                Product.id != product.id,
            )
        )
    )
    records = current_scores(session, peers, config)
    ranked: list[tuple[Product, ScoreRecord, int]] = []
    method = current.payload.get("adapter")
    for peer in peers:
        score = records[peer.id].true_score
        if score is None or records[peer.id].payload.get("adapter") != method:
            continue
        if current.true_score is not None and score <= current.true_score:
            continue
        ranked.append((peer, records[peer.id], score))
    ranked.sort(key=lambda entry: (-entry[2], entry[0].name))

    alternatives = []
    for peer, record, score in ranked[:limit]:
        reason, reason_key = biggest_advantage(current.payload, record.payload)
        delta = None if current.true_score is None else score - current.true_score
        alternatives.append(Alternative(peer, record, delta, reason, reason_key))
    return current, alternatives
