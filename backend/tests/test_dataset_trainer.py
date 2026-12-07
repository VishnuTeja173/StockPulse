# ──────────────────────────────────────────────────────────────────────
# Unit Tests – IPO Dataset v5 Model Trainer & Inference Engine
# ──────────────────────────────────────────────────────────────────────

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from services.ipo_dataset_trainer import IpoEvidenceResearchModel


class TestIpoDatasetTrainer:
    def test_dataset_loading_and_counts(self):
        model = IpoEvidenceResearchModel()
        summary = model.get_dataset_summary()
        assert summary["total_companies"] == 211
        assert summary["by_year"][2024] == 90
        assert summary["by_year"][2025] == 104
        assert summary["by_year"][2026] == 17
        assert summary["leakage_controls"]["historical_leakage_allowed"] is False
        assert summary["leakage_controls"]["outcome_features_allowed"] is False
        assert summary["leakage_controls"]["null_to_zero_forbidden"] is True

    def test_missing_data_rule_and_insufficient_data_status(self):
        model = IpoEvidenceResearchModel()
        # For a company with pending primary document extraction:
        # Confidence must be < 40 and status must be INSUFFICIENT DATA
        assessment = model.analyze_company("IPO2024_001")
        assert assessment["company"] == "Unimech Aerospace"
        assert assessment["research_status"] == "INSUFFICIENT DATA"
        assert assessment["scores"]["confidence"] < 40.0
        assert len(assessment["missing_information"]) > 0

    def test_structured_json_schema_compliance(self):
        model = IpoEvidenceResearchModel()
        assessment = model.analyze_company("IPO2024_002")
        required_keys = [
            "company", "decision_date", "business", "financials",
            "calculated_metrics", "ipo", "governance", "risks",
            "scores", "research_status", "critical_risk_override",
            "evidence", "missing_information"
        ]
        for key in required_keys:
            assert key in assessment, f"Missing key {key} in structured assessment output"

        score_keys = [
            "fundamental_quality", "business_quality", "governance",
            "valuation", "ipo_quality", "risk", "confidence",
            "moat", "final_research_score", "investment_setup_score"
        ]
        for skey in score_keys:
            assert skey in assessment["scores"], f"Missing score {skey} in scores dict"
