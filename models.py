import uuid
from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Column, String, Integer, Numeric, Boolean, Date, Text, ForeignKey, DateTime, Enum, func, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, relationship, backref
import enum


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)


class UserRole(enum.Enum):
    INVESTOR = "investor"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"
    COMPLIANCE = "compliance"
    SPV_MANAGER = "spv_manager"


class KYCStatus(enum.Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class PropertyStatus(enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    FUNDING = "funding"
    FUNDED = "funded"
    CLOSED = "closed"


class InvestmentStatus(enum.Enum):
    PENDING = "pending"
    CONTRACT_SENT = "contract_sent"
    CONTRACT_SIGNED = "contract_signed"
    PAYMENT_PENDING = "payment_pending"
    PAYMENT_RECEIVED = "payment_received"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class PaymentStatus(enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class DocumentType(enum.Enum):
    CONTRACT = "contract"
    KYC_ID = "kyc_id"
    KYC_PROOF_ADDRESS = "kyc_proof_address"
    KYC_SELFIE = "kyc_selfie"
    SHARE_CERTIFICATE = "share_certificate"
    PROPERTY_DOCUMENT = "property_document"
    TEMPLATE = "template"
    OTHER = "other"


class SPVStatus(enum.Enum):
    PENDING = "pending"
    ACTIVE = "active"
    CLOSED = "closed"


class DistributionType(enum.Enum):
    RENTAL = "rental"
    SALE = "sale"
    DIVIDEND = "dividend"
    OTHER = "other"


class User(db.Model):
    __tablename__ = 'users'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    phone = Column(String(50), nullable=True)
    role = Column(Enum(UserRole), default=UserRole.INVESTOR, nullable=False)
    is_active = Column(Boolean, default=True)
    email_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    last_login = Column(DateTime, nullable=True)
    
    kyc = relationship("KYC", back_populates="user", uselist=False, foreign_keys="[KYC.user_id]")
    investments = relationship("Investment", back_populates="investor")
    wallet = relationship("Wallet", back_populates="user", uselist=False)
    documents = relationship("Document", back_populates="user")
    
    @property
    def full_name(self):
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.email


class KYC(db.Model):
    __tablename__ = 'kyc'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False)
    status = Column(Enum(KYCStatus), default=KYCStatus.PENDING, nullable=False)
    date_of_birth = Column(Date, nullable=True)
    nationality = Column(String(100), nullable=True)
    country_of_residence = Column(String(100), nullable=True)
    address_line1 = Column(String(255), nullable=True)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    id_type = Column(String(50), nullable=True)
    id_number = Column(String(100), nullable=True)
    id_document_url = Column(String(500), nullable=True)
    proof_of_address_url = Column(String(500), nullable=True)
    selfie_url = Column(String(500), nullable=True)
    accredited_investor = Column(Boolean, default=False)
    risk_acknowledgement = Column(Boolean, default=False)
    terms_accepted = Column(Boolean, default=False)
    submitted_at = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    extra_data = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    user = relationship("User", back_populates="kyc", foreign_keys=[user_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])


class Property(db.Model):
    __tablename__ = 'properties'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    short_description = Column(String(500), nullable=True)
    property_type = Column(String(100), nullable=True)
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    latitude = Column(Numeric(12, 8), nullable=True)
    longitude = Column(Numeric(13, 8), nullable=True)
    funding_target = Column(Numeric(19, 2), nullable=False)
    current_funding = Column(Numeric(19, 2), default=0)
    ticket_price = Column(Numeric(19, 2), nullable=False)
    min_investment = Column(Numeric(19, 2), nullable=True)
    max_investment = Column(Numeric(19, 2), nullable=True)
    total_tickets = Column(Integer, nullable=True)
    tickets_sold = Column(Integer, default=0)
    expected_roi = Column(Numeric(5, 2), nullable=True)
    expected_rental_yield = Column(Numeric(5, 2), nullable=True)
    investment_term_months = Column(Integer, nullable=True)
    status = Column(Enum(PropertyStatus), default=PropertyStatus.DRAFT, nullable=False)
    featured_image_url = Column(String(500), nullable=True)
    gallery_images = Column(JSONB, nullable=True)
    documents_list = Column(JSONB, nullable=True)
    content_blocks = Column(JSONB, nullable=True)
    extra_fields = Column(JSONB, nullable=True)
    payment_link = Column(String(500), nullable=True)
    documents_requested = Column(JSONB, nullable=True)
    funding_start_date = Column(Date, nullable=True)
    funding_end_date = Column(Date, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    creator = relationship("User", foreign_keys=[created_by])
    spv = relationship("SPV", back_populates="property", uselist=False)
    investments = relationship("Investment", back_populates="property")
    documents = relationship("Document", back_populates="property")
    contract_templates = relationship("ContractTemplate", back_populates="property")
    media_files = relationship("PropertyMedia", back_populates="parent_property", passive_deletes=True)
    uploaded_documents = relationship("PropertyDocument", back_populates="parent_property", passive_deletes=True)


class SPV(db.Model):
    __tablename__ = 'spvs'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='CASCADE'), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    registration_number = Column(String(100), nullable=True)
    jurisdiction = Column(String(100), nullable=True)
    incorporation_date = Column(Date, nullable=True)
    status = Column(Enum(SPVStatus), default=SPVStatus.PENDING, nullable=False)
    total_shares = Column(Integer, nullable=False, default=0)
    share_price = Column(Numeric(19, 4), nullable=True)
    total_share_capital = Column(Numeric(19, 2), nullable=True)
    bank_account_info = Column(JSONB, nullable=True)
    extra_data = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    property = relationship("Property", back_populates="spv")
    shareholders = relationship("Shareholder", back_populates="spv")
    distributions = relationship("Distribution", back_populates="spv")


class Shareholder(db.Model):
    __tablename__ = 'shareholders'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    spv_id = Column(UUID(as_uuid=True), ForeignKey('spvs.id', ondelete='CASCADE'), nullable=False)
    investor_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    investment_id = Column(UUID(as_uuid=True), ForeignKey('investments.id'), nullable=True)
    shares_owned = Column(Integer, nullable=False)
    share_percentage = Column(Numeric(10, 6), nullable=False)
    share_certificate_url = Column(String(500), nullable=True)
    certificate_number = Column(String(100), nullable=True)
    issue_date = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    spv = relationship("SPV", back_populates="shareholders")
    investor = relationship("User")
    investment = relationship("Investment")


class ContractTemplate(db.Model):
    __tablename__ = 'contract_templates'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='SET NULL'), nullable=True)
    template_file_url = Column(String(500), nullable=True)
    template_content = Column(Text, nullable=True)
    fillable_fields = Column(JSONB, nullable=True)
    autofill_rules = Column(JSONB, nullable=True)
    is_active = Column(Boolean, default=True)
    is_default = Column(Boolean, default=False)
    version = Column(Integer, default=1)
    esign_template_id = Column(String(255), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    property = relationship("Property", back_populates="contract_templates")
    creator = relationship("User", foreign_keys=[created_by])


class Investment(db.Model):
    __tablename__ = 'investments'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investor_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='CASCADE'), nullable=False)
    reference_number = Column(String(50), unique=True, nullable=False)
    tickets_purchased = Column(Integer, nullable=False)
    amount = Column(Numeric(19, 2), nullable=False)
    platform_fee = Column(Numeric(19, 2), default=0)
    net_amount = Column(Numeric(19, 2), nullable=True)
    status = Column(Enum(InvestmentStatus), default=InvestmentStatus.PENDING, nullable=False)
    contract_id = Column(UUID(as_uuid=True), ForeignKey('documents.id'), nullable=True)
    contract_signed_at = Column(DateTime, nullable=True)
    esign_envelope_id = Column(String(255), nullable=True)
    payment_due_date = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    extra_data = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    investor = relationship("User", back_populates="investments")
    property = relationship("Property", back_populates="investments")
    contract = relationship("Document", foreign_keys=[contract_id])
    payments = relationship("Payment", back_populates="investment")
    refunds = relationship("Refund", back_populates="investment")


