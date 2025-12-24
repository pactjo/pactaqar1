"""
Seed script for PACT Fees, Performance Waterfall, Contract Agreements, and Legal Appendices
Run this after database tables are created to populate default data.
"""
import os
from datetime import date
from decimal import Decimal

os.environ.setdefault('DATABASE_URL', os.environ.get('DATABASE_URL', ''))

from main import app, db
from models import (
    FeesConfig, PerformanceWaterfall, ContractAgreement, ContractAgreementType,
    LegalAppendix, LegalAppendixType
)

def seed_pact_fees():
    """Seed PACT fee structure as per Section 5.1"""
    fees = [
        {
            'fee_type': 'acquisition_fee',
            'rate': Decimal('1.5'),
            'is_percentage': True,
            'description': '1.5% Acquisition Fee (on entry) - Payable to PACT as investment manager',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'annual_admin_fee',
            'rate': Decimal('1.5'),
            'is_percentage': True,
            'description': '1.5% Annual Administration Fee - Payable to PACT as SPV administrator',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'annual_developer_fee',
            'rate': Decimal('1.5'),
            'is_percentage': True,
            'description': '1.5% Annual Developer Fee - Developer contribution',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'rental_revenue_fee',
            'rate': Decimal('10.0'),
            'is_percentage': True,
            'description': '10% Fee on Collected Rental Revenues',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'exit_fee',
            'rate': Decimal('2.5'),
            'is_percentage': True,
            'description': '2.5% Exit Fee (upon sale)',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'performance_fee',
            'rate': Decimal('7.0'),
            'is_percentage': True,
            'description': '7% Performance Fee (on profitable exits)',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'fee_type': 'transfer_fee',
            'rate': Decimal('2.5'),
            'is_percentage': True,
            'description': '2.5% Secondary-Market Transfer Fee',
            'is_active': True,
            'effective_date': date.today()
        }
    ]
    
    for fee_data in fees:
        existing = FeesConfig.query.filter_by(fee_type=fee_data['fee_type']).first()
        if not existing:
            fee = FeesConfig(**fee_data)
            db.session.add(fee)
            print(f"Added fee: {fee_data['fee_type']}")
        else:
            print(f"Fee already exists: {fee_data['fee_type']}")
    
    db.session.commit()
    print("PACT fees seeded successfully!")

def seed_performance_waterfall():
    """Seed Performance Waterfall tiers as per Section 5.2"""
    tiers = [
        {
            'tier_name': 'Tier 1 - Up to 8% Net IRR',
            'tier_order': 1,
            'irr_min': None,
            'irr_max': Decimal('8.00'),
            'investor_share': Decimal('100.00'),
            'pact_share': Decimal('0.00'),
            'description': '100% to Investors (LP equivalent)',
            'is_active': True
        },
        {
            'tier_name': 'Tier 2 - 8% to 12% IRR',
            'tier_order': 2,
            'irr_min': Decimal('8.00'),
            'irr_max': Decimal('12.00'),
            'investor_share': Decimal('70.00'),
            'pact_share': Decimal('30.00'),
            'description': '70% to Investors, 30% to PACT',
            'is_active': True
        },
        {
            'tier_name': 'Tier 3 - 12% to 15% IRR',
            'tier_order': 3,
            'irr_min': Decimal('12.00'),
            'irr_max': Decimal('15.00'),
            'investor_share': Decimal('50.00'),
            'pact_share': Decimal('50.00'),
            'description': '50% to Investors, 50% to PACT',
            'is_active': True
        },
        {
            'tier_name': 'Tier 4 - Above 20% IRR',
            'tier_order': 4,
            'irr_min': Decimal('20.00'),
            'irr_max': None,
            'investor_share': Decimal('30.00'),
            'pact_share': Decimal('70.00'),
            'description': '30% to Investors, 70% to PACT',
            'is_active': True
        }
    ]
    
    for tier_data in tiers:
        existing = PerformanceWaterfall.query.filter_by(tier_name=tier_data['tier_name']).first()
        if not existing:
            tier = PerformanceWaterfall(**tier_data)
            db.session.add(tier)
            print(f"Added tier: {tier_data['tier_name']}")
        else:
            print(f"Tier already exists: {tier_data['tier_name']}")
    
    db.session.commit()
    print("Performance waterfall seeded successfully!")

