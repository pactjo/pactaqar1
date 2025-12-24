"""
Business Services for PACT Platform
Contract Generation, Payment Processing, and Automation
"""
import os
import uuid
import secrets
import hashlib
from datetime import datetime, date, timedelta
from decimal import Decimal
from jinja2 import Template


class ContractGenerationService:
    """Service for generating contracts from templates"""
    
    DEFAULT_CONTRACT_TEMPLATE = """
<html>
<head>
    <title>Investment Subscription Agreement</title>
    <style>
        body { font-family: 'Times New Roman', serif; max-width: 800px; margin: 0 auto; padding: 40px; line-height: 1.6; }
        h1 { text-align: center; margin-bottom: 30px; }
        h2 { margin-top: 30px; border-bottom: 1px solid #ccc; padding-bottom: 10px; }
        .header { text-align: center; margin-bottom: 40px; }
        .section { margin: 20px 0; }
        .signature-block { margin-top: 60px; }
        .signature-line { border-top: 1px solid #000; width: 300px; margin-top: 50px; padding-top: 5px; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th, td { padding: 12px; text-align: left; border: 1px solid #ddd; }
        th { background: #f5f5f5; }
        .highlight { background: #ffffcc; padding: 15px; margin: 20px 0; }
    </style>
</head>
<body>
    <div class="header">
        <h1>SUBSCRIPTION AGREEMENT</h1>
        <p>For the Purchase of Beneficial Interests in</p>
        <h2>{{ property.title }}</h2>
        <p>Reference Number: {{ investment.reference_number }}</p>
    </div>
    
    <div class="section">
        <h2>1. PARTIES</h2>
        <p>This Subscription Agreement ("Agreement") is entered into as of {{ execution_date }} between:</p>
        <p><strong>THE INVESTOR:</strong></p>
        <table>
            <tr><th>Name:</th><td>{{ investor.full_name }}</td></tr>
            <tr><th>Email:</th><td>{{ investor.email }}</td></tr>
            <tr><th>Reference:</th><td>{{ investment.reference_number }}</td></tr>
        </table>
        
        <p><strong>THE SPV:</strong></p>
        <table>
            <tr><th>Name:</th><td>{{ spv.name if spv else 'To be established' }}</td></tr>
            <tr><th>Registration:</th><td>{{ spv.registration_number if spv else 'Pending' }}</td></tr>
            <tr><th>Property:</th><td>{{ property.title }}</td></tr>
        </table>
    </div>
    
    <div class="section">
        <h2>2. PROPERTY DETAILS</h2>
        <table>
            <tr><th>Property Address:</th><td>{{ property.address_line1 }}{% if property.address_line2 %}, {{ property.address_line2 }}{% endif %}, {{ property.city }}, {{ property.country }}</td></tr>
            <tr><th>Property Type:</th><td>{{ property.property_type }}</td></tr>
            <tr><th>Total Funding Target:</th><td>{{ property.currency }} {{ property.funding_target | format_currency }}</td></tr>
            <tr><th>Expected ROI:</th><td>{{ property.expected_roi }}%</td></tr>
        </table>
    </div>
    
    <div class="section">
        <h2>3. INVESTMENT DETAILS</h2>
        <div class="highlight">
            <table>
                <tr><th>Number of Tickets:</th><td>{{ investment.tickets_purchased }}</td></tr>
                <tr><th>Price per Ticket:</th><td>{{ property.currency }} {{ property.ticket_price | format_currency }}</td></tr>
                <tr><th>Total Investment Amount:</th><td><strong>{{ property.currency }} {{ investment.amount | format_currency }}</strong></td></tr>
                <tr><th>Ownership Percentage:</th><td>{{ ownership_percentage }}%</td></tr>
            </table>
        </div>
    </div>
    
    <div class="section">
        <h2>4. REPRESENTATIONS AND WARRANTIES</h2>
        <p>The Investor hereby represents and warrants that:</p>
        <ol>
            <li>The Investor has full power and authority to enter into this Agreement.</li>
            <li>The Investor is investing for their own account.</li>
            <li>The Investor has reviewed and understands the risks associated with this investment.</li>
            <li>The Investor meets the qualification requirements for this investment.</li>
            <li>The funds used for this investment are from legitimate sources.</li>
        </ol>
    </div>
    
    <div class="section">
        <h2>5. RISK DISCLOSURE</h2>
        <p>The Investor acknowledges that:</p>
        <ul>
            <li>Investment in real estate involves significant risks including potential loss of principal.</li>
            <li>Past performance is not indicative of future results.</li>
            <li>The investment may be illiquid and may not be easily sold or transferred.</li>
            <li>Returns are not guaranteed and may vary from projections.</li>
        </ul>
    </div>
    
    <div class="section">
        <h2>6. PAYMENT TERMS</h2>
        <p>The Investor agrees to pay the Total Investment Amount as specified above within {{ payment_due_days }} days of signing this Agreement. Payment may be made via bank transfer or other approved payment methods.</p>
    </div>
    
    <div class="section">
        <h2>7. GOVERNING LAW</h2>
        <p>This Agreement shall be governed by and construed in accordance with the laws of the jurisdiction in which the Property is located.</p>
    </div>
    
    <div class="signature-block">
        <h2>8. SIGNATURES</h2>
        <p>By signing below, the parties agree to be bound by the terms of this Agreement.</p>
        
        <div style="display: flex; justify-content: space-between;">
            <div>
                <div class="signature-line">
                    <p>Investor Signature</p>
                    <p>Name: {{ investor.full_name }}</p>
                    <p>Date: ____________________</p>
                </div>
            </div>
            <div>
                <div class="signature-line">
                    <p>PACT Platform Representative</p>
                    <p>Name: ____________________</p>
                    <p>Date: ____________________</p>
                </div>
            </div>
        </div>
    </div>
    
    <div class="section" style="margin-top: 40px; font-size: 0.9em; color: #666;">
        <p><strong>Document ID:</strong> {{ document_id }}</p>
        <p><strong>Generated:</strong> {{ generation_timestamp }}</p>
    </div>
</body>
</html>
"""
    
    @staticmethod
    def format_currency(value):
        """Format a number as currency"""
        if value is None:
            return "0.00"
        return f"{float(value):,.2f}"
    
    @classmethod
    def generate_contract(cls, investment, investor, property_obj, spv=None, template_content=None):
        """Generate a contract document from template"""
        if not template_content:
            template_content = cls.DEFAULT_CONTRACT_TEMPLATE
        
        ownership_percentage = 0
        if property_obj.funding_target and property_obj.funding_target > 0:
            ownership_percentage = round((float(investment.amount) / float(property_obj.funding_target)) * 100, 4)
        
        context = {
            'investment': investment,
            'investor': investor,
            'property': property_obj,
            'spv': spv,
            'execution_date': date.today().strftime('%B %d, %Y'),
            'ownership_percentage': ownership_percentage,
            'payment_due_days': 7,
            'document_id': str(uuid.uuid4()),
            'generation_timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
        }
        
        env = Template(template_content)
        env.globals['format_currency'] = cls.format_currency
        
        try:
            rendered = env.render(**context)
            return rendered
        except Exception as e:
            template = Template(template_content)
            template.globals['format_currency'] = cls.format_currency
            return template.render(**context)


