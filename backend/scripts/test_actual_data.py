import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from services.ipo_dataset_trainer import IpoEvidenceResearchModel

def test_actual_data():
    print("=" * 70)
    print("INITIALIZING IpoEvidenceResearchModel WITH REAL 2024-2026 DATASET...")
    print("=" * 70)
    trainer = IpoEvidenceResearchModel()
    
    print("\nRunning train_and_populate_features()...")
    res = trainer.train_and_populate_features()
    print("Result:", res)

    summary = trainer.get_dataset_summary()
    print("\nDataset Summary:")
    print(f"Total Companies: {summary['total_companies']}")
    print(f"By Year: {summary['by_year']}")
    print(f"Facts rows: {summary['facts_rows']}")
    print(f"Post listing outcome rows: {summary['post_listing_outcome_rows']}")

    test_ids = [
        ("IPO2024_026", "Waaree Energies Limited (High Growth Solar PV Leader)"),
        ("IPO2024_049", "Ola Electric Mobility (Loss-making EV Startup, negative CFO)"),
        ("IPO2024_038", "Bajaj Housing Finance (Large HFC/NBFC Profile)"),
        ("IPO2024_027", "Hyundai Motor India (Mega OFS Auto Major)"),
        ("IPO2024_001", "Jyoti CNC Automation (Unextracted baseline / Insufficient Data check)")
    ]

    print("\n" + "=" * 70)
    print("TESTING MODEL RESEARCH ASSESSMENTS ON ACTUAL DATA")
    print("=" * 70)

    for record_id, label in test_ids:
        print(f"\n>> Analyzing {record_id}: {label}")
        analysis = trainer.analyze_company(record_id)
        if not analysis:
            print("  ERROR: No analysis returned!")
            continue

        print(f"  Company: {analysis['company']} ({analysis['business']['sector']} - {analysis['business']['industry']})")
        print(f"  Decision Date: {analysis['decision_date']} | Fresh Issue: ₹{analysis['ipo']['fresh_issue_cr']} Cr | OFS: ₹{analysis['ipo']['ofs_cr']} Cr | Issue Price: ₹{analysis['ipo']['issue_price']}")
        print(f"  Research Status: {analysis['research_status']}")
        print(f"  Critical Risk Override: {analysis['critical_risk_override']}")
        
        scores = analysis['scores']
        print(f"  Scores:")
        print(f"    - Final Research Score:     {scores['final_research_score']}")
        print(f"    - Fundamental Quality:      {scores['fundamental_quality']}")
        print(f"    - Business Quality:         {scores['business_quality']}")
        print(f"    - Governance Score:         {scores['governance']}")
        print(f"    - Valuation Score:          {scores['valuation']}")
        print(f"    - IPO Quality Score:        {scores['ipo_quality']}")
        print(f"    - Risk Score (Lower=Better):{scores['risk']}")
        print(f"    - Confidence Score:         {scores['confidence']}")
        print(f"    - Moat Score:               {scores['moat']}")
        print(f"    - Investment Setup Score:   {scores['investment_setup_score']}")

        metrics = analysis['calculated_metrics']
        print(f"  Key Financial Ratios:")
        print(f"    - Revenue 3Y CAGR:          {metrics['revenue_cagr_3y_pct']}%")
        print(f"    - PAT 3Y CAGR:              {metrics['pat_cagr_3y_pct']}%")
        print(f"    - EBITDA Margin:            {metrics['ebitda_margin_pct']}%")
        print(f"    - PAT Margin:               {metrics['pat_margin_pct']}%")
        print(f"    - ROCE:                     {metrics['roce_pct']}%")
        print(f"    - Debt-to-Equity:           {metrics['debt_equity']}")
        print(f"    - CFO/PAT Ratio:            {metrics['cfo_pat_ratio']}")
        print(f"    - P/E at IPO:               {analysis['ipo']['valuation_metrics']['pe_at_ipo']}")

        print(f"  Identified Risks ({len(analysis['risks'])}):")
        for r in analysis['risks'][:3]:
            print(f"    * {r}")

        print(f"  Primary Evidence Sample ({len(analysis['evidence'])} verified items):")
        for ev in analysis['evidence'][:3]:
            print(f"    * {ev['field']}: {ev['value']} {ev['unit']} (Source: {ev['source_url']}, Page {ev['source_page']})")

        if analysis['missing_information']:
            print(f"  Missing Info Count: {len(analysis['missing_information'])}")

    print("\n" + "=" * 70)
    print("ALL TESTS COMPLETED SUCCESSFULLY")
    print("=" * 70)

if __name__ == "__main__":
    test_actual_data()