class Payment(db.Model):
    __tablename__ = 'payments'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investment_id = Column(UUID(as_uuid=True), ForeignKey('investments.id', ondelete='CASCADE'), nullable=False)
    stripe_payment_intent_id = Column(String(255), nullable=True)
    stripe_checkout_session_id = Column(String(255), nullable=True)
    amount = Column(Numeric(19, 2), nullable=False)
    currency = Column(String(10), default='USD')
    status = Column(Enum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False)
    payment_method = Column(String(50), nullable=True)
    payment_method_details = Column(JSONB, nullable=True)
    failure_reason = Column(Text, nullable=True)
    receipt_url = Column(String(500), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    payment_metadata = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    investment = relationship("Investment", back_populates="payments")


class Refund(db.Model):
    __tablename__ = 'refunds'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investment_id = Column(UUID(as_uuid=True), ForeignKey('investments.id', ondelete='CASCADE'), nullable=False)
    payment_id = Column(UUID(as_uuid=True), ForeignKey('payments.id'), nullable=True)
    stripe_refund_id = Column(String(255), nullable=True)
    amount = Column(Numeric(19, 2), nullable=False)
    reason = Column(Text, nullable=True)
    refund_type = Column(String(50), nullable=True)
    status = Column(String(50), default='pending')
    processed_at = Column(DateTime, nullable=True)
    processed_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    investment = relationship("Investment", back_populates="refunds")
    payment = relationship("Payment")
    processor = relationship("User", foreign_keys=[processed_by])


class Document(db.Model):
    __tablename__ = 'documents'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='SET NULL'), nullable=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    document_type = Column(Enum(DocumentType), default=DocumentType.OTHER, nullable=False)
    file_url = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=True)
    file_type = Column(String(100), nullable=True)
    is_signed = Column(Boolean, default=False)
    signed_at = Column(DateTime, nullable=True)
    esign_envelope_id = Column(String(255), nullable=True)
    esign_status = Column(String(50), nullable=True)
    document_metadata = Column(JSONB, nullable=True)
    is_public = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    user = relationship("User", back_populates="documents")
    property = relationship("Property", back_populates="documents")