def seed_contract_agreements():
    """Seed Contract Architecture - Three Core Agreements as per Section 8"""
    agreements = [
        {
            'agreement_type': ContractAgreementType.PACT_DEVELOPER,
            'name': 'Agreement 1: PACT - Real Estate Developer',
            'version': '1.0',
            'sections': [
                'Definitions',
                'Roles & responsibilities',
                'Project onboarding',
                'SPV creation workflow',
                'Land contribution / ownership transfer',
                'Developer obligations',
                'Construction/operation obligations',
                'Fee contributions (1.5% Developer Admin Fee)',
                'Reporting obligations',
                'Exit restrictions',
                'Confidentiality',
                'Indemnification',
                'Dispute resolution (arbitration)'
            ],
            'covenants': [
                'Accuracy of disclosures',
                'No related-party transactions without approval',
                'No unilateral SPV exit',
                'Compliance with escrow'
            ],
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'agreement_type': ContractAgreementType.PACT_INVESTOR,
            'name': 'Agreement 2: PACT - Investor',
            'version': '1.0',
            'sections': [
                'Eligibility representations',
                'KYC/AML compliance',
                'Subscription method',
                'Escrow payment instructions',
                'Risk disclosures',
                'No guarantees of return',
                'Share issuance process',
                'Distributions',
                'Transfer rights and restrictions',
                'Fee disclosures',
                'Performance waterfall',
                'Governance rights (vote, information)',
                'Waivers & indemnities',
                'Arbitration/jurisdiction'
            ],
            'covenants': [],
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'agreement_type': ContractAgreementType.INVESTOR_DEVELOPER,
            'name': 'Agreement 3: Investor - Real Estate Developer (Shareholder Agreement)',
            'version': '1.0',
            'sections': [
                'Voting rights',
                'Class A/B share descriptions',
                'ROFR / Tag-along / Drag-along',
                'Dilution rules',
                'Anti-dilution protection (basic)',
                'Developer obligations',
                'Project disclosures',
                'Exit mechanisms',
                'Dividend policy',
                'Shareholder registry rules',
                'Dispute resolution'
            ],
            'covenants': [],
            'is_active': True,
            'effective_date': date.today()
        }
    ]
    
    for agmt_data in agreements:
        existing = ContractAgreement.query.filter_by(agreement_type=agmt_data['agreement_type']).first()
        if not existing:
            agmt = ContractAgreement(**agmt_data)
            db.session.add(agmt)
            print(f"Added agreement: {agmt_data['name']}")
        else:
            print(f"Agreement already exists: {agmt_data['name']}")
    
    db.session.commit()
    print("Contract agreements seeded successfully!")

