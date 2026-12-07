# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Sector Profiles & Normalization
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, Optional
from services.scoring.base import get_scoring_config


class SectorProfile:
    def __init__(self, name: str, config: Optional[Dict[str, Any]] = None):
        self.name = name
        self.config = config or {}
        self.is_financial = name in ("Banking", "NBFC", "Financial Services", "Insurance")
        self.balance_sheet_de_exempt = self.config.get("balance_sheet_de_exempt", self.is_financial)
        self.default_valuation_metric = self.config.get("default_valuation_metric", "pe")
        self.primary_metrics = self.config.get("primary_metrics", ["P/E", "ROCE", "FCF"])


def get_sector_profile(sector: Optional[str]) -> SectorProfile:
    """
    Get sector profile for specific sector or fallback to general model.
    """
    config = get_scoring_config()
    sector_profiles = config.get("sector_profiles", {})

    if sector and sector in sector_profiles:
        return SectorProfile(sector, sector_profiles[sector])

    # Check for mapping aliases
    if sector:
        for known_sector, p_cfg in sector_profiles.items():
            if known_sector.lower() in sector.lower() or sector.lower() in known_sector.lower():
                return SectorProfile(known_sector, p_cfg)

    # General Non-Financial Model fallback
    return SectorProfile("General Non-Financial", {
        "primary_metrics": ["P/E", "ROCE", "FCF", "Debt/Equity"],
        "default_valuation_metric": "pe",
        "balance_sheet_de_exempt": False,
    })
