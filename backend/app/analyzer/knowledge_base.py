"""Kural, mevzuat kaynağı ve katkı maddesi JSON dosyalarının yükleyicisi."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas.analysis import SourceReference

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


@dataclass(frozen=True, slots=True)
class KnowledgeBase:
    """Kurallar, kaynaklar ve katkı maddeleri bilgi sistemi verilerini tutar."""

    sources_by_id: dict[str, SourceReference]
    nutrition_claims: dict[str, Any]
    scoring_scales: dict[str, Any]
    categories_by_id: dict[str, dict[str, Any]]
    additives_by_code: dict[str, dict[str, Any]]
    additives_list: list[dict[str, Any]]


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache
def get_knowledge_base() -> KnowledgeBase:
    """JSON tabanlı kuralları ve bilgi sistemini bir kez yükleyip önbelleğe alır."""
    sources_raw = _load_json(_DATA_DIR / "rules" / "sources.json")
    claims_raw = _load_json(_DATA_DIR / "rules" / "nutrition_claims.json")
    categories_raw = _load_json(_DATA_DIR / "rules" / "category_rules.json")
    additives_raw = _load_json(_DATA_DIR / "additives" / "additives.json")

    sources_by_id = {
        item["id"]: SourceReference(**item)
        for item in sources_raw.get("sources", [])
    }

    categories_by_id = {
        cat["id"]: cat for cat in categories_raw.get("categories", [])
    }

    additives_list = additives_raw.get("additives", [])
    additives_by_code = {
        item["code"].upper(): item for item in additives_list
    }

    return KnowledgeBase(
        sources_by_id=sources_by_id,
        nutrition_claims=claims_raw.get("claims", {}),
        scoring_scales=categories_raw.get("scoring_scales", {}),
        categories_by_id=categories_by_id,
        additives_by_code=additives_by_code,
        additives_list=additives_list,
    )
