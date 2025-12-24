"""
Seed script for PACT sample data - Users, Properties, Investments, and Payments
Run this after database tables are created to populate sample data.
"""
import os
import uuid
import secrets
from datetime import datetime, date, timedelta
from decimal import Decimal

os.environ.setdefault('DATABASE_URL', os.environ.get('DATABASE_URL', ''))

from werkzeug.security import generate_password_hash
from main import app, db
from models import (
    User, UserRole, KYC, KYCStatus, Wallet, Property, PropertyStatus,
    SPV, SPVStatus, Shareholder, Investment, InvestmentStatus, Payment, PaymentStatus,
    Notification, WalletTransaction
)


def generate_reference_number():
    return f"INV-{datetime.now().strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"


def generate_slug(title):
    slug = title.lower().replace(' ', '-')
    slug = ''.join(c for c in slug if c.isalnum() or c == '-')
    return f"{slug}-{secrets.token_hex(4)}"


def seed_sample_users():
    """Create sample users with different roles"""
    users_data = [
        {
            'email': 'investor1@example.com',
            'password': 'investor123',
            'first_name': 'John',
            'last_name': 'Smith',
            'phone': '+1-555-0101',
            'role': UserRole.INVESTOR,
            'kyc_status': KYCStatus.APPROVED
        },
        {
            'email': 'investor2@example.com',
            'password': 'investor123',
            'first_name': 'Sarah',
            'last_name': 'Johnson',
            'phone': '+1-555-0102',
            'role': UserRole.INVESTOR,
            'kyc_status': KYCStatus.APPROVED
        },
        {
            'email': 'investor3@example.com',
            'password': 'investor123',
            'first_name': 'Michael',
            'last_name': 'Williams',
            'phone': '+1-555-0103',
            'role': UserRole.INVESTOR,
            'kyc_status': KYCStatus.SUBMITTED
        },
        {
            'email': 'compliance@pact.com',
            'password': 'compliance123',
            'first_name': 'Emily',
            'last_name': 'Chen',
            'phone': '+1-555-0201',
            'role': UserRole.COMPLIANCE,
            'kyc_status': KYCStatus.APPROVED
        },
        {
            'email': 'spvmanager@pact.com',
            'password': 'spvmanager123',
            'first_name': 'David',
            'last_name': 'Brown',
            'phone': '+1-555-0202',
            'role': UserRole.SPV_MANAGER,
            'kyc_status': KYCStatus.APPROVED
        }
    ]
    
    created_users = []
    for user_data in users_data:
        existing = User.query.filter_by(email=user_data['email']).first()
        if existing:
            print(f"User already exists: {user_data['email']}")
            created_users.append(existing)
            continue
        
        user = User(
            email=user_data['email'],
            password_hash=generate_password_hash(user_data['password']),
            first_name=user_data['first_name'],
            last_name=user_data['last_name'],
            phone=user_data['phone'],
            role=user_data['role'],
            is_active=True,
            email_verified=True
        )
        db.session.add(user)
        db.session.flush()
        
        wallet = Wallet(user=user, balance=Decimal('0'))
        db.session.add(wallet)
        
        kyc = KYC(
            user=user,
            status=user_data['kyc_status'],
            date_of_birth=date(1985, 6, 15),
            nationality='USA',
            country_of_residence='USA',
            address_line1='123 Main Street',
            city='New York',
            state='NY',
            postal_code='10001',
            id_type='passport',
            id_number=f"P{secrets.token_hex(4).upper()}",
            accredited_investor=True,
            risk_acknowledgement=True,
            terms_accepted=True
        )
        if user_data['kyc_status'] == KYCStatus.APPROVED:
            kyc.submitted_at = datetime.utcnow() - timedelta(days=7)
            kyc.reviewed_at = datetime.utcnow() - timedelta(days=5)
        elif user_data['kyc_status'] == KYCStatus.SUBMITTED:
            kyc.submitted_at = datetime.utcnow() - timedelta(days=1)
        db.session.add(kyc)
        
        print(f"Created user: {user_data['email']} ({user_data['role'].value})")
        created_users.append(user)
    
    db.session.commit()
    print(f"Created {len(created_users)} users")
    return created_users