class ShareCertificateService:
    """Service for generating share certificates"""
    
    CERTIFICATE_TEMPLATE = """
<html>
<head>
    <title>Share Certificate</title>
    <style>
        body { font-family: 'Georgia', serif; max-width: 900px; margin: 0 auto; padding: 40px; }
        .certificate { border: 3px solid #1a365d; padding: 40px; background: linear-gradient(to bottom, #ffffff, #f8f9fa); }
        .header { text-align: center; border-bottom: 2px solid #1a365d; padding-bottom: 20px; margin-bottom: 30px; }
        .header h1 { color: #1a365d; font-size: 32px; margin: 0; }
        .header h2 { color: #4a5568; font-size: 18px; margin: 10px 0 0 0; font-weight: normal; }
        .cert-number { text-align: center; color: #1a365d; font-size: 14px; margin: 20px 0; }
        .main-text { text-align: center; margin: 30px 0; font-size: 16px; line-height: 1.8; }
        .holder-name { font-size: 28px; color: #1a365d; font-weight: bold; margin: 20px 0; }
        .shares-info { background: #e8f4f8; padding: 20px; margin: 30px 0; text-align: center; }
        .shares-number { font-size: 36px; color: #1a365d; font-weight: bold; }
        .details { display: flex; justify-content: space-between; margin: 30px 0; }
        .detail-item { text-align: center; }
        .detail-label { font-size: 12px; color: #666; text-transform: uppercase; }
        .detail-value { font-size: 16px; font-weight: bold; margin-top: 5px; }
        .signatures { display: flex; justify-content: space-around; margin-top: 60px; }
        .signature-box { text-align: center; width: 200px; }
        .signature-line { border-top: 1px solid #1a365d; margin-top: 40px; padding-top: 10px; }
        .seal { text-align: center; margin: 30px 0; }
        .seal-circle { display: inline-block; width: 80px; height: 80px; border: 2px solid #1a365d; border-radius: 50%; line-height: 80px; color: #1a365d; font-weight: bold; }
        .footer { text-align: center; font-size: 10px; color: #666; margin-top: 30px; }
    </style>
</head>
<body>
    <div class="certificate">
        <div class="header">
            <h1>{{ spv_name }}</h1>
            <h2>Share Certificate</h2>
        </div>
        
        <div class="cert-number">
            Certificate No: {{ certificate_number }}
        </div>
        
        <div class="main-text">
            This is to certify that
            <div class="holder-name">{{ holder_name }}</div>
            is the registered holder of
        </div>
        
        <div class="shares-info">
            <div class="shares-number">{{ shares_owned }}</div>
            <div>Ordinary Shares of {{ share_price | format_currency }} each</div>
            <div style="margin-top: 10px;">representing {{ share_percentage }}% ownership</div>
        </div>
        
        <div class="details">
            <div class="detail-item">
                <div class="detail-label">Property</div>
                <div class="detail-value">{{ property_title }}</div>
            </div>
            <div class="detail-item">
                <div class="detail-label">Issue Date</div>
                <div class="detail-value">{{ issue_date }}</div>
            </div>
            <div class="detail-item">
                <div class="detail-label">Investment Amount</div>
                <div class="detail-value">{{ currency }} {{ investment_amount | format_currency }}</div>
            </div>
        </div>
        
        <div class="seal">
            <div class="seal-circle">SEAL</div>
        </div>
        
        <div class="signatures">
            <div class="signature-box">
                <div class="signature-line">Director</div>
            </div>
            <div class="signature-box">
                <div class="signature-line">Secretary</div>
            </div>
        </div>
        
        <div class="footer">
            <p>This certificate is issued subject to the Memorandum and Articles of Association of the Company</p>
            <p>Document ID: {{ document_id }} | Generated: {{ generation_timestamp }}</p>
        </div>
    </div>
</body>
</html>
"""
    
    @staticmethod
    def format_currency(value):
        if value is None:
            return "0.00"
        return f"{float(value):,.2f}"
    
    @classmethod
    def generate_certificate(cls, shareholder, spv, property_obj, investment):
        """Generate a share certificate document"""
        context = {
            'spv_name': spv.name,
            'certificate_number': shareholder.certificate_number,
            'holder_name': shareholder.investor.full_name if shareholder.investor else 'Unknown',
            'shares_owned': shareholder.shares_owned,
            'share_price': spv.share_price,
            'share_percentage': round(float(shareholder.share_percentage), 2),
            'property_title': property_obj.title,
            'issue_date': shareholder.issue_date.strftime('%B %d, %Y') if shareholder.issue_date else date.today().strftime('%B %d, %Y'),
            'investment_amount': investment.amount if investment else 0,
            'currency': property_obj.currency or 'USD',
            'document_id': str(uuid.uuid4()),
            'generation_timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
        }
        
        template = Template(cls.CERTIFICATE_TEMPLATE)
        template.globals['format_currency'] = cls.format_currency
        return template.render(**context)