class Wallet(db.Model):
    __tablename__ = 'wallets'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False)
    balance = Column(Numeric(19, 2), default=0)
    pending_balance = Column(Numeric(19, 2), default=0)
    total_invested = Column(Numeric(19, 2), default=0)
    total_returns = Column(Numeric(19, 2), default=0)
    currency = Column(String(10), default='USD')
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    user = relationship("User", back_populates="wallet")
    transactions = relationship("WalletTransaction", back_populates="wallet")


class WalletTransaction(db.Model):
    __tablename__ = 'wallet_transactions'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey('wallets.id', ondelete='CASCADE'), nullable=False)
    transaction_type = Column(String(50), nullable=False)
    amount = Column(Numeric(19, 2), nullable=False)
    balance_before = Column(Numeric(19, 2), nullable=True)
    balance_after = Column(Numeric(19, 2), nullable=True)
    reference_type = Column(String(50), nullable=True)
    reference_id = Column(UUID(as_uuid=True), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    wallet = relationship("Wallet", back_populates="transactions")


class Distribution(db.Model):
    __tablename__ = 'distributions'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    spv_id = Column(UUID(as_uuid=True), ForeignKey('spvs.id', ondelete='CASCADE'), nullable=False)
    distribution_type = Column(Enum(DistributionType), nullable=False)
    total_amount = Column(Numeric(19, 2), nullable=False)
    platform_fee = Column(Numeric(19, 2), default=0)
    net_amount = Column(Numeric(19, 2), nullable=True)
    distribution_date = Column(Date, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default='pending')
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    spv = relationship("SPV", back_populates="distributions")
    payouts = relationship("DistributionPayout", back_populates="distribution")


class DistributionPayout(db.Model):
    __tablename__ = 'distribution_payouts'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    distribution_id = Column(UUID(as_uuid=True), ForeignKey('distributions.id', ondelete='CASCADE'), nullable=False)
    shareholder_id = Column(UUID(as_uuid=True), ForeignKey('shareholders.id', ondelete='CASCADE'), nullable=False)
    amount = Column(Numeric(19, 2), nullable=False)
    status = Column(String(50), default='pending')
    wallet_transaction_id = Column(UUID(as_uuid=True), ForeignKey('wallet_transactions.id'), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    distribution = relationship("Distribution", back_populates="payouts")
    shareholder = relationship("Shareholder")
    wallet_transaction = relationship("WalletTransaction")


class Account(db.Model):
    __tablename__ = 'accounts'
    
    id = Column(Integer, primary_key=True)
    account_code = Column(String(10), unique=True, nullable=False)
    account_name = Column(String(100), nullable=False)
    account_type = Column(String(20), nullable=False)
    parent_account_code = Column(String(10), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.current_timestamp())


class JournalEntry(db.Model):
    __tablename__ = 'journal_entries'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date = Column(Date, nullable=False)
    description = Column(Text)
    source_event_id = Column(UUID(as_uuid=True), nullable=True)
    source_event_type = Column(String(50), nullable=True)
    reference_type = Column(String(50), nullable=True)
    reference_id = Column(UUID(as_uuid=True), nullable=True)
    posting_status = Column(String(20), nullable=False, default='COMMITTED')
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    lines = relationship("JournalLine", back_populates="journal_entry", cascade="all, delete-orphan")
    creator = relationship("User")


class JournalLine(db.Model):
    __tablename__ = 'journal_lines'
    
    id = Column(Integer, primary_key=True)
    journal_entry_id = Column(UUID(as_uuid=True), ForeignKey('journal_entries.id', ondelete='CASCADE'), nullable=False)
    account_code = Column(String(10), ForeignKey('accounts.account_code'), nullable=False)
    amount = Column(Numeric(19, 4), nullable=False)
    is_debit = Column(Boolean, nullable=False)
    description = Column(Text, nullable=True)
    
    journal_entry = relationship("JournalEntry", back_populates="lines")
    account = relationship("Account")


class Event(db.Model):
    __tablename__ = 'events'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    idempotency_key = Column(String(255), unique=True, nullable=False)
    event_type = Column(String(50), nullable=False)
    data = Column(JSONB, nullable=True)
    occurred_at = Column(DateTime, nullable=False)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())


class FeesConfig(db.Model):
    __tablename__ = 'fees_config'
    
    id = Column(Integer, primary_key=True)
    fee_type = Column(String(50), unique=True, nullable=False)
    rate = Column(Numeric(10, 4), nullable=False)
    is_percentage = Column(Boolean, nullable=False, default=True)
    min_amount = Column(Numeric(19, 2), nullable=True)
    max_amount = Column(Numeric(19, 2), nullable=True)
    effective_date = Column(Date, nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())


class LedgerExport(db.Model):
    __tablename__ = 'ledger_exports'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    export_type = Column(String(50), nullable=False)
    date_from = Column(Date, nullable=False)
    date_to = Column(Date, nullable=False)
    file_url = Column(String(500), nullable=True)
    status = Column(String(50), default='pending')
    records_count = Column(Integer, default=0)
    external_reference = Column(String(255), nullable=True)
    sync_status = Column(String(50), nullable=True)
    sync_response = Column(JSONB, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    completed_at = Column(DateTime, nullable=True)
    
    creator = relationship("User")


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(UUID(as_uuid=True), nullable=True)
    old_values = Column(JSONB, nullable=True)
    new_values = Column(JSONB, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    user = relationship("User")


class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(50), nullable=True)
    reference_type = Column(String(50), nullable=True)
    reference_id = Column(UUID(as_uuid=True), nullable=True)
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    user = relationship("User")


class Page(db.Model):
    __tablename__ = 'pages'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False)
    project_json = Column(JSONB, nullable=True)
    is_published = Column(Boolean, default=False)
    page_type = Column(String(50), default='custom')
    meta_title = Column(String(255), nullable=True)
    meta_description = Column(Text, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    creator = relationship("User")
    form_submissions = relationship("FormSubmission", back_populates="page")
    
    def __repr__(self):
        return f"<Page {self.title}>"


class FormSubmission(db.Model):
    __tablename__ = 'form_submissions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    page_id = Column(Integer, ForeignKey('pages.id', ondelete='CASCADE'), nullable=False)
    form_name = Column(String(255), nullable=True)
    data = Column(JSONB, nullable=False)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    submitted_at = Column(DateTime, default=func.current_timestamp())
    is_read = Column(Boolean, default=False)
    
    page = relationship("Page", back_populates="form_submissions")
    
    def __repr__(self):
        return f"<FormSubmission {self.id}>"


class SiteSettings(db.Model):
    __tablename__ = 'site_settings'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(JSONB, nullable=True)
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    def __repr__(self):
        return f"<SiteSettings {self.key}>"


class PerformanceWaterfall(db.Model):
    __tablename__ = 'performance_waterfall'
    
    id = Column(Integer, primary_key=True)
    tier_name = Column(String(100), nullable=False)
    tier_order = Column(Integer, nullable=False)
    irr_min = Column(Numeric(5, 2), nullable=True)
    irr_max = Column(Numeric(5, 2), nullable=True)
    investor_share = Column(Numeric(5, 2), nullable=False)
    pact_share = Column(Numeric(5, 2), nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    def __repr__(self):
        return f"<PerformanceWaterfall {self.tier_name}>"


class ContractAgreementType(enum.Enum):
    PACT_DEVELOPER = "pact_developer"
    PACT_INVESTOR = "pact_investor"
    INVESTOR_DEVELOPER = "investor_developer"


class ContractAgreement(db.Model):
    __tablename__ = 'contract_agreements'
    
    id = Column(Integer, primary_key=True)
    agreement_type = Column(Enum(ContractAgreementType), nullable=False)
    name = Column(String(255), nullable=False)
    version = Column(String(20), default='1.0')
    sections = Column(JSONB, nullable=True)
    covenants = Column(JSONB, nullable=True)
    template_content = Column(Text, nullable=True)
    template_file_url = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    effective_date = Column(Date, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    creator = relationship("User")
    
    def __repr__(self):
        return f"<ContractAgreement {self.name}>"


class LegalAppendixType(enum.Enum):
    APPENDIX_A = "fee_sheet"
    APPENDIX_B = "irr_calculation"
    APPENDIX_C = "spv_term_sheet"
    APPENDIX_D = "escrow_agreement"
    APPENDIX_E = "kyc_aml_requirements"
    APPENDIX_F = "developer_disclosure"
    APPENDIX_G = "investor_risk_disclosure"


class LegalAppendix(db.Model):
    __tablename__ = 'legal_appendices'
    
    id = Column(Integer, primary_key=True)
    appendix_type = Column(Enum(LegalAppendixType), nullable=False, unique=True)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=True)
    file_url = Column(String(500), nullable=True)
    examples = Column(Text, nullable=True)
    version = Column(String(20), default='1.0')
    is_active = Column(Boolean, default=True)
    effective_date = Column(Date, nullable=True)
    last_reviewed_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    last_reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    reviewer = relationship("User")
    
    def __repr__(self):
        return f"<LegalAppendix {self.title}>"


class PropertyMediaType(enum.Enum):
    FEATURED_IMAGE = "featured_image"
    GALLERY_IMAGE = "gallery_image"
    DOCUMENT = "document"


class PropertyMedia(db.Model):
    """Track all media files uploaded via admin for properties"""
    __tablename__ = 'property_media'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='CASCADE'), nullable=False)
    media_type = Column(Enum(PropertyMediaType), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    file_url = Column(String(500), nullable=False)
    mime_type = Column(String(100), nullable=True)
    file_size = Column(Integer, nullable=True)
    display_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    uploaded_via_admin = Column(Boolean, default=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    locked_at = Column(DateTime, nullable=True)
    original_property_id = Column(UUID(as_uuid=True), nullable=True)
    
    parent_property = relationship("Property", back_populates="media_files")
    uploader = relationship("User")
    
    @staticmethod
    def validate_property_id_on_insert(mapper, connection, target):
        """Ensure property_id is set during INSERT - database constraint handles NOT NULL"""
        if target.property_id is None:
            raise ValueError("PropertyMedia.property_id must be set when creating media")
        if target.original_property_id is None:
            target.original_property_id = target.property_id
    
    @staticmethod
    def validate_property_id_on_update(mapper, connection, target):
        """Prevent property_id from being nullified or changed during UPDATE"""
        if target.property_id is None:
            if target.original_property_id:
                target.property_id = target.original_property_id
            else:
                result = connection.execute(
                    db.text("SELECT property_id FROM property_media WHERE id = :id"),
                    {'id': target.id}
                )
                row = result.fetchone()
                if row and row[0]:
                    target.property_id = row[0]
                    target.original_property_id = row[0]
        if target.original_property_id and target.property_id != target.original_property_id:
            target.property_id = target.original_property_id
        if not target.original_property_id and target.property_id:
            target.original_property_id = target.property_id
    
    def get_is_image(self):
        return self.mime_type and self.mime_type.startswith('image/')
    
    def get_file_extension(self):
        if self.original_filename:
            parts = self.original_filename.rsplit('.', 1)
            return parts[-1].lower() if len(parts) > 1 else ''
        return ''
    
    def __repr__(self):
        return f"<PropertyMedia {self.media_type.value}: {self.original_filename}>"


class PropertyDocument(db.Model):
    __tablename__ = 'property_documents'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id = Column(UUID(as_uuid=True), ForeignKey('properties.id', ondelete='CASCADE'), nullable=False)
    name = Column(String(255), nullable=False)
    file_url = Column(String(500), nullable=False)
    file_type = Column(String(100), nullable=True)
    file_size = Column(Integer, nullable=True)
    document_category = Column(String(100), nullable=True)
    is_public = Column(Boolean, default=False)
    uploaded_via_admin = Column(Boolean, default=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    
    parent_property = relationship("Property", back_populates="uploaded_documents")
    uploader = relationship("User")
    
    def __repr__(self):
        return f"<PropertyDocument {self.name}>"


class FileAttachmentType(enum.Enum):
    KYC_DOCUMENT = "kyc_document"
    CONTRACT = "contract"
    INVESTMENT_PROOF = "investment_proof"
    PROPERTY_DOC = "property_doc"
    TEMPLATE = "template"
    LEGAL = "legal"
    OTHER = "other"


class FileAttachment(db.Model):
    __tablename__ = 'file_attachments'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_url = Column(String(500), nullable=True)
    file_type = Column(String(100), nullable=True)
    mime_type = Column(String(100), nullable=True)
    file_size = Column(Integer, nullable=True)
    attachment_type = Column(Enum(FileAttachmentType), default=FileAttachmentType.OTHER)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(UUID(as_uuid=True), nullable=True)
    description = Column(Text, nullable=True)
    is_public = Column(Boolean, default=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    uploader = relationship("User")
    
    @property
    def is_image(self):
        return self.mime_type and self.mime_type.startswith('image/')
    
    @property
    def is_pdf(self):
        return self.mime_type == 'application/pdf'
    
    @property
    def is_document(self):
        doc_types = ['application/pdf', 'application/msword', 
                     'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                     'application/vnd.ms-excel',
                     'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     'text/plain']
        return self.mime_type in doc_types
    
    @property
    def file_extension(self):
        if self.original_filename:
            parts = self.original_filename.rsplit('.', 1)
            return parts[-1].lower() if len(parts) > 1 else ''
        return ''
    
    def __repr__(self):
        return f"<FileAttachment {self.original_filename}>"


class ESignatureStatus(enum.Enum):
    DRAFT = "draft"
    SENT = "sent"
    VIEWED = "viewed"
    SIGNED = "signed"
    DECLINED = "declined"
    EXPIRED = "expired"


class DeletedItems(db.Model):
    """Tracks deleted records for audit and recovery purposes"""
    __tablename__ = 'deleted_items'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    item_type = Column(String(50), nullable=False)
    item_id = Column(String(100), nullable=False)
    item_data = Column(JSONB, nullable=True)
    deleted_at = Column(DateTime, default=func.current_timestamp())
    deleted_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    reason = Column(JSONB, nullable=True)
    
    deleter = relationship("User")
    
    def __repr__(self):
        return f"<DeletedItems {self.item_type}:{self.item_id}>"


class ESignatureRequest(db.Model):
    __tablename__ = 'esignature_requests'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey('documents.id'), nullable=True)
    contract_template_id = Column(UUID(as_uuid=True), ForeignKey('contract_templates.id'), nullable=True)
    investment_id = Column(UUID(as_uuid=True), ForeignKey('investments.id'), nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False)
    status = Column(Enum(ESignatureStatus), default=ESignatureStatus.DRAFT)
    provider = Column(String(50), default='manual')
    provider_envelope_id = Column(String(255), nullable=True)
    provider_document_id = Column(String(255), nullable=True)
    signing_url = Column(String(500), nullable=True)
    signed_document_url = Column(String(500), nullable=True)
    sent_at = Column(DateTime, nullable=True)
    viewed_at = Column(DateTime, nullable=True)
    signed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    reminder_count = Column(Integer, default=0)
    last_reminder_at = Column(DateTime, nullable=True)
    esign_metadata = Column(JSONB, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.current_timestamp())
    updated_at = Column(DateTime, default=func.current_timestamp(), onupdate=func.current_timestamp())
    
    document = relationship("Document", foreign_keys=[document_id])
    template = relationship("ContractTemplate")
    investment = relationship("Investment")
    signer = relationship("User", foreign_keys=[user_id])
    creator = relationship("User", foreign_keys=[created_by])
    
    def __repr__(self):
        return f"<ESignatureRequest {self.id} - {self.status.value}>"


from sqlalchemy import event
from sqlalchemy.orm import attributes

event.listen(PropertyMedia, 'before_insert', PropertyMedia.validate_property_id_on_insert)
event.listen(PropertyMedia, 'before_update', PropertyMedia.validate_property_id_on_update)