def seed_sample_properties():
    """Create sample properties with various statuses"""
    properties_data = [
        {
            'title': 'Marina Bay Residences',
            'description': 'Luxury waterfront apartments with stunning marina views. Premium finishes and exclusive amenities including infinity pool, private marina access, and 24/7 concierge.',
            'short_description': 'Luxury waterfront apartments with marina views',
            'property_type': 'Residential',
            'address': '100 Marina Boulevard',
            'city': 'Miami',
            'state': 'FL',
            'country': 'USA',
            'postal_code': '33131',
            'funding_target': Decimal('2500000'),
            'current_funding': Decimal('1875000'),
            'ticket_price': Decimal('25000'),
            'min_investment': Decimal('25000'),
            'max_investment': Decimal('250000'),
            'total_tickets': 100,
            'tickets_sold': 75,
            'expected_roi': Decimal('12.5'),
            'expected_rental_yield': Decimal('7.5'),
            'investment_term_months': 36,
            'status': PropertyStatus.FUNDING,
            'featured_image_url': 'https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?w=800'
        },
        {
            'title': 'Downtown Commercial Tower',
            'description': 'Class A office space in the heart of the business district. Fully leased to Fortune 500 tenants with long-term contracts. Excellent cash flow potential.',
            'short_description': 'Premium Class A office space, fully leased',
            'property_type': 'Commercial',
            'address': '500 Business Center Drive',
            'city': 'Chicago',
            'state': 'IL',
            'country': 'USA',
            'postal_code': '60601',
            'funding_target': Decimal('5000000'),
            'current_funding': Decimal('5000000'),
            'ticket_price': Decimal('50000'),
            'min_investment': Decimal('50000'),
            'max_investment': Decimal('500000'),
            'total_tickets': 100,
            'tickets_sold': 100,
            'expected_roi': Decimal('10.0'),
            'expected_rental_yield': Decimal('8.0'),
            'investment_term_months': 60,
            'status': PropertyStatus.FUNDED,
            'featured_image_url': 'https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?w=800'
        },
        {
            'title': 'Sunset Valley Apartments',
            'description': 'Modern apartment complex with 200 units in a growing suburban area. Strong rental demand with average occupancy above 95%.',
            'short_description': 'Modern 200-unit apartment complex',
            'property_type': 'Residential',
            'address': '250 Valley Road',
            'city': 'Austin',
            'state': 'TX',
            'country': 'USA',
            'postal_code': '78701',
            'funding_target': Decimal('3000000'),
            'current_funding': Decimal('0'),
            'ticket_price': Decimal('10000'),
            'min_investment': Decimal('10000'),
            'max_investment': Decimal('100000'),
            'total_tickets': 300,
            'tickets_sold': 0,
            'expected_roi': Decimal('11.0'),
            'expected_rental_yield': Decimal('6.5'),
            'investment_term_months': 48,
            'status': PropertyStatus.PUBLISHED,
            'featured_image_url': 'https://images.unsplash.com/photo-1460317442991-0ec209397118?w=800'
        },
        {
            'title': 'Pacific Heights Luxury Condos',
            'description': 'Ultra-luxury condominiums in one of San Francisco\'s most exclusive neighborhoods. Limited units available.',
            'short_description': 'Ultra-luxury condos in prime SF location',
            'property_type': 'Residential',
            'address': '2200 Pacific Avenue',
            'city': 'San Francisco',
            'state': 'CA',
            'country': 'USA',
            'postal_code': '94115',
            'funding_target': Decimal('8000000'),
            'current_funding': Decimal('0'),
            'ticket_price': Decimal('100000'),
            'min_investment': Decimal('100000'),
            'max_investment': Decimal('1000000'),
            'total_tickets': 80,
            'tickets_sold': 0,
            'expected_roi': Decimal('15.0'),
            'expected_rental_yield': Decimal('5.0'),
            'investment_term_months': 36,
            'status': PropertyStatus.DRAFT,
            'featured_image_url': 'https://images.unsplash.com/photo-1512917774080-9991f1c4c750?w=800'
        }
    ]
    
    created_properties = []
    for prop_data in properties_data:
        existing = Property.query.filter_by(title=prop_data['title']).first()
        if existing:
            print(f"Property already exists: {prop_data['title']}")
            created_properties.append(existing)
            continue
        
        prop = Property(
            **prop_data,
            slug=generate_slug(prop_data['title']),
            funding_start_date=date.today() - timedelta(days=30) if prop_data['status'] in [PropertyStatus.FUNDING, PropertyStatus.FUNDED] else None,
            funding_end_date=date.today() + timedelta(days=60) if prop_data['status'] == PropertyStatus.FUNDING else None,
            published_at=datetime.utcnow() - timedelta(days=45) if prop_data['status'] != PropertyStatus.DRAFT else None
        )
        db.session.add(prop)
        db.session.flush()
        
        if prop_data['status'] in [PropertyStatus.FUNDING, PropertyStatus.FUNDED]:
            spv = SPV(
                property=prop,
                name=f"SPV-{prop_data['title'][:20]}",
                registration_number=f"SPV-{secrets.token_hex(6).upper()}",
                jurisdiction='Delaware, USA',
                incorporation_date=date.today() - timedelta(days=60),
                status=SPVStatus.ACTIVE,
                total_shares=prop_data['total_tickets'],
                share_price=prop_data['ticket_price'],
                total_share_capital=prop_data['funding_target']
            )
            db.session.add(spv)
        
        print(f"Created property: {prop_data['title']} ({prop_data['status'].value})")
        created_properties.append(prop)
    
    db.session.commit()
    print(f"Created {len(created_properties)} properties")
    return created_properties