def seed_legal_appendices():
    """Seed Legal Appendices A-G as per Section 11"""
    appendices = [
        {
            'appendix_type': LegalAppendixType.APPENDIX_A,
            'title': 'Appendix A - Fee Sheet',
            'content': '''PACT Fee Sheet (All percentages + examples)

1. Acquisition Fee: 1.5% on entry
   Example: $100,000 investment = $1,500 fee

2. Annual Administration Fee: 1.5% per year
   Example: $100,000 investment = $1,500/year

3. Annual Developer Fee: 1.5% per year
   Example: Contributed by developer

4. Rental Revenue Fee: 10% of collected rents
   Example: $10,000 rental income = $1,000 fee

5. Exit Fee: 2.5% upon sale
   Example: $150,000 sale = $3,750 fee

6. Performance Fee: 7% on profitable exits
   Example: $50,000 profit = $3,500 fee

7. Transfer Fee: 2.5% on secondary market
   Example: $100,000 transfer = $2,500 fee''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_B,
            'title': 'Appendix B - IRR Calculation Method',
            'content': '''IRR Calculation Principles:

- IRR measured net of all costs, fees, and expenses
- Calculated at project exit
- Verified by independent auditor (or SPV auditor)
- Distributed according to performance waterfall tiers
- Disputes resolved by arbitration

Formula: NPV = Sum of [Cash Flow / (1 + IRR)^t] = 0

Where:
- NPV = Net Present Value
- Cash Flow = Net cash flow at time t
- IRR = Internal Rate of Return
- t = Time period''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_C,
            'title': 'Appendix C - Sample SPV Term Sheet',
            'content': '''SPV Term Sheet Template

1. SPV Name: [Property Name] Holdings Ltd
2. Jurisdiction: [Country/State]
3. Total Share Capital: [Amount]
4. Share Classes: Class A (Investor), Class B (Developer)
5. Minimum Investment: [Amount]
6. Target IRR: [X]%
7. Investment Term: [X] months/years
8. Exit Strategy: [Sale/Refinance/Hold]
9. Distribution Schedule: Quarterly
10. Governance: Board of Directors appointed by PACT''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_D,
            'title': 'Appendix D - Escrow Agreement Template',
            'content': '''Escrow Agreement Framework

1. Escrow Agent: [Licensed Institution]
2. Escrow Account: Segregated client account
3. Release Conditions:
   - KYC/AML verification complete
   - Subscription agreement signed
   - Minimum funding threshold reached
4. Refund Terms: Full refund if threshold not met
5. Timeline: [X] business days for processing
6. Fees: Covered by platform fee''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_E,
            'title': 'Appendix E - KYC/AML Requirements',
            'content': '''KYC/AML Documentation Requirements

Individual Investors:
1. Government-issued photo ID (passport/national ID)
2. Proof of address (utility bill, bank statement - within 3 months)
3. Source of funds declaration
4. Accredited investor certification (if applicable)
5. Tax identification number

Corporate Investors:
1. Certificate of Incorporation
2. Memorandum & Articles of Association
3. Register of Directors
4. Ultimate Beneficial Owners (UBO) documentation
5. Board Resolution authorizing investment
6. AML/CFT policy declaration''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_F,
            'title': 'Appendix F - Developer Disclosure Checklist',
            'content': '''Developer Disclosure Requirements

Property Information:
[ ] Property title/deed
[ ] Land survey/plot plan
[ ] Zoning compliance certificate
[ ] Building permits
[ ] Environmental assessments

Financial Information:
[ ] Project budget breakdown
[ ] Funding sources
[ ] Revenue projections
[ ] Historical financials (if applicable)

Legal Information:
[ ] Corporate registration documents
[ ] Litigation history
[ ] Regulatory compliance certificates
[ ] Insurance policies

Developer Background:
[ ] Track record of completed projects
[ ] Key personnel CVs
[ ] Reference letters
[ ] Credit reports''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        },
        {
            'appendix_type': LegalAppendixType.APPENDIX_G,
            'title': 'Appendix G - Investor Risk Disclosure Statement',
            'content': '''INVESTOR RISK DISCLOSURE STATEMENT

IMPORTANT: Please read carefully before investing.

1. CAPITAL RISK: Your capital is at risk. You may lose some or all of your investment.

2. ILLIQUIDITY RISK: Real estate investments are illiquid. You may not be able to sell your shares quickly.

3. NO GUARANTEED RETURNS: Past performance is not indicative of future results. There is no guarantee of returns.

4. MARKET RISK: Property values can fluctuate based on market conditions.

5. REGULATORY RISK: Changes in laws and regulations may affect your investment.

6. CURRENCY RISK: For international investments, currency fluctuations may impact returns.

7. CONCENTRATION RISK: Investing in a single property concentrates risk.

8. DEVELOPER RISK: Project success depends on developer performance.

By proceeding, you acknowledge that you have read, understood, and accept these risks.''',
            'version': '1.0',
            'is_active': True,
            'effective_date': date.today()
        }
    ]
    
    for app_data in appendices:
        existing = LegalAppendix.query.filter_by(appendix_type=app_data['appendix_type']).first()
        if not existing:
            appendix = LegalAppendix(**app_data)
            db.session.add(appendix)
            print(f"Added appendix: {app_data['title']}")
        else:
            print(f"Appendix already exists: {app_data['title']}")
    
    db.session.commit()
    print("Legal appendices seeded successfully!")

def run_all_seeds():
    with app.app_context():
        db.create_all()
        print("\n--- Seeding PACT Fees ---")
        seed_pact_fees()
        print("\n--- Seeding Performance Waterfall ---")
        seed_performance_waterfall()
        print("\n--- Seeding Contract Agreements ---")
        seed_contract_agreements()
        print("\n--- Seeding Legal Appendices ---")
        seed_legal_appendices()
        print("\n=== All seeds completed! ===")

if __name__ == '__main__':
    run_all_seeds()