class StripePaymentService:
    """Service for handling Stripe payments"""
    
    def __init__(self):
        self.stripe_key = os.environ.get('STRIPE_SECRET_KEY')
        self.webhook_secret = os.environ.get('STRIPE_WEBHOOK_SECRET')
        self.is_configured = bool(self.stripe_key)
    
    def create_checkout_session(self, investment, user, property_obj, success_url, cancel_url):
        """Create a Stripe checkout session"""
        if not self.is_configured:
            return None, "Stripe is not configured"
        
        try:
            import stripe
            stripe.api_key = self.stripe_key
            
            session = stripe.checkout.Session.create(
                payment_method_types=['card'],
                line_items=[{
                    'price_data': {
                        'currency': (property_obj.currency or 'usd').lower(),
                        'product_data': {
                            'name': f'Investment in {property_obj.title}',
                            'description': f'{investment.tickets_purchased} ticket(s) at {property_obj.currency} {property_obj.ticket_price} each',
                        },
                        'unit_amount': int(float(investment.amount) * 100),
                    },
                    'quantity': 1,
                }],
                mode='payment',
                success_url=success_url,
                cancel_url=cancel_url,
                customer_email=user.email,
                metadata={
                    'investment_id': str(investment.id),
                    'user_id': str(user.id),
                    'property_id': str(property_obj.id),
                    'reference_number': investment.reference_number,
                }
            )
            
            return session, None
        except Exception as e:
            return None, str(e)
    
    def verify_webhook_signature(self, payload, sig_header):
        """Verify Stripe webhook signature"""
        if not self.webhook_secret:
            return None, "Webhook secret not configured"
        
        try:
            import stripe
            stripe.api_key = self.stripe_key
            
            event = stripe.Webhook.construct_event(
                payload, sig_header, self.webhook_secret
            )
            return event, None
        except Exception as e:
            return None, str(e)
    
    def create_refund(self, payment_intent_id, amount=None):
        """Create a refund for a payment"""
        if not self.is_configured:
            return None, "Stripe is not configured"
        
        try:
            import stripe
            stripe.api_key = self.stripe_key
            
            refund_params = {'payment_intent': payment_intent_id}
            if amount:
                refund_params['amount'] = int(float(amount) * 100)
            
            refund = stripe.Refund.create(**refund_params)
            return refund, None
        except Exception as e:
            return None, str(e)