def seed_sample_investments(users, properties):
    """Create sample investments linking users to properties"""
    investors = [u for u in users if u.role == UserRole.INVESTOR]
    funding_properties = [p for p in properties if p.status in [PropertyStatus.FUNDING, PropertyStatus.FUNDED]]
    
    if not investors or not funding_properties:
        print("No investors or funding properties available for investments")
        return []
    
    investments_data = [
        {'investor_idx': 0, 'property_idx': 0, 'tickets': 3, 'status': InvestmentStatus.COMPLETED},
        {'investor_idx': 0, 'property_idx': 1, 'tickets': 2, 'status': InvestmentStatus.COMPLETED},
        {'investor_idx': 1, 'property_idx': 0, 'tickets': 5, 'status': InvestmentStatus.COMPLETED},
        {'investor_idx': 1, 'property_idx': 1, 'tickets': 4, 'status': InvestmentStatus.PAYMENT_PENDING},
        {'investor_idx': 2, 'property_idx': 0, 'tickets': 2, 'status': InvestmentStatus.CONTRACT_SIGNED},
    ]
    
    created_investments = []
    for inv_data in investments_data:
        if inv_data['investor_idx'] >= len(investors) or inv_data['property_idx'] >= len(funding_properties):
            continue
        
        investor = investors[inv_data['investor_idx']]
        property = funding_properties[inv_data['property_idx']]
        
        existing = Investment.query.filter_by(
            investor_id=investor.id,
            property_id=property.id
        ).first()
        if existing:
            print(f"Investment already exists: {investor.email} -> {property.title}")
            created_investments.append(existing)
            continue
        
        amount = property.ticket_price * inv_data['tickets']
        platform_fee = amount * Decimal('0.02')
        
        investment = Investment(
            investor=investor,
            property=property,
            reference_number=generate_reference_number(),
            tickets_purchased=inv_data['tickets'],
            amount=amount,
            platform_fee=platform_fee,
            status=inv_data['status']
        )
        
        if inv_data['status'] in [InvestmentStatus.COMPLETED, InvestmentStatus.PAYMENT_PENDING, InvestmentStatus.CONTRACT_SIGNED]:
            investment.contract_signed_at = datetime.utcnow() - timedelta(days=5)
        
        db.session.add(investment)
        db.session.flush()
        
        if inv_data['status'] == InvestmentStatus.COMPLETED:
            payment = Payment(
                investment=investment,
                amount=amount,
                currency='USD',
                status=PaymentStatus.COMPLETED,
                payment_method='bank_transfer',
                processed_at=datetime.utcnow() - timedelta(days=3)
            )
            db.session.add(payment)
            
            if property.spv and property.spv.status == SPVStatus.ACTIVE:
                shareholder = Shareholder(
                    spv=property.spv,
                    investor_id=investor.id,
                    investment=investment,
                    shares_owned=inv_data['tickets'],
                    share_percentage=Decimal(str((float(amount) / float(property.funding_target)) * 100)),
                    certificate_number=f"CERT-{str(property.spv.id)[:8].upper()}-{secrets.token_hex(4).upper()}",
                    issue_date=date.today() - timedelta(days=2)
                )
                db.session.add(shareholder)
        
        elif inv_data['status'] == InvestmentStatus.PAYMENT_PENDING:
            payment = Payment(
                investment=investment,
                amount=amount,
                currency='USD',
                status=PaymentStatus.PENDING,
                payment_method='bank_transfer'
            )
            db.session.add(payment)
        
        notification = Notification(
            user_id=investor.id,
            title='Investment Created',
            message=f'Your investment of ${amount:,.2f} in {property.title} has been created.',
            notification_type='investment',
            reference_type='investment',
            reference_id=investment.id
        )
        db.session.add(notification)
        
        print(f"Created investment: {investor.email} -> {property.title} ({inv_data['tickets']} tickets, {inv_data['status'].value})")
        created_investments.append(investment)
    
    db.session.commit()
    print(f"Created {len(created_investments)} investments")
    return created_investments


def run_all_seeds():
    with app.app_context():
        db.create_all()
        print("\n=== Seeding Sample Data ===\n")
        
        print("--- Seeding Sample Users ---")
        users = seed_sample_users()
        
        print("\n--- Seeding Sample Properties ---")
        properties = seed_sample_properties()
        
        print("\n--- Seeding Sample Investments ---")
        investments = seed_sample_investments(users, properties)
        
        print("\n=== Sample Data Seeding Complete! ===")
        print(f"Summary: {len(users)} users, {len(properties)} properties, {len(investments)} investments")


if __name__ == '__main__':
    run_all_seeds()