class DistributionCalculationService:
    """Service for calculating and processing distributions"""
    
    @staticmethod
    def calculate_per_share_amount(total_amount, total_shares):
        """Calculate amount per share"""
        if total_shares <= 0:
            return Decimal('0')
        return Decimal(str(total_amount)) / Decimal(str(total_shares))
    
    @staticmethod
    def calculate_shareholder_payout(shareholder, amount_per_share, fee_rate=Decimal('0')):
        """Calculate payout for a shareholder"""
        gross_amount = Decimal(str(shareholder.shares_owned)) * amount_per_share
        fee_amount = gross_amount * fee_rate
        net_amount = gross_amount - fee_amount
        return {
            'gross_amount': gross_amount,
            'fee_amount': fee_amount,
            'net_amount': net_amount,
            'shares_held': shareholder.shares_owned
        }


class EventSourcingService:
    """Service for event sourcing and audit logging"""
    
    @staticmethod
    def create_event(event_type, aggregate_type, aggregate_id, data, user_id=None):
        """Create an event for event sourcing"""
        from models import Event
        
        event = Event(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=str(aggregate_id),
            data=data,
            user_id=str(user_id) if user_id else None
        )
        return event
    
    @staticmethod
    def create_audit_log(action, entity_type, entity_id, user_id, old_values=None, new_values=None, ip_address=None):
        """Create an audit log entry"""
        from models import AuditLog
        
        log = AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            user_id=str(user_id) if user_id else None,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address
        )
        return log
