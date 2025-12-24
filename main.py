import os
import uuid
import json
import secrets
import hashlib
import logging
from datetime import datetime, date, timedelta
from decimal import Decimal
from functools import wraps

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('pact_platform')

from flask import Flask, request, jsonify, render_template, redirect, url_for, flash, session, abort
from flask_babel import Babel
from flask_admin import Admin, AdminIndexView, expose
from flask_admin.contrib.sqla import ModelView
from flask_admin.actions import action
from flask_admin.form import SecureForm
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func, or_
from markupsafe import Markup

from models import (
    db, User, UserRole, KYC, KYCStatus, Property, PropertyStatus,
    SPV, SPVStatus, Shareholder, ContractTemplate, Investment, InvestmentStatus,
    Payment, PaymentStatus, Refund, Document, DocumentType, Wallet, WalletTransaction,
    Distribution, DistributionType, DistributionPayout, Account, JournalEntry, JournalLine,
    Event, FeesConfig, LedgerExport, AuditLog, Notification, Page, FormSubmission, SiteSettings,
    PerformanceWaterfall, ContractAgreement, ContractAgreementType, LegalAppendix, LegalAppendixType,
    PropertyDocument, FileAttachment, FileAttachmentType, ESignatureStatus, ESignatureRequest,
    DeletedItems, PropertyMedia, PropertyMediaType
)
from werkzeug.utils import secure_filename


app = Flask(__name__)

# 🔑 SECRET
app.secret_key = os.environ.get("SESSION_SECRET") or secrets.token_hex(32)

# 🟢 DATABASE (محلي مضمون)
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    DATABASE_URL = "postgresql://postgres:admin123@localhost:5432/flow_state"

app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL

# باقي الإعدادات
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_size": 5,
    "max_overflow": 2,
    "pool_recycle": 300,
    "pool_pre_ping": True,
    "pool_timeout": 30,
}
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["BABEL_DEFAULT_LOCALE"] = "en"

# ⛔️ مهم: بعد كل الإعدادات فقط
db.init_app(app)
babel = Babel(app)



def generate_reference_number():
    return f"INV-{datetime.now().strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"


def generate_slug(title):
    slug = title.lower().replace(' ', '-')
    slug = ''.join(c for c in slug if c.isalnum() or c == '-')
    return f"{slug}-{secrets.token_hex(4)}"


def create_notification(user_id, title, message, notification_type=None, reference_type=None, reference_id=None):
    """Create a notification for a user"""
    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        reference_type=reference_type,
        reference_id=reference_id
    )
    db.session.add(notification)
    logger.info(f"Notification created for user {user_id}: {title}")
    return notification


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        if not user or user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN]:
            if request.is_json:
                return jsonify({'error': 'Admin access required'}), 403
            flash('You do not have permission to access this page.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


def kyc_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        if not user or not user.kyc or user.kyc.status != KYCStatus.APPROVED:
            flash('Please complete your KYC verification to proceed.', 'warning')
            return redirect(url_for('kyc_onboarding'))
        return f(*args, **kwargs)
    return decorated_function


def has_role(*roles):
    """Generic role-based access control decorator. Accepts one or more UserRole values."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                if request.is_json:
                    return jsonify({'error': 'Authentication required'}), 401
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('login', next=request.url))
            user = db.session.get(User, session['user_id'])
            if not user or user.role not in roles:
                if request.is_json:
                    return jsonify({'error': 'Insufficient permissions'}), 403
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def compliance_required(f):
    """Decorator for compliance-only or admin access"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        allowed_roles = [UserRole.COMPLIANCE, UserRole.ADMIN, UserRole.SUPER_ADMIN]
        if not user or user.role not in allowed_roles:
            if request.is_json:
                return jsonify({'error': 'Compliance access required'}), 403
            flash('Compliance access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


def spv_manager_required(f):
    """Decorator for SPV manager or admin access"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        allowed_roles = [UserRole.SPV_MANAGER, UserRole.ADMIN, UserRole.SUPER_ADMIN]
        if not user or user.role not in allowed_roles:
            if request.is_json:
                return jsonify({'error': 'SPV Manager access required'}), 403
            flash('SPV Manager access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


def staff_required(f):
    """Decorator for any staff role (not investors)"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        staff_roles = [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.COMPLIANCE, UserRole.SPV_MANAGER]
        if not user or user.role not in staff_roles:
            if request.is_json:
                return jsonify({'error': 'Staff access required'}), 403
            flash('Staff access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


def get_current_user():
    if 'user_id' in session:
        return db.session.get(User, session['user_id'])
    return None


class SecureAdminIndexView(AdminIndexView):
    @expose('/')
    def index(self):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        user = db.session.get(User, session['user_id'])
        staff_roles = [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.COMPLIANCE, UserRole.SPV_MANAGER]
        if not user or user.role not in staff_roles:
            flash('Staff access required.', 'danger')
            return redirect(url_for('index'))

        stats = {
            'total_users': db.session.query(func.count(User.id)).scalar(),
            'total_properties': db.session.query(func.count(Property.id)).scalar(),
            'total_investments': db.session.query(func.count(Investment.id)).scalar(),
            'pending_kyc': db.session.query(func.count(KYC.id)).filter(KYC.status == KYCStatus.SUBMITTED).scalar(),
            'total_funding': db.session.query(func.sum(Property.current_funding)).scalar() or 0,
            'active_properties': db.session.query(func.count(Property.id)).filter(Property.status == PropertyStatus.FUNDING).scalar(),
        }
        return self.render('admin/index.html', stats=stats)


class SecureModelView(ModelView):
    extra_css = [
        'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.1/font/bootstrap-icons.css',
        'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap',
        '/static/css/admin-custom.css'
    ]

    def is_accessible(self):
        if 'user_id' not in session:
            return False
        user = db.session.get(User, session['user_id'])
        staff_roles = [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.COMPLIANCE, UserRole.SPV_MANAGER]
        return user and user.role in staff_roles

    def inaccessible_callback(self, name, **kwargs):
        flash('Please log in as staff to access this page.', 'warning')
        return redirect(url_for('login', next=request.url))


class UserAdminView(SecureModelView):
    column_list = ['email', 'first_name', 'last_name', 'role', 'is_active', 'quick_actions', 'created_at']
    column_searchable_list = ['email', 'first_name', 'last_name']
    column_filters = ['role', 'is_active', 'created_at']
    form_excluded_columns = ['password_hash', 'investments', 'wallet', 'documents']
    can_view_details = True
    details_template = 'admin/user_detail.html'
    column_labels = {'quick_actions': 'Quick Actions'}

    def _format_email_link(view, context, model, name):
        return Markup(f'<a href="{url_for("user.details_view", id=model.id)}">{model.email}</a>')

    def _format_quick_actions(view, context, model, name):
        kyc_status = 'Not Started'
        kyc_badge_class = 'secondary'
        if model.kyc:
            kyc_status = model.kyc.status.value.replace('_', ' ').title()
            if model.kyc.status.value == 'approved':
                kyc_badge_class = 'success'
            elif model.kyc.status.value in ['pending', 'submitted', 'under_review']:
                kyc_badge_class = 'warning'
            else:
                kyc_badge_class = 'danger'

        investments_count = len(model.investments) if model.investments else 0
        documents_count = len(model.documents) if model.documents else 0

        html = f'''
        <div class="btn-group btn-group-sm" role="group">
            <a href="{url_for('admin_user_profile', user_id=model.id)}" class="btn btn-outline-primary" title="Profile" data-bs-toggle="tooltip">
                <i class="bi bi-person"></i>
            </a>
            <a href="{url_for('admin_user_kyc', user_id=model.id)}" class="btn btn-outline-{kyc_badge_class}" title="KYC: {kyc_status}" data-bs-toggle="tooltip">
                <i class="bi bi-shield-check"></i>
            </a>
            <a href="{url_for('admin_user_investments', user_id=model.id)}" class="btn btn-outline-info" title="Investments ({investments_count})" data-bs-toggle="tooltip">
                <i class="bi bi-wallet2"></i> <span class="badge bg-info">{investments_count}</span>
            </a>
            <a href="{url_for('admin_user_documents', user_id=model.id)}" class="btn btn-outline-secondary" title="Documents ({documents_count})" data-bs-toggle="tooltip">
                <i class="bi bi-folder"></i> <span class="badge bg-secondary">{documents_count}</span>
            </a>
            <a href="{url_for('admin_user_wallet', user_id=model.id)}" class="btn btn-outline-success" title="Wallet" data-bs-toggle="tooltip">
                <i class="bi bi-cash-stack"></i>
            </a>
        </div>
        '''
        return Markup(html)

    column_formatters = {'email': _format_email_link, 'quick_actions': _format_quick_actions}

    @action('activate', 'Activate Users', 'Are you sure you want to activate selected users?')
    def action_activate(self, ids):
        try:
            count = User.query.filter(User.id.in_(ids)).update({'is_active': True}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} users activated.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('deactivate', 'Deactivate Users', 'Are you sure you want to deactivate selected users?')
    def action_deactivate(self, ids):
        try:
            count = User.query.filter(User.id.in_(ids)).update({'is_active': False}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} users deactivated.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    def delete_model(self, model):
        """Override delete to log deleted users to DeletedItems and AuditLog"""
        try:
            investment_count = Investment.query.filter_by(investor_id=model.id).count()
            if investment_count > 0:
                flash(f'Cannot delete user "{model.email}" - they have {investment_count} investment(s). Cancel or refund investments first.', 'danger')
                return False

            current_user = get_current_user()
            user_data = {
                'id': str(model.id),
                'email': model.email,
                'first_name': model.first_name,
                'last_name': model.last_name,
                'role': model.role.value if model.role else None,
                'is_active': model.is_active,
                'created_at': model.created_at.isoformat() if model.created_at else None,
                'deleted_at': datetime.utcnow().isoformat()
            }

            deleted_item = DeletedItems(
                item_type='user',
                item_id=str(model.id),
                item_data=user_data,
                deleted_by=current_user.id if current_user else None,
                reason={'by': current_user.email if current_user else 'system', 'action': 'admin_delete'}
            )
            self.session.add(deleted_item)

            audit_log = AuditLog(
                user_id=current_user.id if current_user else None,
                action='DELETE_USER',
                entity_type='User',
                entity_id=model.id,
                old_values=user_data,
                new_values={'status': 'deleted', 'deleted_by': current_user.email if current_user else 'system'},
                ip_address=request.remote_addr if request else None,
                user_agent=request.headers.get('User-Agent', '') if request else None
            )
            self.session.add(audit_log)

            self.session.delete(model)
            self.session.commit()

            logger.info(f"Admin deleted user {model.id} ({model.email}), logged to DeletedItems and AuditLog")
            flash(f'User {model.email} deleted and logged successfully.', 'success')
            return True
        except Exception as ex:
            if not self.handle_view_exception(ex):
                flash(f'Failed to delete user: {str(ex)}', 'error')
            self.session.rollback()
            logger.error(f"Error deleting user {model.id}: {str(ex)}")
            return False


from wtforms import TextAreaField, StringField
from wtforms.widgets import TextArea

class JSONTextAreaField(TextAreaField):
    """Custom field that handles JSONB as plain text"""
    def process_formdata(self, valuelist):
        if valuelist:
            value = valuelist[0].strip()
            if not value:
                self.data = None
            else:
                try:
                    self.data = json.loads(value)
                except (json.JSONDecodeError, ValueError):
                    if value.startswith('[') or value.startswith('{'):
                        self.data = value
                    else:
                        lines = [line.strip() for line in value.split('\n') if line.strip()]
                        if len(lines) > 1:
                            self.data = lines
                        else:
                            self.data = value

    def _value(self):
        if self.data:
            if isinstance(self.data, (dict, list)):
                return json.dumps(self.data, indent=2)
            return str(self.data)
        return ''


class PropertyAdminView(SecureModelView):
    column_list = ['title', 'property_type', 'funding_target', 'current_funding', 'ticket_price', 'status', 'funding_progress', 'quick_actions', 'created_at']
    column_searchable_list = ['title', 'city', 'country']
    column_filters = ['status', 'property_type', 'created_at']
    form_excluded_columns = ['slug', 'investments', 'spv', 'documents', 'contract_templates', 'media_files', 'uploaded_documents', 'creator', 'featured_image_url', 'gallery_images', 'documents_list']
    column_labels = {'quick_actions': 'Actions'}

    def _format_quick_actions(view, context, model, name):
        html = f'''
        <div class="btn-group btn-group-sm" role="group">
            <a href="{url_for('view_property', property_id=model.id)}" target="_blank" class="btn btn-outline-success" title="View as Investor" data-bs-toggle="tooltip">
                <i class="bi bi-eye"></i>
            </a>
            <a href="{url_for('property.edit_view', id=model.id)}" class="btn btn-outline-primary" title="Edit" data-bs-toggle="tooltip">
                <i class="bi bi-pencil"></i>
            </a>
            <a href="{url_for('admin_property_investors', property_id=model.id)}" class="btn btn-outline-info" title="Investors" data-bs-toggle="tooltip">
                <i class="bi bi-people"></i>
            </a>
        </div>
        '''
        return Markup(html)

    form_overrides = {
        'content_blocks': JSONTextAreaField,
        'extra_fields': JSONTextAreaField,
        'documents_requested': JSONTextAreaField,
    }

    form_args = {
        'content_blocks': {'label': 'Content Blocks (plain text or JSON)', 'description': 'Enter content or JSON blocks'},
        'extra_fields': {'label': 'Extra Fields (key: value format or JSON)', 'description': 'Enter additional fields'},
        'documents_requested': {'label': 'Documents Requested (one per line or JSON)', 'description': 'List required documents'},
    }

    def _format_funding_progress(view, context, model, name):
        if model.funding_target and model.funding_target > 0:
            progress = (float(model.current_funding or 0) / float(model.funding_target)) * 100
            color = 'success' if progress >= 100 else 'primary' if progress >= 50 else 'warning'
            return Markup(f'<div class="progress" style="width:100px;height:20px;"><div class="progress-bar bg-{color}" style="width:{min(progress, 100):.1f}%">{progress:.1f}%</div></div>')
        return "N/A"

    column_formatters = {
        'funding_progress': _format_funding_progress,
        'quick_actions': _format_quick_actions
    }

    edit_template = 'admin/property_edit.html'
    create_template = 'admin/property_create.html'

    def on_model_change(self, form, model, is_created):
        pass

    def create_model(self, form):
        try:
            model = self.model()
            form.populate_obj(model)

            if not model.slug:
                model.slug = generate_slug(model.title)

            publish_after_save = request.form.get('publish_after_save')
            if publish_after_save:
                flash('New properties must first be saved as draft. Upload images then publish.', 'warning')

            self.session.add(model)
            self.session.commit()
        except Exception as ex:
            if not self.handle_view_exception(ex):
                flash(f'Failed to create record. {str(ex)}', 'error')
            self.session.rollback()
            return False
        else:
            self.after_model_change(form, model, True)
        return model

    def update_model(self, form, model):
        try:
            model_id = model.id

            cached_media = {}
            if model.media_files:
                for media in model.media_files:
                    cached_media[media.id] = {
                        'property_id': model_id,
                        'original_property_id': media.original_property_id if media.original_property_id else model_id
                    }

            cached_docs = {}
            if model.uploaded_documents:
                for doc in model.uploaded_documents:
                    cached_docs[doc.id] = {'property_id': model_id}

            form.populate_obj(model)

            if not model.slug:
                model.slug = generate_slug(model.title)

            for media_id, cached_values in cached_media.items():
                media_obj = db.session.get(PropertyMedia, media_id)
                if media_obj:
                    media_obj.property_id = model_id
                    if not media_obj.original_property_id:
                        media_obj.original_property_id = cached_values['original_property_id']

            for doc_id, cached_values in cached_docs.items():
                doc_obj = db.session.get(PropertyDocument, doc_id)
                if doc_obj:
                    doc_obj.property_id = model_id

            publish_after_save = request.form.get('publish_after_save')
            if publish_after_save and model.status == PropertyStatus.DRAFT:
                db.session.flush()

                validation_errors = validate_property_media_for_publish(model.id)
                if validation_errors:
                    flash('Cannot publish: ' + '; '.join(validation_errors), 'error')
                else:
                    now = datetime.utcnow()
                    for media_id in cached_media.keys():
                        media_obj = db.session.get(PropertyMedia, media_id)
                        if media_obj and media_obj.property_id == model_id:
                            if not media_obj.locked_at:
                                media_obj.locked_at = now
                            if not media_obj.original_property_id:
                                media_obj.original_property_id = model_id
                    model.status = PropertyStatus.PUBLISHED
                    if not model.published_at:
                        model.published_at = now

            db.session.commit()
        except Exception as ex:
            if not self.handle_view_exception(ex):
                flash(f'Failed to update record. {str(ex)}', 'error')
            db.session.rollback()
            return False
        else:
            self.after_model_change(form, model, False)
        return True

    def delete_model(self, model):
        """Override delete to prevent deletion of properties with investments"""
        try:
            investment_count = Investment.query.filter_by(property_id=model.id).count()
            if investment_count > 0:
                flash(f'Cannot delete property "{model.title}" - it has {investment_count} investment(s). Cancel or refund investments first.', 'danger')
                return False

            current_user = get_current_user()
            old_values = {
                'id': str(model.id),
                'title': model.title,
                'status': model.status.value if model.status else None,
                'funding_target': float(model.funding_target) if model.funding_target else 0,
                'current_funding': float(model.current_funding) if model.current_funding else 0,
                'created_at': model.created_at.isoformat() if model.created_at else None,
                'deleted_at': datetime.utcnow().isoformat()
            }

            deleted_item = DeletedItems(
                item_type='property',
                item_id=str(model.id),
                item_data=old_values,
                deleted_by=current_user.id if current_user else None,
                reason={'by': current_user.email if current_user else 'system', 'action': 'admin_delete'}
            )
            self.session.add(deleted_item)

            audit_log = AuditLog(
                user_id=current_user.id if current_user else None,
                action='DELETE_PROPERTY',
                entity_type='Property',
                entity_id=model.id,
                old_values=old_values,
                new_values={'status': 'deleted', 'deleted_by': current_user.email if current_user else 'system'},
                ip_address=request.remote_addr if request else None,
                user_agent=request.headers.get('User-Agent', '') if request else None
            )
            self.session.add(audit_log)
            self.session.delete(model)
            self.session.commit()

            logger.info(f"Admin deleted property {model.id}, logged to DeletedItems and AuditLog")
            flash(f'Property "{model.title}" deleted and logged successfully.', 'success')
            return True
        except Exception as ex:
            if not self.handle_view_exception(ex):
                flash(f'Failed to delete record: {str(ex)}', 'error')
            self.session.rollback()
            logger.error(f"Error deleting property {model.id}: {str(ex)}")
            return False

    @action('publish', 'Publish Properties', 'Are you sure you want to publish selected properties?')
    def action_publish(self, ids):
        try:
            count = 0
            skipped = []
            for prop in Property.query.filter(Property.id.in_(ids), Property.status == PropertyStatus.DRAFT).all():
                validation_errors = validate_property_media_for_publish(prop.id)
                if validation_errors:
                    skipped.append(f"{prop.title}: {'; '.join(validation_errors)}")
                    continue
                prop.status = PropertyStatus.PUBLISHED
                if not prop.slug:
                    prop.slug = generate_slug(prop.title)
                if not prop.published_at:
                    prop.published_at = datetime.utcnow()
                count += 1
            db.session.commit()
            if count > 0:
                flash(f'{count} properties published.', 'success')
            if skipped:
                flash(f'Skipped {len(skipped)} properties due to missing media: {"; ".join(skipped)}', 'warning')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('start_funding', 'Start Funding', 'Are you sure you want to start funding for selected properties?')
    def action_start_funding(self, ids):
        try:
            count = 0
            for prop in Property.query.filter(Property.id.in_(ids), Property.status == PropertyStatus.PUBLISHED).all():
                prop.status = PropertyStatus.FUNDING
                prop.funding_start_date = date.today()
                if prop.funding_duration_days:
                    prop.funding_end_date = date.today() + timedelta(days=prop.funding_duration_days)
                if not prop.spv:
                    spv = SPV(
                        name=f"SPV-{prop.title[:20]}",
                        property=prop,
                        registration_number=f"SPV-{secrets.token_hex(6).upper()}",
                        total_shares=prop.total_tickets or 100,
                        share_price=prop.ticket_price or Decimal('1000')
                    )
                    db.session.add(spv)
                count += 1
            db.session.commit()
            flash(f'{count} properties funding started with SPVs created.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('close_funding', 'Close Funding', 'Are you sure you want to close funding for selected properties?')
    def action_close_funding(self, ids):
        try:
            count = 0
            for prop in Property.query.filter(Property.id.in_(ids), Property.status == PropertyStatus.FUNDING).all():
                if prop.current_funding >= prop.funding_target:
                    prop.status = PropertyStatus.FUNDED
                else:
                    prop.status = PropertyStatus.CLOSED
                count += 1
            db.session.commit()
            flash(f'{count} properties closed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class InvestmentAdminView(SecureModelView):
    column_list = ['reference_number', 'investor', 'property', 'amount', 'tickets_purchased', 'status', 'payment_status', 'quick_actions', 'created_at']
    column_searchable_list = ['reference_number']
    column_filters = ['status', 'created_at']
    can_view_details = True
    details_template = 'admin/investment_detail.html'
    column_labels = {
        'reference_number': 'Reference #',
        'tickets_purchased': 'Tickets',
        'payment_status': 'Payment',
        'quick_actions': 'Actions'
    }

    def _format_reference_link(view, context, model, name):
        return Markup(f'<a href="{url_for("investment.details_view", id=model.id)}" class="fw-bold text-primary">{model.reference_number}</a>')

    def _format_investor_link(view, context, model, name):
        if model.investor:
            return Markup(f'<a href="{url_for("user.details_view", id=model.investor.id)}">{model.investor.full_name}</a>')
        return "N/A"

    def _format_property_link(view, context, model, name):
        if model.property:
            return Markup(f'<a href="{url_for("property.edit_view", id=model.property.id)}">{model.property.title[:30]}...</a>' if len(model.property.title) > 30 else f'<a href="{url_for("property.edit_view", id=model.property.id)}">{model.property.title}</a>')
        return "N/A"

    def _format_amount(view, context, model, name):
        amount = model.amount or 0
        return Markup(f'<span class="fw-bold">${amount:,.2f}</span>')

    def _format_status_badge(view, context, model, name):
        status_colors = {
            'PENDING': 'warning',
            'CONTRACT_SENT': 'info',
            'CONTRACT_SIGNED': 'primary',
            'PAYMENT_PENDING': 'secondary',
            'PAYMENT_RECEIVED': 'success',
            'COMPLETED': 'success',
            'CANCELLED': 'danger',
            'REFUNDED': 'dark'
        }
        color = status_colors.get(model.status.name, 'secondary')
        return Markup(f'<span class="badge bg-{color}">{model.status.value.replace("_", " ").title()}</span>')

    def _format_payment_status(view, context, model, name):
        payment = Payment.query.filter_by(investment_id=model.id).first()
        if payment:
            status_colors = {
                'PENDING': 'warning',
                'PROCESSING': 'info',
                'COMPLETED': 'success',
                'FAILED': 'danger',
                'REFUNDED': 'dark'
            }
            color = status_colors.get(payment.status.name, 'secondary')
            return Markup(f'<span class="badge bg-{color}">{payment.status.value.title()}</span>')
        return Markup('<span class="badge bg-light text-muted">No Payment</span>')

    def _format_quick_actions(view, context, model, name):
        html = f'''
        <div class="btn-group btn-group-sm" role="group">
            <a href="{url_for('investment.details_view', id=model.id)}" class="btn btn-outline-primary" title="View Details" data-bs-toggle="tooltip">
                <i class="bi bi-eye"></i>
            </a>
            <a href="{url_for('admin_user_profile', user_id=model.investor_id)}" class="btn btn-outline-secondary" title="View Investor" data-bs-toggle="tooltip">
                <i class="bi bi-person"></i>
            </a>
            <a href="{url_for('property.edit_view', id=model.property_id)}" class="btn btn-outline-info" title="View Property" data-bs-toggle="tooltip">
                <i class="bi bi-building"></i>
            </a>
        </div>
        '''
        return Markup(html)

    column_formatters = {
        'reference_number': _format_reference_link,
        'investor': _format_investor_link,
        'property': _format_property_link,
        'amount': _format_amount,
        'status': _format_status_badge,
        'payment_status': _format_payment_status,
        'quick_actions': _format_quick_actions
    }

    @action('confirm_payment', 'Confirm Payment', 'Confirm payment for selected investments?')
    def action_confirm_payment(self, ids):
        try:
            count = 0
            for inv in Investment.query.filter(Investment.id.in_(ids), Investment.status.in_([InvestmentStatus.PAYMENT_PENDING, InvestmentStatus.CONTRACT_SIGNED])).all():
                inv.status = InvestmentStatus.COMPLETED
                prop = inv.property
                prop.current_funding = (prop.current_funding or 0) + inv.amount
                prop.tickets_sold = (prop.tickets_sold or 0) + inv.tickets_purchased

                payment = Payment.query.filter_by(investment_id=inv.id).first()
                if payment:
                    payment.status = PaymentStatus.COMPLETED
                    payment.processed_at = datetime.utcnow()

                if inv.investor.wallet:
                    transaction = WalletTransaction(
                        wallet=inv.investor.wallet,
                        transaction_type='investment',
                        amount=-inv.amount,
                        description=f"Investment in {prop.title}",
                        reference_id=str(inv.id)
                    )
                    db.session.add(transaction)

                if prop.spv and prop.spv.status == SPVStatus.ACTIVE:
                    existing_sh = Shareholder.query.filter_by(spv_id=prop.spv.id, investment_id=inv.id).first()
                    if not existing_sh:
                        total_investment = db.session.query(func.sum(Investment.amount)).filter(
                            Investment.property_id == prop.id,
                            Investment.status == InvestmentStatus.COMPLETED
                        ).scalar() or inv.amount
                        shareholder = Shareholder(
                            spv=prop.spv,
                            investor_id=inv.investor_id,
                            investment=inv,
                            shares_owned=inv.tickets_purchased,
                            share_percentage=(float(inv.amount) / float(total_investment)) * 100,
                            certificate_number=f"CERT-{str(prop.spv.id)[:8].upper()}-{secrets.token_hex(4).upper()}",
                            issue_date=date.today()
                        )
                        db.session.add(shareholder)
                count += 1
            db.session.commit()
            flash(f'{count} investments confirmed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('cancel', 'Cancel Investments', 'Cancel selected investments?')
    def action_cancel(self, ids):
        try:
            count = Investment.query.filter(Investment.id.in_(ids), Investment.status == InvestmentStatus.PENDING).update({'status': InvestmentStatus.CANCELLED}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} investments cancelled.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class PaymentAdminView(SecureModelView):
    column_list = ['investment', 'investor', 'amount', 'currency', 'status', 'payment_method', 'quick_actions', 'created_at']
    column_filters = ['status', 'payment_method', 'created_at']
    column_labels = {
        'processed_at': 'Processed',
        'quick_actions': 'Actions'
    }

    def _format_investment_link(view, context, model, name):
        if model.investment:
            return Markup(f'<a href="{url_for("investment.details_view", id=model.investment.id)}">{model.investment.reference_number}</a>')
        return "N/A"

    def _format_investor(view, context, model, name):
        if model.investment and model.investment.investor:
            investor = model.investment.investor
            return Markup(f'<a href="{url_for("user.details_view", id=investor.id)}">{investor.full_name}</a>')
        return "N/A"

    def _format_amount(view, context, model, name):
        amount = model.amount or 0
        currency = model.currency or 'USD'
        symbol = {'USD': '$', 'EUR': '€', 'GBP': '£'}.get(currency, currency + ' ')
        return Markup(f'<span class="fw-bold">{symbol}{amount:,.2f}</span>')

    def _format_status_badge(view, context, model, name):
        status_colors = {
            'PENDING': 'warning',
            'PROCESSING': 'info',
            'COMPLETED': 'success',
            'FAILED': 'danger',
            'REFUNDED': 'dark'
        }
        color = status_colors.get(model.status.name, 'secondary')
        icon = {'COMPLETED': 'check-circle', 'FAILED': 'x-circle', 'PENDING': 'clock', 'PROCESSING': 'arrow-repeat', 'REFUNDED': 'arrow-counterclockwise'}.get(model.status.name, 'question-circle')
        return Markup(f'<span class="badge bg-{color}"><i class="bi bi-{icon} me-1"></i>{model.status.value.title()}</span>')

    def _format_payment_method(view, context, model, name):
        method = model.payment_method or 'Unknown'
        icons = {'card': 'credit-card', 'bank_transfer': 'bank', 'wire': 'bank2', 'crypto': 'currency-bitcoin', 'stripe': 'stripe'}
        icon = icons.get(method.lower(), 'cash')
        return Markup(f'<i class="bi bi-{icon} me-1"></i>{method.replace("_", " ").title()}')

    def _format_quick_actions(view, context, model, name):
        actions_html = f'''
        <div class="btn-group btn-group-sm" role="group">
            <a href="{url_for('investment.details_view', id=model.investment_id)}" class="btn btn-outline-primary" title="View Investment" data-bs-toggle="tooltip">
                <i class="bi bi-receipt"></i>
            </a>'''
        if model.investment and model.investment.investor:
            actions_html += f'''
            <a href="{url_for('admin_user_profile', user_id=model.investment.investor_id)}" class="btn btn-outline-secondary" title="View Investor" data-bs-toggle="tooltip">
                <i class="bi bi-person"></i>
            </a>'''
        if model.receipt_url:
            actions_html += f'''
            <a href="{model.receipt_url}" target="_blank" class="btn btn-outline-success" title="View Receipt" data-bs-toggle="tooltip">
                <i class="bi bi-file-text"></i>
            </a>'''
        actions_html += '</div>'
        return Markup(actions_html)

    column_formatters = {
        'investment': _format_investment_link,
        'investor': _format_investor,
        'amount': _format_amount,
        'status': _format_status_badge,
        'payment_method': _format_payment_method,
        'quick_actions': _format_quick_actions
    }

    @action('mark_completed', 'Mark Completed', 'Mark selected payments as completed?')
    def action_mark_completed(self, ids):
        try:
            count = 0
            for payment in Payment.query.filter(Payment.id.in_(ids), Payment.status == PaymentStatus.PENDING).all():
                payment.status = PaymentStatus.COMPLETED
                payment.processed_at = datetime.utcnow()
                count += 1
            db.session.commit()
            flash(f'{count} payments marked as completed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('mark_failed', 'Mark Failed', 'Mark selected payments as failed?')
    def action_mark_failed(self, ids):
        try:
            count = Payment.query.filter(Payment.id.in_(ids), Payment.status == PaymentStatus.PENDING).update({'status': PaymentStatus.FAILED}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} payments marked as failed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class KYCAdminView(SecureModelView):
    column_list = ['user', 'user_email', 'status', 'nationality', 'id_type', 'accredited_investor', 'submitted_at', 'quick_actions']
    column_filters = ['status', 'accredited_investor', 'submitted_at']
    can_view_details = True
    column_labels = {
        'user': 'Full Name',
        'user_email': 'Email',
        'quick_actions': 'Actions'
    }

    def _format_user_link(view, context, model, name):
        if model.user:
            return Markup(f'<a href="{url_for("user.details_view", id=model.user.id)}" class="fw-bold">{model.user.full_name}</a>')
        return "N/A"

    def _format_user_email(view, context, model, name):
        if model.user:
            return Markup(f'<a href="mailto:{model.user.email}">{model.user.email}</a>')
        return "N/A"

    def _format_status_badge(view, context, model, name):
        status_colors = {
            'pending': 'secondary',
            'submitted': 'warning',
            'under_review': 'info',
            'approved': 'success',
            'rejected': 'danger',
            'expired': 'dark'
        }
        color = status_colors.get(model.status.value, 'secondary')
        return Markup(f'<span class="badge bg-{color}">{model.status.value.replace("_", " ").title()}</span>')

    def _format_quick_actions(view, context, model, name):
        html = f'''
        <div class="btn-group btn-group-sm" role="group">
            <a href="{url_for('admin_user_kyc', user_id=model.user_id)}" class="btn btn-outline-primary" title="View Full KYC Details" data-bs-toggle="tooltip">
                <i class="bi bi-eye"></i> Review
            </a>
            <a href="{url_for('admin_user_profile', user_id=model.user_id)}" class="btn btn-outline-secondary" title="View User Profile" data-bs-toggle="tooltip">
                <i class="bi bi-person"></i>
            </a>
            <a href="{url_for('admin_user_documents', user_id=model.user_id)}" class="btn btn-outline-info" title="View Documents" data-bs-toggle="tooltip">
                <i class="bi bi-folder"></i>
            </a>
        </div>
        '''
        return Markup(html)

    column_formatters = {
        'user': _format_user_link,
        'user_email': _format_user_email,
        'status': _format_status_badge,
        'quick_actions': _format_quick_actions
    }

    @action('approve', 'Approve KYC', 'Approve KYC for selected users?')
    def action_approve(self, ids):
        try:
            user = get_current_user()
            count = 0
            for kyc in KYC.query.filter(KYC.id.in_(ids), KYC.status.in_([KYCStatus.SUBMITTED, KYCStatus.UNDER_REVIEW])).all():
                kyc.status = KYCStatus.APPROVED
                kyc.reviewed_at = datetime.utcnow()
                kyc.reviewed_by = str(user.id) if user else None
                count += 1
            db.session.commit()
            flash(f'{count} KYC applications approved.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('reject', 'Reject KYC', 'Reject KYC for selected users?')
    def action_reject(self, ids):
        try:
            user = get_current_user()
            count = 0
            for kyc in KYC.query.filter(KYC.id.in_(ids), KYC.status.in_([KYCStatus.SUBMITTED, KYCStatus.UNDER_REVIEW])).all():
                kyc.status = KYCStatus.REJECTED
                kyc.reviewed_at = datetime.utcnow()
                kyc.reviewed_by = str(user.id) if user else None
                count += 1
            db.session.commit()
            flash(f'{count} KYC applications rejected.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('mark_under_review', 'Mark Under Review', 'Mark selected as under review?')
    def action_mark_under_review(self, ids):
        try:
            count = KYC.query.filter(KYC.id.in_(ids), KYC.status == KYCStatus.SUBMITTED).update({'status': KYCStatus.UNDER_REVIEW}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} KYC applications marked as under review.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class SPVAdminView(SecureModelView):
    column_list = ['name', 'property', 'status', 'total_shares', 'share_price', 'created_at']
    column_filters = ['status', 'created_at']

    @action('activate', 'Activate SPVs', 'Activate selected SPVs?')
    def action_activate(self, ids):
        try:
            count = SPV.query.filter(SPV.id.in_(ids), SPV.status == SPVStatus.PENDING).update({'status': SPVStatus.ACTIVE}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} SPVs activated.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('issue_shares', 'Issue Shares', 'Issue shares for completed investments in selected SPVs?')
    def action_issue_shares(self, ids):
        try:
            count = 0
            for spv in SPV.query.filter(SPV.id.in_(ids)).all():
                process_spv_share_issuance(spv.property_id)
                count += 1
            db.session.commit()
            flash(f'Shares issued for {count} SPVs.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class DistributionAdminView(SecureModelView):
    column_list = ['spv', 'distribution_type', 'total_amount', 'net_amount', 'distribution_date', 'status', 'processed_at']
    column_filters = ['distribution_type', 'distribution_date', 'status']

    @action('process', 'Process Distributions', 'Process payouts for selected distributions?')
    def action_process(self, ids):
        try:
            count = 0
            for dist in Distribution.query.filter(Distribution.id.in_(ids), Distribution.processed_at.is_(None)).all():
                shareholders = Shareholder.query.filter_by(spv_id=dist.spv_id).all()
                total_shares = sum(sh.shares_owned for sh in shareholders) or 1
                amount_per_share = Decimal(str(dist.net_amount or dist.total_amount)) / Decimal(str(total_shares))

                for sh in shareholders:
                    payout_amount = amount_per_share * sh.shares_owned
                    payout = DistributionPayout(
                        distribution=dist,
                        shareholder=sh,
                        amount=payout_amount,
                        status='completed'
                    )
                    db.session.add(payout)

                    if sh.investor and sh.investor.wallet:
                        transaction = WalletTransaction(
                            wallet=sh.investor.wallet,
                            transaction_type='distribution',
                            amount=payout_amount,
                            description=f"Distribution from {dist.spv.name}",
                            reference_id=str(dist.id)
                        )
                        db.session.add(transaction)
                        sh.investor.wallet.balance = (sh.investor.wallet.balance or 0) + payout_amount

                dist.status = 'completed'
                dist.processed_at = datetime.utcnow()
                count += 1
            db.session.commit()
            flash(f'{count} distributions processed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class DocumentAdminView(SecureModelView):
    column_list = ['name', 'document_type', 'user', 'property', 'is_signed', 'created_at']
    column_filters = ['document_type', 'is_signed', 'created_at']


class ContractTemplateAdminView(SecureModelView):
    column_list = ['name', 'property', 'is_active', 'is_default', 'version', 'created_at']
    column_filters = ['is_active', 'is_default', 'created_at']

    @action('set_default', 'Set as Default', 'Set selected template as default for its property?')
    def action_set_default(self, ids):
        try:
            for template in ContractTemplate.query.filter(ContractTemplate.id.in_(ids)).all():
                ContractTemplate.query.filter(
                    ContractTemplate.property_id == template.property_id,
                    ContractTemplate.id != template.id
                ).update({'is_default': False}, synchronize_session=False)
                template.is_default = True
            db.session.commit()
            flash('Default templates updated.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('activate', 'Activate Templates', 'Activate selected templates?')
    def action_activate(self, ids):
        try:
            count = ContractTemplate.query.filter(ContractTemplate.id.in_(ids)).update({'is_active': True}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} templates activated.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class ShareholderAdminView(SecureModelView):
    column_list = ['investor', 'spv', 'shares_owned', 'share_percentage', 'certificate_number', 'issue_date']
    column_filters = ['issue_date']


class AccountAdminView(SecureModelView):
    column_list = ['account_code', 'account_name', 'account_type', 'is_active']
    column_filters = ['account_type', 'is_active']


class JournalEntryAdminView(SecureModelView):
    column_list = ['date', 'description', 'reference_type', 'posting_status', 'created_at']
    column_filters = ['date', 'reference_type', 'posting_status']

    @action('post', 'Post Entries', 'Mark selected journal entries as posted?')
    def action_post(self, ids):
        try:
            count = JournalEntry.query.filter(JournalEntry.id.in_(ids), JournalEntry.posting_status == 'COMMITTED').update({'posting_status': 'POSTED'}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} entries posted.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class FileAttachmentAdminView(SecureModelView):
    column_list = ['original_filename', 'attachment_type', 'file_size', 'mime_type', 'uploaded_by_user', 'created_at']
    column_searchable_list = ['original_filename', 'description']
    column_filters = ['attachment_type', 'mime_type', 'created_at']
    form_excluded_columns = ['uploaded_by']

    def _format_file_size(view, context, model, name):
        if model.file_size:
            if model.file_size < 1024:
                return f"{model.file_size} B"
            elif model.file_size < 1024 * 1024:
                return f"{model.file_size / 1024:.1f} KB"
            else:
                return f"{model.file_size / (1024 * 1024):.1f} MB"
        return "N/A"

    def _format_file_link(view, context, model, name):
        if model.file_url:
            icon = 'bi-file-earmark'
            ext = model.file_extension
            if ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                icon = 'bi-file-image'
            elif ext == 'pdf':
                icon = 'bi-file-pdf'
            elif ext in ['doc', 'docx']:
                icon = 'bi-file-word'
            elif ext in ['xls', 'xlsx']:
                icon = 'bi-file-excel'
            return Markup(f'<a href="{model.file_url}" target="_blank"><i class="bi {icon} me-1"></i>{model.original_filename}</a>')
        return model.original_filename or "N/A"

    column_formatters = {
        'file_size': _format_file_size,
        'original_filename': _format_file_link
    }

    @action('delete_files', 'Delete Selected Files', 'Are you sure you want to permanently delete these files?')
    def action_delete_files(self, ids):
        try:
            count = FileAttachment.query.filter(FileAttachment.id.in_(ids)).delete(synchronize_session=False)
            db.session.commit()
            flash(f'{count} files deleted.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class ESignatureRequestAdminView(SecureModelView):
    column_list = ['signer', 'status', 'provider', 'document', 'investment', 'sent_at', 'quick_actions', 'signed_at']
    column_searchable_list = ['provider_envelope_id']
    column_filters = ['status', 'provider', 'sent_at', 'signed_at']
    form_excluded_columns = ['created_by']
    can_view_details = True
    column_labels = {
        'reminder_count': 'Reminders',
        'quick_actions': 'Actions'
    }

    def _format_signer_link(view, context, model, name):
        if model.signer:
            return Markup(f'<a href="{url_for("user.details_view", id=model.signer.id)}">{model.signer.full_name}</a>')
        return "N/A"

    def _format_status(view, context, model, name):
        status_config = {
            'draft': {'color': 'secondary', 'icon': 'file-earmark'},
            'sent': {'color': 'info', 'icon': 'send'},
            'viewed': {'color': 'primary', 'icon': 'eye'},
            'signed': {'color': 'success', 'icon': 'check-circle'},
            'declined': {'color': 'danger', 'icon': 'x-circle'},
            'expired': {'color': 'warning', 'icon': 'clock-history'}
        }
        config = status_config.get(model.status.value, {'color': 'secondary', 'icon': 'question'})
        return Markup(f'<span class="badge bg-{config["color"]}"><i class="bi bi-{config["icon"]} me-1"></i>{model.status.value.title()}</span>')

    def _format_investment_link(view, context, model, name):
        if model.investment:
            return Markup(f'<a href="{url_for("investment.details_view", id=model.investment.id)}">{model.investment.reference_number}</a>')
        return "-"

    def _format_document_link(view, context, model, name):
        if model.document:
            return Markup(f'<a href="{model.document.file_url}" target="_blank"><i class="bi bi-file-pdf me-1"></i>{model.document.name[:25]}...</a>' if len(model.document.name) > 25 else f'<a href="{model.document.file_url}" target="_blank"><i class="bi bi-file-pdf me-1"></i>{model.document.name}</a>')
        return "-"

    def _format_reminders(view, context, model, name):
        count = model.reminder_count or 0
        if count == 0:
            return Markup('<span class="text-muted">-</span>')
        return Markup(f'<span class="badge bg-secondary">{count}</span>')

    def _format_quick_actions(view, context, model, name):
        actions_html = '<div class="btn-group btn-group-sm" role="group">'

        actions_html += f'''
            <a href="{url_for('admin_esign_detail', esign_id=model.id)}" class="btn btn-outline-primary" title="View Details" data-bs-toggle="tooltip">
                <i class="bi bi-eye"></i>
            </a>'''

        if model.status.value == 'draft':
            actions_html += f'''
            <button type="button" class="btn btn-outline-success" title="Send for Signature" data-bs-toggle="tooltip"
                    onclick="if(confirm('Send this document for signature?')) {{ fetch('/api/esign/{model.id}/send', {{method: 'POST'}}).then(() => location.reload()) }}">
                <i class="bi bi-send"></i>
            </button>'''
        elif model.status.value in ['sent', 'viewed']:
            actions_html += f'''
            <button type="button" class="btn btn-outline-success" title="Mark as Signed" data-bs-toggle="tooltip"
                    onclick="if(confirm('Mark this as signed?')) {{ fetch('/api/esign/{model.id}/mark-signed', {{method: 'POST'}}).then(() => location.reload()) }}">
                <i class="bi bi-check-lg"></i>
            </button>
            <button type="button" class="btn btn-outline-warning" title="Send Reminder" data-bs-toggle="tooltip"
                    onclick="fetch('/api/esign/{model.id}/remind', {{method: 'POST'}}).then(() => location.reload())">
                <i class="bi bi-bell"></i>
            </button>'''

        if model.document and model.document.file_url:
            actions_html += f'''
            <a href="{model.document.file_url}" target="_blank" class="btn btn-outline-info" title="View Document" data-bs-toggle="tooltip">
                <i class="bi bi-file-pdf"></i>
            </a>'''

        if model.signer_id:
            actions_html += f'''
            <a href="{url_for('admin_user_profile', user_id=model.signer_id)}" class="btn btn-outline-secondary" title="View Signer" data-bs-toggle="tooltip">
                <i class="bi bi-person"></i>
            </a>'''

        actions_html += '</div>'
        return Markup(actions_html)

    column_formatters = {
        'signer': _format_signer_link,
        'status': _format_status,
        'investment': _format_investment_link,
        'document': _format_document_link,
        'reminder_count': _format_reminders,
        'quick_actions': _format_quick_actions
    }

    @action('send', 'Send for Signature', 'Send selected requests for signature?')
    def action_send(self, ids):
        try:
            count = 0
            for esign in ESignatureRequest.query.filter(
                ESignatureRequest.id.in_(ids),
                ESignatureRequest.status == ESignatureStatus.DRAFT
            ).all():
                esign.status = ESignatureStatus.SENT
                esign.sent_at = datetime.utcnow()
                count += 1
            db.session.commit()
            flash(f'{count} signature requests sent.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('mark_signed', 'Mark as Signed', 'Mark selected requests as signed?')
    def action_mark_signed(self, ids):
        try:
            count = 0
            for esign in ESignatureRequest.query.filter(
                ESignatureRequest.id.in_(ids),
                ESignatureRequest.status.in_([ESignatureStatus.SENT, ESignatureStatus.VIEWED])
            ).all():
                esign.status = ESignatureStatus.SIGNED
                esign.signed_at = datetime.utcnow()
                if esign.investment:
                    esign.investment.status = InvestmentStatus.CONTRACT_SIGNED
                    esign.investment.contract_signed_at = datetime.utcnow()
                count += 1
            db.session.commit()
            flash(f'{count} signature requests marked as signed.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('send_reminder', 'Send Reminder', 'Send reminder for selected pending requests?')
    def action_send_reminder(self, ids):
        try:
            count = 0
            for esign in ESignatureRequest.query.filter(
                ESignatureRequest.id.in_(ids),
                ESignatureRequest.status.in_([ESignatureStatus.SENT, ESignatureStatus.VIEWED])
            ).all():
                esign.reminder_count = (esign.reminder_count or 0) + 1
                esign.last_reminder_at = datetime.utcnow()
                count += 1
            db.session.commit()
            flash(f'Reminder sent for {count} requests.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('mark_expired', 'Mark as Expired', 'Mark selected requests as expired?')
    def action_mark_expired(self, ids):
        try:
            count = ESignatureRequest.query.filter(
                ESignatureRequest.id.in_(ids),
                ESignatureRequest.status.in_([ESignatureStatus.SENT, ESignatureStatus.VIEWED])
            ).update({'status': ESignatureStatus.EXPIRED}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} requests marked as expired.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


admin = Admin(app, name='PACT Admin', index_view=SecureAdminIndexView())
admin.add_view(UserAdminView(User, db.session, name='Users', category='User Management'))
admin.add_view(KYCAdminView(KYC, db.session, name='KYC Applications', category='User Management'))
admin.add_view(PropertyAdminView(Property, db.session, name='Properties', category='Property Management'))
admin.add_view(SPVAdminView(SPV, db.session, name='SPVs', category='Property Management'))
admin.add_view(ContractTemplateAdminView(ContractTemplate, db.session, name='Contract Templates', category='Property Management'))
admin.add_view(InvestmentAdminView(Investment, db.session, name='Investments', category='Transactions'))
admin.add_view(PaymentAdminView(Payment, db.session, name='Payments', category='Transactions'))
admin.add_view(SecureModelView(Refund, db.session, name='Refunds', category='Transactions'))
admin.add_view(DocumentAdminView(Document, db.session, name='Documents', category='Documents'))
admin.add_view(ShareholderAdminView(Shareholder, db.session, name='Shareholders', category='SPV Management'))
admin.add_view(DistributionAdminView(Distribution, db.session, name='Distributions', category='SPV Management'))
admin.add_view(AccountAdminView(Account, db.session, name='Accounts', category='Accounting'))
admin.add_view(JournalEntryAdminView(JournalEntry, db.session, name='Journal Entries', category='Accounting'))
admin.add_view(FileAttachmentAdminView(FileAttachment, db.session, name='File Manager', category='Documents'))
admin.add_view(ESignatureRequestAdminView(ESignatureRequest, db.session, name='E-Signature Requests', category='Legal'))

class FeesConfigAdminView(SecureModelView):
    column_list = ['fee_type', 'rate', 'is_percentage', 'description', 'is_active', 'effective_date']
    column_filters = ['fee_type', 'is_active', 'effective_date']
    form_widget_args = {
        'description': {'rows': 3}
    }

class PerformanceWaterfallAdminView(SecureModelView):
    column_list = ['tier_name', 'tier_order', 'irr_min', 'irr_max', 'investor_share', 'pact_share', 'is_active']
    column_filters = ['is_active']
    column_default_sort = 'tier_order'
    form_widget_args = {
        'description': {'rows': 3}
    }

class ContractAgreementAdminView(SecureModelView):
    column_list = ['name', 'agreement_type', 'version', 'is_active', 'effective_date', 'created_at']
    column_filters = ['agreement_type', 'is_active', 'effective_date']
    form_excluded_columns = ['creator']

    form_overrides = {
        'sections': JSONTextAreaField,
        'covenants': JSONTextAreaField,
    }

    form_args = {
        'sections': {'label': 'Contract Sections (one per line or JSON)', 'description': 'Enter section titles, one per line'},
        'covenants': {'label': 'Covenants (one per line or JSON)', 'description': 'Enter covenants, one per line'},
        'template_content': {'label': 'Template Content', 'description': 'Full contract template text'},
    }

    form_widget_args = {
        'template_content': {'rows': 10},
        'sections': {'rows': 8},
        'covenants': {'rows': 8},
    }

class LegalAppendixAdminView(SecureModelView):
    column_list = ['title', 'appendix_type', 'version', 'is_active', 'effective_date', 'last_reviewed_at']
    column_filters = ['appendix_type', 'is_active', 'effective_date']
    form_excluded_columns = ['reviewer']

    form_widget_args = {
        'content': {'rows': 15},
        'examples': {'rows': 8},
    }

class PropertyDocumentAdminView(SecureModelView):
    column_list = ['name', 'property', 'file_type', 'document_category', 'is_public', 'created_at']
    column_filters = ['document_category', 'is_public', 'created_at']
    form_excluded_columns = ['uploader']

admin.add_view(FeesConfigAdminView(FeesConfig, db.session, name='Fees Config', category='Settings'))
admin.add_view(PerformanceWaterfallAdminView(PerformanceWaterfall, db.session, name='Performance Waterfall', category='Settings'))
admin.add_view(ContractAgreementAdminView(ContractAgreement, db.session, name='Contract Agreements', category='Settings'))
admin.add_view(LegalAppendixAdminView(LegalAppendix, db.session, name='Legal Appendices', category='Settings'))
admin.add_view(PropertyDocumentAdminView(PropertyDocument, db.session, name='Property Documents', category='Documents'))
admin.add_view(SecureModelView(LedgerExport, db.session, name='Ledger Exports', category='Accounting'))


class PageAdminView(SecureModelView):
    column_list = ['id', 'title', 'slug', 'is_published', 'page_type', 'created_at', 'updated_at']
    column_filters = ['is_published', 'page_type']
    column_searchable_list = ['title', 'slug']
    form_excluded_columns = ['form_submissions', 'creator']

    column_formatters = {
        'title': lambda v, c, m, p: Markup(f'<a href="/admin/page-editor/{m.id}">{m.title}</a>')
    }

    @action('publish', 'Publish Pages', 'Publish selected pages?')
    def action_publish(self, ids):
        try:
            count = Page.query.filter(Page.id.in_(ids)).update({'is_published': True}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} pages published.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')

    @action('unpublish', 'Unpublish Pages', 'Unpublish selected pages?')
    def action_unpublish(self, ids):
        try:
            count = Page.query.filter(Page.id.in_(ids)).update({'is_published': False}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} pages unpublished.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


class FormSubmissionAdminView(SecureModelView):
    column_list = ['id', 'page', 'form_name', 'submitted_at', 'is_read', 'ip_address']
    column_filters = ['is_read', 'submitted_at']
    can_create = False
    can_edit = False

    @action('mark_read', 'Mark as Read', 'Mark selected submissions as read?')
    def action_mark_read(self, ids):
        try:
            count = FormSubmission.query.filter(FormSubmission.id.in_(ids)).update({'is_read': True}, synchronize_session=False)
            db.session.commit()
            flash(f'{count} submissions marked as read.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')


admin.add_view(PageAdminView(Page, db.session, name='Pages', category='Website Builder'))
admin.add_view(FormSubmissionAdminView(FormSubmission, db.session, name='Form Submissions', category='Website Builder'))


@app.context_processor
def inject_user():
    return dict(current_user=get_current_user())


@app.route('/')
def index():
    properties = Property.query.filter(
        Property.status.in_([PropertyStatus.PUBLISHED, PropertyStatus.FUNDING])
    ).order_by(Property.created_at.desc()).limit(6).all()

    property_ids = [p.id for p in properties]
    featured_media = PropertyMedia.query.filter(
        PropertyMedia.property_id.in_(property_ids),
        PropertyMedia.media_type == PropertyMediaType.FEATURED_IMAGE,
        PropertyMedia.is_active == True
    ).all()
    featured_images = {m.property_id: m.file_url for m in featured_media}

    return render_template('index.html', properties=properties, featured_images=featured_images)


@app.route('/about')
def about_page():
    return render_template('about.html')


@app.route('/terms')
def terms_page():
    return render_template('terms.html')


@app.route('/privacy')
def privacy_page():
    return render_template('privacy.html')


@app.route('/risks')
def risks_page():
    return render_template('risks.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    logger.info(f"Registration page accessed from IP: {request.remote_addr}")
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()

        logger.debug(f"Registration attempt for email: {email}")

        if not email or not password:
            logger.warning(f"Registration failed - missing email or password")
            flash('Email and password are required.', 'danger')
            return render_template('register.html')

        if password != confirm_password:
            logger.warning(f"Registration failed - password mismatch for email: {email}")
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        if len(password) < 8:
            logger.warning(f"Registration failed - password too short for email: {email}")
            flash('Password must be at least 8 characters.', 'danger')
            return render_template('register.html')

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            logger.warning(f"Registration failed - email already exists: {email}")
            flash('An account with this email already exists.', 'danger')
            return render_template('register.html')

        user = User(
            email=email,
            password_hash=generate_password_hash(password),
            first_name=first_name,
            last_name=last_name,
            role=UserRole.INVESTOR
        )
        db.session.add(user)

        wallet = Wallet(user=user)
        db.session.add(wallet)

        kyc = KYC(user=user)
        db.session.add(kyc)

        db.session.commit()

        logger.info(f"New user registered successfully: {email} (ID: {user.id})")

        session['user_id'] = str(user.id)
        flash('Registration successful! Please complete your KYC verification.', 'success')
        return redirect(url_for('kyc_onboarding'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    logger.info(f"Login page accessed from IP: {request.remote_addr}")
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        logger.debug(f"Login attempt for email: {email}")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):
            if not user.is_active:
                logger.warning(f"Login failed - account deactivated: {email}")
                flash('Your account has been deactivated.', 'danger')
                return render_template('login.html')

            session['user_id'] = str(user.id)
            user.last_login = datetime.utcnow()
            db.session.commit()

            logger.info(f"User logged in successfully: {email} (ID: {user.id}, Role: {user.role.value})")

            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)

            if user.role in [UserRole.ADMIN, UserRole.SUPER_ADMIN]:
                return redirect(url_for('admin.index'))

            return redirect(url_for('investor_dashboard'))

        logger.warning(f"Login failed - invalid credentials for email: {email}")
        flash('Invalid email or password.', 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    user_id = session.get('user_id')
    logger.info(f"User logged out: {user_id}")
    session.pop('user_id', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/kyc', methods=['GET', 'POST'])
@login_required
def kyc_onboarding():
    user = get_current_user()
    kyc = user.kyc

    if not kyc:
        kyc = KYC(user=user)
        db.session.add(kyc)
        db.session.commit()

    if request.method == 'POST':
        kyc.date_of_birth = datetime.strptime(request.form.get('date_of_birth'), '%Y-%m-%d').date() if request.form.get('date_of_birth') else None
        kyc.nationality = request.form.get('nationality')
        kyc.country_of_residence = request.form.get('country_of_residence')
        kyc.address_line1 = request.form.get('address_line1')
        kyc.address_line2 = request.form.get('address_line2')
        kyc.city = request.form.get('city')
        kyc.state = request.form.get('state')
        kyc.postal_code = request.form.get('postal_code')
        kyc.id_type = request.form.get('id_type')
        kyc.id_number = request.form.get('id_number')
        kyc.accredited_investor = request.form.get('accredited_investor') == 'on'
        kyc.risk_acknowledgement = request.form.get('risk_acknowledgement') == 'on'
        kyc.terms_accepted = request.form.get('terms_accepted') == 'on'

        if kyc.terms_accepted and kyc.risk_acknowledgement:
            kyc.status = KYCStatus.SUBMITTED
            kyc.submitted_at = datetime.utcnow()
            flash('Your KYC application has been submitted for review.', 'success')
        else:
            kyc.status = KYCStatus.PENDING
            flash('Please accept the terms and risk acknowledgement to submit your KYC.', 'warning')

        db.session.commit()
        return redirect(url_for('investor_dashboard'))

    return render_template('kyc_onboarding.html', kyc=kyc)


@app.route('/properties')
def properties_list():
    page = request.args.get('page', 1, type=int)
    properties = Property.query.filter(
        Property.status.in_([PropertyStatus.PUBLISHED, PropertyStatus.FUNDING])
    ).order_by(Property.created_at.desc()).paginate(page=page, per_page=12)

    property_ids = [p.id for p in properties.items]
    featured_media = PropertyMedia.query.filter(
        PropertyMedia.property_id.in_(property_ids),
        PropertyMedia.media_type == PropertyMediaType.FEATURED_IMAGE,
        PropertyMedia.is_active == True
    ).all()
    featured_images = {m.property_id: m.file_url for m in featured_media}

    return render_template('properties.html', properties=properties, featured_images=featured_images)


@app.route('/properties/<slug>')
def property_detail(slug):
    property = Property.query.filter_by(slug=slug).first_or_404()

    featured_media = PropertyMedia.query.filter_by(
        property_id=property.id,
        media_type=PropertyMediaType.FEATURED_IMAGE,
        is_active=True
    ).order_by(PropertyMedia.created_at.desc()).first()

    gallery_media = PropertyMedia.query.filter_by(
        property_id=property.id,
        media_type=PropertyMediaType.GALLERY_IMAGE,
        is_active=True
    ).order_by(PropertyMedia.display_order, PropertyMedia.created_at.desc()).all()

    featured_image = featured_media.file_url if featured_media else property.featured_image_url
    gallery_images = [m.file_url for m in gallery_media] if gallery_media else property.gallery_images

    return render_template('property_detail.html', 
                          property=property,
                          featured_image=featured_image,
                          gallery_images=gallery_images)


@app.route('/property/view/<property_id>')
@staff_required
def view_property(property_id):
    """Admin preview of property (allows viewing unpublished properties)"""
    property = db.session.get(Property, property_id)
    if not property:
        flash('Property not found.', 'danger')
        return redirect(url_for('property.index_view'))

    featured_media = PropertyMedia.query.filter_by(
        property_id=property.id,
        media_type=PropertyMediaType.FEATURED_IMAGE,
        is_active=True
    ).order_by(PropertyMedia.created_at.desc()).first()

    gallery_media = PropertyMedia.query.filter_by(
        property_id=property.id,
        media_type=PropertyMediaType.GALLERY_IMAGE,
        is_active=True
    ).order_by(PropertyMedia.display_order, PropertyMedia.created_at.desc()).all()

    featured_image = featured_media.file_url if featured_media else property.featured_image_url
    gallery_images = [m.file_url for m in gallery_media] if gallery_media else property.gallery_images

    return render_template('property_detail.html', 
                          property=property,
                          featured_image=featured_image,
                          gallery_images=gallery_images)


@app.route('/invest/<property_id>', methods=['GET', 'POST'])
@login_required
@kyc_required
def invest(property_id):
    user = get_current_user()
    logger.info(f"Investment page accessed for property {property_id} by user {user.id}")

    property = db.session.get(Property, property_id)
    if not property or property.status not in [PropertyStatus.PUBLISHED, PropertyStatus.FUNDING]:
        logger.warning(f"Investment attempt on unavailable property: {property_id}")
        flash('This property is not available for investment.', 'danger')
        return redirect(url_for('properties_list'))

    if request.method == 'POST':
        tickets = int(request.form.get('tickets', 1))
        amount = Decimal(str(tickets)) * property.ticket_price

        logger.debug(f"Investment request: {tickets} tickets, amount: ${amount} for property {property.title}")

        if property.max_investment and amount > property.max_investment:
            logger.warning(f"Investment exceeds maximum: ${amount} > ${property.max_investment}")
            flash(f'Maximum investment is {property.max_investment}.', 'danger')
            return render_template('invest.html', property=property)

        if property.min_investment and amount < property.min_investment:
            logger.warning(f"Investment below minimum: ${amount} < ${property.min_investment}")
            flash(f'Minimum investment is {property.min_investment}.', 'danger')
            return render_template('invest.html', property=property)

        available_tickets = (property.total_tickets or 0) - (property.tickets_sold or 0)
        if property.total_tickets and tickets > available_tickets:
            logger.warning(f"Not enough tickets: requested {tickets}, available {available_tickets}")
            flash(f'Only {available_tickets} tickets are available.', 'danger')
            return render_template('invest.html', property=property)

        # Use dynamic fee rate from admin-configured FeesConfig
        platform_fee = calculate_fee(amount, 'platform_fee')
        net_amount = amount - platform_fee

        investment = Investment(
            investor=user,
            property=property,
            reference_number=generate_reference_number(),
            tickets_purchased=tickets,
            amount=amount,
            platform_fee=platform_fee,
            net_amount=net_amount,
            status=InvestmentStatus.PENDING
        )
        db.session.add(investment)
        db.session.commit()

        logger.info(f"Investment created: {investment.reference_number}, Amount: ${amount}, User: {user.id}, Property: {property.id}")

        return redirect(url_for('contract_review', investment_id=investment.id))

    # Get dynamic fee rate for display in template (convert to float for JavaScript)
    platform_fee_rate = float(get_fee_rate('platform_fee'))
    return render_template('invest.html', property=property, platform_fee_rate=platform_fee_rate)


@app.route('/contract/<investment_id>')
@login_required
def contract_review(investment_id):
    investment = db.session.get(Investment, investment_id)
    if not investment:
        flash('Investment not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    user = get_current_user()
    if str(investment.investor_id) != str(user.id):
        flash('You do not have access to this investment.', 'danger')
        return redirect(url_for('investor_dashboard'))

    template = ContractTemplate.query.filter_by(
        property_id=investment.property_id,
        is_active=True
    ).first()

    if not template:
        template = ContractTemplate.query.filter_by(is_default=True, is_active=True).first()

    # Get all active fee configurations for contract display (convert to float for template)
    fees_config = {
        'platform_fee': float(get_fee_rate('platform_fee')),
        'management_fee': float(get_fee_rate('annual_admin_fee')),
        'distribution_fee': float(get_fee_rate('distribution_fee')),
        'acquisition_fee': float(get_fee_rate('acquisition_fee'))
    }

    return render_template('contract_review.html', investment=investment, template=template, fees_config=fees_config)


@app.route('/sign-contract/<investment_id>', methods=['POST'])
@login_required
def sign_contract(investment_id):
    user = get_current_user()
    logger.info(f"Contract signing attempt for investment {investment_id} by user {user.id}")

    investment = db.session.get(Investment, investment_id)
    if not investment:
        logger.warning(f"Contract signing failed - investment not found: {investment_id}")
        flash('Investment not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if str(investment.investor_id) != str(user.id):
        logger.warning(f"Unauthorized contract signing attempt: user {user.id} for investment {investment_id}")
        flash('Unauthorized.', 'danger')
        return redirect(url_for('investor_dashboard'))

    investment.status = InvestmentStatus.CONTRACT_SIGNED
    investment.contract_signed_at = datetime.utcnow()

    document = Document(
        user=user,
        property=investment.property,
        name=f"Investment Contract - {investment.reference_number}",
        document_type=DocumentType.CONTRACT,
        file_url=f"/documents/contracts/{investment.id}.pdf",
        is_signed=True,
        signed_at=datetime.utcnow()
    )
    db.session.add(document)
    investment.contract = document

    db.session.commit()

    logger.info(f"Contract signed successfully: Investment {investment.reference_number}, User: {user.id}")

    return redirect(url_for('payment_page', investment_id=investment.id))


@app.route('/payment/<investment_id>')
@login_required
def payment_page(investment_id):
    investment = db.session.get(Investment, investment_id)
    if not investment:
        flash('Investment not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    user = get_current_user()
    if str(investment.investor_id) != str(user.id):
        flash('You do not have access to this payment.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if investment.status not in [InvestmentStatus.CONTRACT_SIGNED, InvestmentStatus.PAYMENT_PENDING]:
        flash('Please sign the contract first.', 'warning')
        return redirect(url_for('contract_review', investment_id=investment.id))

    investment.status = InvestmentStatus.PAYMENT_PENDING
    db.session.commit()

    return render_template('payment.html', investment=investment)


@app.route('/dashboard')
@login_required
def investor_dashboard():
    user = get_current_user()

    investments = Investment.query.filter_by(investor_id=user.id).order_by(Investment.created_at.desc()).all()

    wallet = user.wallet
    if not wallet:
        wallet = Wallet(user=user)
        db.session.add(wallet)
        db.session.commit()

    stats = {
        'total_invested': sum(i.amount for i in investments if i.status == InvestmentStatus.COMPLETED) or Decimal('0'),
        'active_investments': len([i for i in investments if i.status == InvestmentStatus.COMPLETED]),
        'pending_investments': len([i for i in investments if i.status in [InvestmentStatus.PENDING, InvestmentStatus.CONTRACT_SENT, InvestmentStatus.PAYMENT_PENDING]]),
        'total_returns': wallet.total_returns or Decimal('0'),
    }

    notifications = Notification.query.filter_by(user_id=user.id, is_read=False).order_by(Notification.created_at.desc()).limit(5).all()

    return render_template('dashboard.html', 
                          user=user, 
                          investments=investments, 
                          wallet=wallet, 
                          stats=stats,
                          notifications=notifications)


@app.route('/wallet')
@login_required
def wallet_page():
    user = get_current_user()
    wallet = user.wallet

    if not wallet:
        wallet = Wallet(user=user)
        db.session.add(wallet)
        db.session.commit()

    transactions = WalletTransaction.query.filter_by(wallet_id=wallet.id).order_by(WalletTransaction.created_at.desc()).limit(50).all()

    return render_template('wallet.html', wallet=wallet, transactions=transactions)


@app.route('/documents')
@login_required
def documents_page():
    user = get_current_user()
    documents = Document.query.filter_by(user_id=user.id).order_by(Document.created_at.desc()).all()
    return render_template('documents.html', documents=documents)


@app.route('/documents/<document_id>/delete', methods=['POST'])
@login_required
def delete_document(document_id):
    """Delete a document with logging"""
    document = db.session.get(Document, document_id)
    if not document:
        flash('Document not found.', 'danger')
        return redirect(url_for('documents_page'))

    user = get_current_user()
    if str(document.user_id) != str(user.id) and user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN]:
        flash('You do not have permission to delete this document.', 'danger')
        return redirect(url_for('documents_page'))

    try:
        doc_name = document.name
        audit_log = AuditLog(
            user_id=user.id,
            action='DELETE_DOCUMENT',
            entity_type='Document',
            entity_id=document.id,
            old_values={'name': doc_name, 'type': document.document_type.value if document.document_type else None},
            new_values={'status': 'deleted'},
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', '')
        )
        db.session.add(audit_log)
        db.session.delete(document)
        db.session.commit()
        flash(f'Document "{doc_name}" deleted successfully.', 'success')
        logger.info(f"User {user.id} deleted document {document_id}")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting document {document_id}: {str(e)}")
        flash(f'Error deleting document: {str(e)}', 'danger')

    return redirect(url_for('documents_page'))


@app.route('/portfolio')
@login_required
def portfolio_page():
    user = get_current_user()

    shareholdings = Shareholder.query.filter_by(investor_id=user.id).all()

    total_shares = sum(s.shares_owned for s in shareholdings)
    total_value = sum(s.shares_owned * (s.spv.share_price or Decimal('0')) for s in shareholdings if s.spv)

    distributions = []
    for sh in shareholdings:
        if sh.spv:
            dist_payments = DistributionPayment.query.filter_by(shareholder_id=sh.id).order_by(DistributionPayment.created_at.desc()).all()
            distributions.extend(dist_payments)

    distributions.sort(key=lambda x: x.created_at, reverse=True)
    total_distributions = sum(d.amount for d in distributions if d.status and d.status.value == 'paid')

    return render_template('portfolio.html', 
                          shareholdings=shareholdings,
                          distributions=distributions[:20],
                          total_shares=total_shares,
                          total_value=total_value,
                          total_distributions=total_distributions)


@app.route('/api/properties', methods=['POST'])
@admin_required
def api_create_property():
    data = request.get_json()

    property = Property(
        title=data['title'],
        slug=generate_slug(data['title']),
        description=data.get('description'),
        short_description=data.get('short_description'),
        property_type=data.get('property_type'),
        address=data.get('address'),
        city=data.get('city'),
        state=data.get('state'),
        country=data.get('country'),
        postal_code=data.get('postal_code'),
        funding_target=Decimal(str(data['funding_target'])),
        ticket_price=Decimal(str(data['ticket_price'])),
        min_investment=Decimal(str(data.get('min_investment', 0))) if data.get('min_investment') else None,
        max_investment=Decimal(str(data.get('max_investment', 0))) if data.get('max_investment') else None,
        total_tickets=data.get('total_tickets'),
        expected_roi=Decimal(str(data.get('expected_roi', 0))) if data.get('expected_roi') else None,
        expected_rental_yield=Decimal(str(data.get('expected_rental_yield', 0))) if data.get('expected_rental_yield') else None,
        investment_term_months=data.get('investment_term_months'),
        featured_image_url=data.get('featured_image_url'),
        gallery_images=data.get('gallery_images'),
        content_blocks=data.get('content_blocks'),
        extra_fields=data.get('extra_fields'),
        payment_link=data.get('payment_link'),
        documents_requested=data.get('documents_requested'),
        status=PropertyStatus.DRAFT,
        created_by=session['user_id']
    )

    db.session.add(property)
    db.session.commit()

    return jsonify({'success': True, 'property_id': str(property.id), 'slug': property.slug})


@app.route('/api/properties/<property_id>/publish', methods=['POST'])
@admin_required
def api_publish_property(property_id):
    property_uuid_obj = uuid.UUID(property_id) if isinstance(property_id, str) else property_id
    property_obj = db.session.get(Property, property_uuid_obj)
    if not property_obj:
        return jsonify({'error': 'Property not found'}), 404

    validation_errors = validate_property_media_for_publish(property_uuid_obj)
    if validation_errors:
        return jsonify({
            'error': 'Property cannot be published due to validation errors',
            'validation_errors': validation_errors,
            'message': 'Please upload required images via admin backend before publishing'
        }), 400

    now = datetime.utcnow()

    property_media = PropertyMedia.query.filter_by(
        property_id=property_uuid_obj,
        is_active=True
    ).all()

    for media in property_media:
        if not media.locked_at:
            media.locked_at = now
        if not media.original_property_id:
            media.original_property_id = property_uuid_obj

    property_obj.status = PropertyStatus.PUBLISHED
    property_obj.published_at = now

    if not property_obj.spv:
        spv = SPV(
            property=property_obj,
            name=f"SPV - {property_obj.title}",
            status=SPVStatus.PENDING,
            total_shares=property_obj.total_tickets or int(property_obj.funding_target / property_obj.ticket_price),
            share_price=property_obj.ticket_price
        )
        db.session.add(spv)

    db.session.commit()
    logger.info(f"Property {property_id} published successfully, {len(property_media)} media files locked at {now}")

    return jsonify({'success': True, 'status': property_obj.status.value})


@app.route('/api/properties/<property_id>/start-funding', methods=['POST'])
@admin_required
def api_start_funding(property_id):
    property = db.session.get(Property, property_id)
    if not property:
        return jsonify({'error': 'Property not found'}), 404

    property.status = PropertyStatus.FUNDING
    property.funding_start_date = date.today()
    db.session.commit()

    return jsonify({'success': True, 'status': property.status.value})


@app.route('/api/contract-templates', methods=['POST'])
@admin_required
def api_create_contract_template():
    data = request.get_json()

    template = ContractTemplate(
        name=data['name'],
        description=data.get('description'),
        property_id=data.get('property_id'),
        template_content=data.get('template_content'),
        template_file_url=data.get('template_file_url'),
        fillable_fields=data.get('fillable_fields'),
        autofill_rules=data.get('autofill_rules'),
        is_active=data.get('is_active', True),
        is_default=data.get('is_default', False),
        created_by=session['user_id']
    )

    db.session.add(template)
    db.session.commit()

    return jsonify({'success': True, 'template_id': str(template.id)})


@app.route('/api/investments/<investment_id>/confirm-payment', methods=['POST'])
@admin_required
def api_confirm_payment(investment_id):
    investment = db.session.get(Investment, investment_id)
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    data = request.get_json()

    payment = Payment(
        investment=investment,
        amount=investment.amount,
        status=PaymentStatus.COMPLETED,
        payment_method=data.get('payment_method', 'bank_transfer'),
        processed_at=datetime.utcnow()
    )
    db.session.add(payment)

    investment.status = InvestmentStatus.COMPLETED

    property = investment.property
    property.current_funding = (property.current_funding or Decimal('0')) + investment.amount
    property.tickets_sold = (property.tickets_sold or 0) + investment.tickets_purchased

    if property.current_funding >= property.funding_target:
        property.status = PropertyStatus.FUNDED
        if property.spv:
            property.spv.status = SPVStatus.ACTIVE
        process_spv_share_issuance(property.id)

    investor = investment.investor
    wallet = investor.wallet
    if wallet:
        wallet.total_invested = (wallet.total_invested or Decimal('0')) + investment.amount

    create_journal_entry(
        description=f"Investment received - {investment.reference_number}",
        lines=[
            {'account_code': '1100', 'amount': investment.amount, 'is_debit': True},
            {'account_code': '2100', 'amount': investment.net_amount, 'is_debit': False},
            {'account_code': '4100', 'amount': investment.platform_fee, 'is_debit': False},
        ],
        reference_type='investment',
        reference_id=investment.id
    )

    db.session.commit()

    return jsonify({'success': True, 'status': investment.status.value})


@app.route('/api/investments/<investment_id>/refund', methods=['POST'])
@admin_required
def api_refund_investment(investment_id):
    investment = db.session.get(Investment, investment_id)
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    data = request.get_json()

    refund = Refund(
        investment=investment,
        amount=investment.amount,
        reason=data.get('reason'),
        refund_type=data.get('refund_type', 'full'),
        status='completed',
        processed_at=datetime.utcnow(),
        processed_by=session['user_id']
    )
    db.session.add(refund)

    investment.status = InvestmentStatus.REFUNDED

    property = investment.property
    if property.current_funding:
        property.current_funding = max(Decimal('0'), property.current_funding - investment.amount)
    if property.tickets_sold:
        property.tickets_sold = max(0, property.tickets_sold - investment.tickets_purchased)

    create_journal_entry(
        description=f"Investment refund - {investment.reference_number}",
        lines=[
            {'account_code': '2100', 'amount': investment.net_amount, 'is_debit': True},
            {'account_code': '4100', 'amount': investment.platform_fee, 'is_debit': True},
            {'account_code': '1100', 'amount': investment.amount, 'is_debit': False},
        ],
        reference_type='refund',
        reference_id=refund.id
    )

    db.session.commit()

    return jsonify({'success': True, 'refund_id': str(refund.id)})


@app.route('/api/spv/<spv_id>/issue-shares', methods=['POST'])
@admin_required
def api_issue_shares(spv_id):
    spv = db.session.get(SPV, spv_id)
    if not spv:
        return jsonify({'error': 'SPV not found'}), 404

    investments = Investment.query.filter_by(
        property_id=spv.property_id,
        status=InvestmentStatus.COMPLETED
    ).all()

    total_investment = sum(i.amount for i in investments)

    for investment in investments:
        existing = Shareholder.query.filter_by(
            spv_id=spv.id,
            investment_id=investment.id
        ).first()

        if existing:
            continue

        share_percentage = (investment.amount / total_investment) * 100 if total_investment > 0 else 0

        shareholder = Shareholder(
            spv=spv,
            investor_id=investment.investor_id,
            investment=investment,
            shares_owned=investment.tickets_purchased,
            share_percentage=share_percentage,
            certificate_number=f"CERT-{str(spv.id)[:8].upper()}-{secrets.token_hex(4).upper()}",
            issue_date=date.today()
        )
        db.session.add(shareholder)

        cert = Document(
            user_id=investment.investor_id,
            property_id=spv.property_id,
            name=f"Share Certificate - {shareholder.certificate_number}",
            document_type=DocumentType.SHARE_CERTIFICATE,
            file_url=f"/documents/certificates/{shareholder.id}.pdf"
        )
        db.session.add(cert)
        shareholder.share_certificate_url = cert.file_url

    spv.status = SPVStatus.ACTIVE
    db.session.commit()

    return jsonify({'success': True, 'shareholders_count': len(investments)})


@app.route('/api/distributions', methods=['POST'])
@admin_required
def api_create_distribution():
    data = request.get_json()

    spv = db.session.get(SPV, data['spv_id'])
    if not spv:
        return jsonify({'error': 'SPV not found'}), 404

    total_amount = Decimal(str(data['total_amount']))
    platform_fee = total_amount * Decimal('0.10')
    net_amount = total_amount - platform_fee

    distribution = Distribution(
        spv=spv,
        distribution_type=DistributionType(data.get('distribution_type', 'rental')),
        total_amount=total_amount,
        platform_fee=platform_fee,
        net_amount=net_amount,
        distribution_date=datetime.strptime(data.get('distribution_date'), '%Y-%m-%d').date() if data.get('distribution_date') else date.today(),
        description=data.get('description'),
        status='pending'
    )
    db.session.add(distribution)
    db.session.flush()

    shareholders = Shareholder.query.filter_by(spv_id=spv.id, is_active=True).all()

    for shareholder in shareholders:
        payout_amount = net_amount * (shareholder.share_percentage / Decimal('100'))

        payout = DistributionPayout(
            distribution=distribution,
            shareholder=shareholder,
            amount=payout_amount,
            status='pending'
        )
        db.session.add(payout)

    db.session.commit()

    return jsonify({'success': True, 'distribution_id': str(distribution.id)})


@app.route('/api/distributions/<distribution_id>/process', methods=['POST'])
@admin_required
def api_process_distribution(distribution_id):
    distribution = db.session.get(Distribution, distribution_id)
    if not distribution:
        return jsonify({'error': 'Distribution not found'}), 404

    payouts = DistributionPayout.query.filter_by(distribution_id=distribution.id).all()

    for payout in payouts:
        shareholder = payout.shareholder
        investor = shareholder.investor
        wallet = investor.wallet

        if wallet:
            balance_before = wallet.balance
            wallet.balance = (wallet.balance or Decimal('0')) + payout.amount
            wallet.total_returns = (wallet.total_returns or Decimal('0')) + payout.amount

            transaction = WalletTransaction(
                wallet=wallet,
                transaction_type='distribution',
                amount=payout.amount,
                balance_before=balance_before,
                balance_after=wallet.balance,
                reference_type='distribution_payout',
                reference_id=payout.id,
                description=f"Distribution from {distribution.spv.name}"
            )
            db.session.add(transaction)
            payout.wallet_transaction = transaction

        payout.status = 'completed'
        payout.processed_at = datetime.utcnow()

    distribution.status = 'completed'
    distribution.processed_at = datetime.utcnow()

    create_journal_entry(
        description=f"Distribution processed - {distribution.spv.name}",
        lines=[
            {'account_code': '1100', 'amount': distribution.total_amount, 'is_debit': True},
            {'account_code': '2100', 'amount': distribution.net_amount, 'is_debit': False},
            {'account_code': '4200', 'amount': distribution.platform_fee, 'is_debit': False},
        ],
        reference_type='distribution',
        reference_id=distribution.id
    )

    db.session.commit()

    return jsonify({'success': True, 'payouts_processed': len(payouts)})


@app.route('/api/ledger/export', methods=['POST'])
@admin_required
def api_export_ledger():
    data = request.get_json()

    date_from = datetime.strptime(data['date_from'], '%Y-%m-%d').date()
    date_to = datetime.strptime(data['date_to'], '%Y-%m-%d').date()

    entries = JournalEntry.query.filter(
        JournalEntry.date >= date_from,
        JournalEntry.date <= date_to
    ).order_by(JournalEntry.date).all()

    export_data = []
    for entry in entries:
        for line in entry.lines:
            export_data.append({
                'date': entry.date.isoformat(),
                'description': entry.description,
                'account_code': line.account_code,
                'debit': float(line.amount) if line.is_debit else 0,
                'credit': float(line.amount) if not line.is_debit else 0,
            })

    ledger_export = LedgerExport(
        export_type='journal_entries',
        date_from=date_from,
        date_to=date_to,
        status='completed',
        records_count=len(export_data),
        created_by=session['user_id'],
        completed_at=datetime.utcnow()
    )
    db.session.add(ledger_export)
    db.session.commit()

    return jsonify({
        'success': True,
        'export_id': str(ledger_export.id),
        'records_count': len(export_data),
        'data': export_data
    })


@app.route('/api/metrics')
@admin_required
def api_get_metrics():
    total_funding = db.session.query(func.sum(Property.current_funding)).scalar() or 0
    total_target = db.session.query(func.sum(Property.funding_target)).scalar() or 1

    total_revenue = db.session.query(
        func.sum(JournalLine.amount)
    ).filter(
        JournalLine.account_code.in_(['4100', '4110', '4200', '4300']),
        JournalLine.is_debit == False
    ).scalar() or 0

    total_investors = db.session.query(func.count(User.id)).filter(
        User.role == UserRole.INVESTOR
    ).scalar()

    active_spvs = db.session.query(func.count(SPV.id)).filter(
        SPV.status == SPVStatus.ACTIVE
    ).scalar()

    return jsonify({
        'total_funding': float(total_funding),
        'total_target': float(total_target),
        'funding_percentage': float(total_funding / total_target * 100) if total_target > 0 else 0,
        'total_revenue': float(total_revenue),
        'total_investors': total_investors,
        'active_spvs': active_spvs
    })


@app.route('/api/storage/upload-url', methods=['POST'])
@login_required
def get_storage_upload_url():
    """Get a presigned URL for file upload"""
    from storage_service import StorageService, ObjectStorageError

    data = request.get_json()
    file_type = data.get('file_type', 'document')
    entity_id = data.get('entity_id', '')

    try:
        storage = StorageService()
        result = storage.get_upload_url(f"{file_type}/{entity_id}" if entity_id else file_type)
        return jsonify(result)
    except ObjectStorageError as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/storage/download-url', methods=['POST'])
@login_required
def get_storage_download_url():
    """Get a presigned URL for file download"""
    from storage_service import StorageService, ObjectStorageError

    data = request.get_json()
    object_path = data.get('object_path', '')

    if not object_path:
        return jsonify({'error': 'object_path is required'}), 400

    try:
        storage = StorageService()
        url = storage.get_download_url(object_path)
        return jsonify({'download_url': url})
    except ObjectStorageError as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/contracts/<investment_id>/generate', methods=['POST'])
@login_required
def generate_contract(investment_id):
    """Generate a contract for an investment"""
    from services import ContractGenerationService

    investment = db.session.get(Investment, investment_id)
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    user = get_current_user()
    if str(investment.investor_id) != str(user.id) and user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN]:
        return jsonify({'error': 'Unauthorized'}), 403

    property_obj = investment.property
    spv = property_obj.spv if property_obj else None

    template_content = None
    default_template = ContractTemplate.query.filter_by(
        property_id=property_obj.id,
        is_default=True,
        is_active=True
    ).first()
    if default_template and default_template.template_content:
        template_content = default_template.template_content

    contract_html = ContractGenerationService.generate_contract(
        investment=investment,
        investor=user,
        property_obj=property_obj,
        spv=spv,
        template_content=template_content
    )

    contract_doc = Document(
        user=user,
        property=property_obj,
        name=f"Contract - {investment.reference_number}",
        document_type=DocumentType.CONTRACT,
        file_url=f"/documents/contracts/{investment.id}.html",
        document_metadata={'contract_html': contract_html}
    )
    db.session.add(contract_doc)

    investment.status = InvestmentStatus.CONTRACT_SENT

    db.session.commit()

    return jsonify({
        'success': True,
        'contract_id': str(contract_doc.id),
        'contract_html': contract_html
    })


@app.route('/api/contracts/<investment_id>/sign', methods=['POST'])
@login_required
def api_sign_contract(investment_id):
    """Sign a contract for an investment via API"""
    investment = db.session.get(Investment, investment_id)
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    user = get_current_user()
    if str(investment.investor_id) != str(user.id):
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json() or {}
    signature_data = data.get('signature')

    document = Document(
        user=user,
        property=investment.property,
        name=f"Investment Contract - {investment.reference_number}",
        document_type=DocumentType.CONTRACT,
        file_url=f"/documents/contracts/{investment.id}.pdf",
        is_signed=True,
        signed_at=datetime.utcnow()
    )
    db.session.add(document)

    investment.status = InvestmentStatus.CONTRACT_SIGNED
    investment.contract_signed_at = datetime.utcnow()
    investment.contract = document

    db.session.commit()

    return jsonify({'success': True, 'contract_id': str(document.id)})


@app.route('/api/certificates/<shareholder_id>/generate', methods=['POST'])
@admin_required
def generate_certificate(shareholder_id):
    """Generate a share certificate for a shareholder"""
    from services import ShareCertificateService

    shareholder = db.session.get(Shareholder, shareholder_id)
    if not shareholder:
        return jsonify({'error': 'Shareholder not found'}), 404

    spv = shareholder.spv
    property_obj = spv.property if spv else None
    investment = shareholder.investment

    certificate_html = ShareCertificateService.generate_certificate(
        shareholder=shareholder,
        spv=spv,
        property_obj=property_obj,
        investment=investment
    )

    cert_doc = Document(
        user_id=shareholder.investor_id,
        property=property_obj,
        name=f"Share Certificate - {shareholder.certificate_number}",
        document_type=DocumentType.SHARE_CERTIFICATE,
        file_url=f"/documents/certificates/{shareholder.id}.html",
        document_metadata={'certificate_html': certificate_html}
    )
    db.session.add(cert_doc)

    shareholder.share_certificate_url = f"/documents/{cert_doc.id}"

    db.session.commit()

    return jsonify({
        'success': True,
        'certificate_id': str(cert_doc.id),
        'certificate_html': certificate_html
    })


@app.route('/documents/<document_id>')
@login_required
def view_document(document_id):
    """View a document"""
    document = db.session.get(Document, document_id)
    if not document:
        flash('Document not found.', 'danger')
        return redirect(url_for('documents'))

    user = get_current_user()
    if document.user_id and str(document.user_id) != str(user.id) and user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN]:
        flash('You do not have access to this document.', 'danger')
        return redirect(url_for('documents'))

    if document.document_metadata and 'contract_html' in document.document_metadata:
        return document.document_metadata['contract_html']
    elif document.document_metadata and 'certificate_html' in document.document_metadata:
        return document.document_metadata['certificate_html']
    elif document.file_url:
        return redirect(document.file_url)
    else:
        flash('Document content not available.', 'warning')
        return redirect(url_for('documents'))


@app.route('/property-document/<document_id>')
def view_property_document(document_id):
    """View/download a property document (public documents accessible without login)"""
    doc = db.session.get(PropertyDocument, document_id)
    if not doc:
        flash('Document not found.', 'danger')
        return redirect(url_for('properties_list'))

    if not doc.is_public:
        user = get_current_user()
        if not user:
            flash('Please log in to access this document.', 'warning')
            return redirect(url_for('login'))
        if user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.STAFF]:
            has_investment = Investment.query.filter_by(
                investor_id=user.id,
                property_id=doc.property_id
            ).filter(Investment.status.notin_([InvestmentStatus.CANCELLED])).first()
            if not has_investment:
                flash('You do not have access to this document.', 'danger')
                return redirect(url_for('properties_list'))

    if doc.file_url:
        if doc.file_url.startswith('/objects/'):
            try:
                from storage_service import StorageService
                storage = StorageService()
                download_url = storage.get_download_url(doc.file_url)
                return redirect(download_url)
            except Exception as e:
                logger.error(f"Error generating download URL for property document {document_id}: {str(e)}")
                flash('Error accessing document. Please try again.', 'danger')
                return redirect(url_for('property_detail', property_id=doc.property_id))
        else:
            return redirect(doc.file_url)
    else:
        flash('Document content not available.', 'warning')
        return redirect(url_for('property_detail', property_id=doc.property_id))


@app.route('/property-document/<document_id>/download')
def download_property_document(document_id):
    """Download a property document"""
    doc = db.session.get(PropertyDocument, document_id)
    if not doc:
        flash('Document not found.', 'danger')
        return redirect(url_for('properties_list'))

    if not doc.is_public:
        user = get_current_user()
        if not user:
            flash('Please log in to download this document.', 'warning')
            return redirect(url_for('login'))
        if user.role not in [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.STAFF]:
            has_investment = Investment.query.filter_by(
                investor_id=user.id,
                property_id=doc.property_id
            ).filter(Investment.status.notin_([InvestmentStatus.CANCELLED])).first()
            if not has_investment:
                flash('You do not have access to this document.', 'danger')
                return redirect(url_for('properties_list'))

    if doc.file_url:
        if doc.file_url.startswith('/objects/'):
            try:
                from storage_service import StorageService
                storage = StorageService()
                download_url = storage.get_download_url(doc.file_url)
                return redirect(download_url)
            except Exception as e:
                logger.error(f"Error generating download URL for property document {document_id}: {str(e)}")
                flash('Error downloading document. Please try again.', 'danger')
                return redirect(url_for('property_detail', property_id=doc.property_id))
        else:
            return redirect(doc.file_url)
    else:
        flash('Document content not available.', 'warning')
        return redirect(url_for('property_detail', property_id=doc.property_id))


@app.route('/api/kyc/<kyc_id>/approve', methods=['POST'])
@admin_required
def api_approve_kyc(kyc_id):
    logger.info(f"KYC approval request received for KYC ID: {kyc_id} by admin: {session.get('user_id')}")
    kyc = db.session.get(KYC, kyc_id)
    if not kyc:
        logger.warning(f"KYC approval failed - KYC not found: {kyc_id}")
        return jsonify({'error': 'KYC not found'}), 404

    kyc.status = KYCStatus.APPROVED
    kyc.reviewed_at = datetime.utcnow()
    kyc.reviewed_by = session['user_id']

    notification = Notification(
        user_id=kyc.user_id,
        title='KYC Approved',
        message='Your KYC verification has been approved. You can now invest in properties.',
        notification_type='kyc_status'
    )
    db.session.add(notification)

    db.session.commit()

    logger.info(f"KYC approved successfully: KYC ID {kyc_id}, User ID: {kyc.user_id}")
    return jsonify({'success': True})


@app.route('/api/kyc/<kyc_id>/reject', methods=['POST'])
@admin_required
def api_reject_kyc(kyc_id):
    logger.info(f"KYC rejection request received for KYC ID: {kyc_id} by admin: {session.get('user_id')}")
    kyc = db.session.get(KYC, kyc_id)
    if not kyc:
        logger.warning(f"KYC rejection failed - KYC not found: {kyc_id}")
        return jsonify({'error': 'KYC not found'}), 404

    data = request.get_json()

    kyc.status = KYCStatus.REJECTED
    kyc.reviewed_at = datetime.utcnow()
    kyc.reviewed_by = session['user_id']
    kyc.rejection_reason = data.get('reason')

    notification = Notification(
        user_id=kyc.user_id,
        title='KYC Rejected',
        message=f'Your KYC verification has been rejected. Reason: {kyc.rejection_reason}',
        notification_type='kyc_status'
    )
    db.session.add(notification)

    db.session.commit()

    logger.info(f"KYC rejected: KYC ID {kyc_id}, User ID: {kyc.user_id}, Reason: {kyc.rejection_reason}")
    return jsonify({'success': True})


@app.route('/api/esign/<esign_id>/send', methods=['POST'])
@admin_required
def api_esign_send(esign_id):
    esign = db.session.get(ESignatureRequest, esign_id)
    if not esign:
        return jsonify({'error': 'E-Signature request not found'}), 404

    if esign.status != ESignatureStatus.DRAFT:
        return jsonify({'error': 'Can only send draft requests'}), 400

    esign.status = ESignatureStatus.SENT
    esign.sent_at = datetime.utcnow()

    notification = Notification(
        user_id=esign.signer_id,
        title='Document Ready for Signature',
        message='A document is waiting for your signature. Please review and sign.',
        notification_type='esignature'
    )
    db.session.add(notification)
    db.session.commit()

    logger.info(f"E-Signature request {esign_id} sent for signature")
    return jsonify({'success': True})


@app.route('/api/esign/<esign_id>/mark-signed', methods=['POST'])
@admin_required
def api_esign_mark_signed(esign_id):
    esign = db.session.get(ESignatureRequest, esign_id)
    if not esign:
        return jsonify({'error': 'E-Signature request not found'}), 404

    if esign.status not in [ESignatureStatus.SENT, ESignatureStatus.VIEWED]:
        return jsonify({'error': 'Can only mark sent/viewed requests as signed'}), 400

    esign.status = ESignatureStatus.SIGNED
    esign.signed_at = datetime.utcnow()

    if esign.investment:
        esign.investment.status = InvestmentStatus.CONTRACT_SIGNED
        esign.investment.contract_signed_at = datetime.utcnow()

    notification = Notification(
        user_id=esign.signer_id,
        title='Document Signed',
        message='Your signature has been recorded. Thank you!',
        notification_type='esignature'
    )
    db.session.add(notification)
    db.session.commit()

    logger.info(f"E-Signature request {esign_id} marked as signed")
    return jsonify({'success': True})


@app.route('/api/esign/<esign_id>/remind', methods=['POST'])
@admin_required
def api_esign_remind(esign_id):
    esign = db.session.get(ESignatureRequest, esign_id)
    if not esign:
        return jsonify({'error': 'E-Signature request not found'}), 404

    if esign.status not in [ESignatureStatus.SENT, ESignatureStatus.VIEWED]:
        return jsonify({'error': 'Can only send reminders for pending requests'}), 400

    esign.reminder_count = (esign.reminder_count or 0) + 1
    esign.last_reminder_at = datetime.utcnow()

    notification = Notification(
        user_id=esign.signer_id,
        title='Signature Reminder',
        message='Reminder: A document is waiting for your signature. Please review and sign.',
        notification_type='esignature'
    )
    db.session.add(notification)
    db.session.commit()

    logger.info(f"Reminder sent for E-Signature request {esign_id}")
    return jsonify({'success': True, 'reminder_count': esign.reminder_count})


@app.route('/admin/user/<user_id>/profile')
@staff_required
def admin_user_profile(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))
    logger.info(f"Admin viewed user {user_id} profile")
    return render_template('admin/user_profile.html', user=user, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/kyc', methods=['GET', 'POST'])
@staff_required
def admin_user_kyc(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    kyc = user.kyc

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'approve' and kyc:
            kyc.status = KYCStatus.APPROVED
            kyc.reviewed_at = datetime.utcnow()
            kyc.reviewed_by = session.get('user_id')
            db.session.commit()

            notification = Notification(
                user_id=user.id,
                title='KYC Approved',
                message='Your KYC verification has been approved. You can now invest in properties.',
                notification_type='kyc_status'
            )
            db.session.add(notification)
            db.session.commit()

            flash('KYC application approved successfully.', 'success')
            logger.info(f"Admin approved KYC for user {user_id}")
        elif action == 'reject' and kyc:
            rejection_reason = request.form.get('rejection_reason', 'No reason provided')
            kyc.status = KYCStatus.REJECTED
            kyc.reviewed_at = datetime.utcnow()
            kyc.reviewed_by = session.get('user_id')
            kyc.rejection_reason = rejection_reason
            db.session.commit()

            notification = Notification(
                user_id=user.id,
                title='KYC Rejected',
                message=f'Your KYC verification has been rejected. Reason: {rejection_reason}',
                notification_type='kyc_status'
            )
            db.session.add(notification)
            db.session.commit()

            flash('KYC application rejected.', 'warning')
            logger.info(f"Admin rejected KYC for user {user_id}: {rejection_reason}")
        return redirect(url_for('admin_user_kyc', user_id=user_id))

    logger.info(f"Admin viewed KYC for user {user_id}")
    return render_template('admin/user_kyc.html', user=user, kyc=kyc, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/investments')
@staff_required
def admin_user_investments(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    investments = Investment.query.filter_by(investor_id=user_id).order_by(Investment.created_at.desc()).all()
    logger.info(f"Admin viewed investments for user {user_id}")
    return render_template('admin/user_investments.html', user=user, investments=investments, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/documents', methods=['GET', 'POST'])
@staff_required
def admin_user_documents(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'upload':
            files = request.files.getlist('files')
            upload_folder = os.path.join('static', 'uploads', 'user_documents', str(user_id))
            os.makedirs(upload_folder, exist_ok=True)

            for file in files:
                if file and file.filename:
                    filename = secure_filename(file.filename)
                    file_path = os.path.join(upload_folder, filename)
                    file.save(file_path)

                    doc = Document(
                        user_id=user_id,
                        name=filename,
                        file_url=f'/{file_path}',
                        document_type=DocumentType.OTHER,
                        file_type=filename.split('.')[-1] if '.' in filename else 'unknown'
                    )
                    db.session.add(doc)

            db.session.commit()
            flash('Documents uploaded successfully.', 'success')
            logger.info(f"Admin uploaded documents for user {user_id}")

        elif action == 'delete':
            doc_id = request.form.get('document_id')
            doc = db.session.get(Document, doc_id)
            if doc and str(doc.user_id) == str(user_id):
                db.session.delete(doc)
                db.session.commit()
                flash('Document deleted successfully.', 'success')
                logger.info(f"Admin deleted document {doc_id} for user {user_id}")

        return redirect(url_for('admin_user_documents', user_id=user_id))

    documents = Document.query.filter_by(user_id=user_id).order_by(Document.created_at.desc()).all()
    logger.info(f"Admin viewed documents for user {user_id}")
    return render_template('admin/user_documents.html', user=user, documents=documents, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/wallet')
@staff_required
def admin_user_wallet(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    wallet = user.wallet
    transactions = []
    if wallet:
        transactions = WalletTransaction.query.filter_by(wallet_id=wallet.id).order_by(WalletTransaction.created_at.desc()).all()

    distributions = []
    shareholders = Shareholder.query.filter_by(investor_id=user_id).all()
    for sh in shareholders:
        payouts = DistributionPayout.query.filter_by(shareholder_id=sh.id).all()
        distributions.extend(payouts)

    logger.info(f"Admin viewed wallet for user {user_id}")
    return render_template('admin/user_wallet.html', user=user, wallet=wallet, transactions=transactions, distributions=distributions, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/payments')
@staff_required
def admin_user_payments(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    investments = Investment.query.filter_by(investor_id=user_id).all()
    investment_ids = [inv.id for inv in investments]
    payments = Payment.query.filter(Payment.investment_id.in_(investment_ids)).order_by(Payment.created_at.desc()).all()

    logger.info(f"Admin viewed payments for user {user_id}")
    return render_template('admin/user_payments.html', user=user, payments=payments, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/contracts')
@staff_required
def admin_user_contracts(user_id):
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    esign_requests = ESignatureRequest.query.filter_by(user_id=user_id).order_by(ESignatureRequest.created_at.desc()).all()
    contracts = Document.query.filter_by(user_id=user_id, document_type=DocumentType.CONTRACT).order_by(Document.created_at.desc()).all()

    logger.info(f"Admin viewed contracts for user {user_id}")
    return render_template('admin/user_contracts.html', user=user, esign_requests=esign_requests, contracts=contracts, admin_base_template='admin/base.html')


@app.route('/admin/property/<property_id>')
@staff_required
def admin_property_detail(property_id):
    """Property detail page with all info and View Investors button"""
    property_obj = db.session.get(Property, property_id)
    if not property_obj:
        flash('Property not found.', 'danger')
        return redirect(url_for('property.index_view'))

    logger.info(f"Admin viewed property detail {property_id}")
    return render_template('admin/property_detail.html', property=property_obj, admin_base_template='admin/base.html')


@app.route('/admin/property/<property_id>/funding')
@staff_required
def admin_property_funding(property_id):
    property_obj = db.session.get(Property, property_id)
    if not property_obj:
        flash('Property not found.', 'danger')
        return redirect(url_for('property.index_view'))

    investments = Investment.query.filter_by(property_id=property_id).order_by(Investment.created_at.desc()).all()

    funding_progress = 0
    if property_obj.funding_target and property_obj.funding_target > 0:
        funding_progress = (float(property_obj.current_funding or 0) / float(property_obj.funding_target)) * 100

    logger.info(f"Admin viewed funding for property {property_id}")
    return render_template('admin/property_funding.html', property=property_obj, investments=investments, funding_progress=funding_progress, admin_base_template='admin/base.html')


@app.route('/admin/property/<property_id>/documents')
@staff_required
def admin_property_documents(property_id):
    property_obj = db.session.get(Property, property_id)
    if not property_obj:
        flash('Property not found.', 'danger')
        return redirect(url_for('property.index_view'))

    documents = PropertyDocument.query.filter_by(property_id=property_id).order_by(PropertyDocument.created_at.desc()).all()
    logger.info(f"Admin viewed documents for property {property_id}")
    return render_template('admin/property_documents.html', property=property_obj, documents=documents, admin_base_template='admin/base.html')


@app.route('/admin/property/<property_id>/investors')
@staff_required
def admin_property_investors(property_id):
    property_obj = db.session.get(Property, property_id)
    if not property_obj:
        flash('Property not found.', 'danger')
        return redirect(url_for('property.index_view'))

    investments = Investment.query.filter_by(property_id=property_id, status=InvestmentStatus.COMPLETED).all()
    investors = []
    for inv in investments:
        investors.append({
            'user': inv.investor,
            'investment': inv,
            'tickets': inv.tickets_purchased,
            'amount': inv.amount
        })

    logger.info(f"Admin viewed investors for property {property_id}")
    return render_template('admin/property_investors.html', property=property_obj, investors=investors, admin_base_template='admin/base.html')


@app.route('/admin/user/<user_id>/delete', methods=['POST'])
@admin_required
def admin_delete_user(user_id):
    """Delete a user with full audit logging"""
    user = db.session.get(User, user_id)
    if not user:
        flash('User not found.', 'danger')
        return redirect(url_for('user.index_view'))

    if user.investments:
        flash('Cannot delete user with active investments. Please cancel investments first.', 'danger')
        return redirect(url_for('admin_user_profile', user_id=user_id))

    try:
        current_user = get_current_user()

        old_values = {
            'id': str(user.id),
            'email': user.email,
            'full_name': user.full_name,
            'phone': user.phone,
            'role': user.role.value if user.role else None,
            'investments_count': len(user.investments),
            'created_at': user.created_at.isoformat() if user.created_at else None,
            'deleted_at': datetime.utcnow().isoformat()
        }

        audit_log = AuditLog(
            user_id=current_user.id if current_user else None,
            action='DELETE_USER',
            entity_type='User',
            entity_id=user.id,
            old_values=old_values,
            new_values={'status': 'deleted', 'deleted_by': current_user.email if current_user else 'system'},
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', '')
        )
        db.session.add(audit_log)
        db.session.delete(user)
        db.session.commit()

        logger.info(f"Admin deleted user {user_id}, logged to audit")
        flash('User deleted successfully. Record logged to audit trail.', 'success')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting user {user_id}: {str(e)}")
        flash(f'Error deleting user: {str(e)}', 'danger')
        return redirect(url_for('admin_user_profile', user_id=user_id))

    return redirect(url_for('user.index_view'))


@app.route('/admin/investment/<investment_id>/delete', methods=['POST'])
@admin_required
def admin_delete_investment(investment_id):
    """Delete/cancel an investment with full audit logging"""
    investment = db.session.get(Investment, investment_id)
    if not investment:
        flash('Investment not found.', 'danger')
        return redirect(url_for('investment.index_view'))

    if investment.status == InvestmentStatus.COMPLETED:
        flash('Cannot delete completed investment. Consider refunding instead.', 'danger')
        return redirect(url_for('investment.details_view', id=investment_id))

    try:
        current_user = get_current_user()

        old_values = {
            'id': str(investment.id),
            'reference_number': investment.reference_number,
            'investor_id': str(investment.investor_id),
            'investor_name': investment.investor.full_name if investment.investor else None,
            'investor_email': investment.investor.email if investment.investor else None,
            'property_id': str(investment.property_id),
            'property_title': investment.property.title if investment.property else None,
            'amount': float(investment.amount) if investment.amount else 0,
            'tickets_purchased': investment.tickets_purchased,
            'status': investment.status.value,
            'created_at': investment.created_at.isoformat() if investment.created_at else None,
            'deleted_at': datetime.utcnow().isoformat()
        }

        audit_log = AuditLog(
            user_id=current_user.id if current_user else None,
            action='DELETE_INVESTMENT',
            entity_type='Investment',
            entity_id=investment.id,
            old_values=old_values,
            new_values={'status': 'cancelled', 'cancelled_by': current_user.email if current_user else 'system'},
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', '')
        )
        db.session.add(audit_log)
        investment.status = InvestmentStatus.CANCELLED
        db.session.commit()

        logger.info(f"Admin cancelled/deleted investment {investment_id}, logged to audit")
        flash('Investment cancelled successfully. Record logged to audit trail.', 'success')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error cancelling investment {investment_id}: {str(e)}")
        flash(f'Error cancelling investment: {str(e)}', 'danger')
        return redirect(url_for('investment.details_view', id=investment_id))

    return redirect(url_for('investment.index_view'))


@app.route('/admin/investment/<investment_id>/action', methods=['POST'])
@admin_required
def admin_investment_action(investment_id):
    """Handle investment actions: confirm, cancel, confirm_payment, etc."""
    investment = db.session.get(Investment, investment_id)
    if not investment:
        flash('Investment not found.', 'danger')
        return redirect(url_for('investment.index_view'))

    action = request.form.get('action')
    current_user = get_current_user()

    try:
        if action == 'confirm':
            investment.status = InvestmentStatus.CONTRACT_SIGNED
            create_journal_entry(
                description=f"Investment confirmed - {investment.reference_number}",
                lines=[
                    {'account_code': '1100', 'amount': investment.amount, 'is_debit': True},
                    {'account_code': '2100', 'amount': investment.net_amount or investment.amount, 'is_debit': False},
                    {'account_code': '4100', 'amount': investment.platform_fee or Decimal('0'), 'is_debit': False},
                ],
                reference_type='investment',
                reference_id=investment.id
            )
            db.session.commit()
            flash('Investment confirmed and recorded in ledger.', 'success')
            logger.info(f"Investment {investment_id} confirmed by {current_user.email}")

        elif action == 'cancel':
            old_status = investment.status.value
            investment.status = InvestmentStatus.CANCELLED

            audit_log = AuditLog(
                user_id=current_user.id,
                action='CANCEL_INVESTMENT',
                entity_type='Investment',
                entity_id=investment.id,
                old_values={'status': old_status},
                new_values={'status': 'cancelled', 'action': 'cancel', 'cancelled_by': current_user.email},
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent', '')
            )
            db.session.add(audit_log)
            db.session.commit()
            flash('Investment cancelled and logged.', 'success')
            logger.info(f"Investment {investment_id} cancelled by {current_user.email}")

        elif action == 'confirm_payment':
            payment = Payment(
                investment=investment,
                amount=investment.amount,
                status=PaymentStatus.COMPLETED,
                payment_method='bank_transfer',
                processed_at=datetime.utcnow()
            )
            db.session.add(payment)

            investment.status = InvestmentStatus.COMPLETED

            property_obj = investment.property
            if property_obj:
                property_obj.current_funding = (property_obj.current_funding or Decimal('0')) + investment.amount
                property_obj.tickets_sold = (property_obj.tickets_sold or 0) + investment.tickets_purchased

                if property_obj.current_funding >= property_obj.funding_target:
                    property_obj.status = PropertyStatus.FUNDED
                    if property_obj.spv:
                        property_obj.spv.status = SPVStatus.ACTIVE
                    process_spv_share_issuance(property_obj.id)

            investor = investment.investor
            if investor and investor.wallet:
                investor.wallet.total_invested = (investor.wallet.total_invested or Decimal('0')) + investment.amount

            create_journal_entry(
                description=f"Investment payment received - {investment.reference_number}",
                lines=[
                    {'account_code': '1100', 'amount': investment.amount, 'is_debit': True},
                    {'account_code': '2100', 'amount': investment.net_amount or investment.amount, 'is_debit': False},
                    {'account_code': '4100', 'amount': investment.platform_fee or Decimal('0'), 'is_debit': False},
                ],
                reference_type='investment',
                reference_id=investment.id
            )
            db.session.commit()
            flash('Payment confirmed and investment completed.', 'success')
            logger.info(f"Investment {investment_id} payment confirmed by {current_user.email}")

        elif action == 'send_contract':
            investment.status = InvestmentStatus.CONTRACT_SENT
            db.session.commit()
            flash('Contract status updated to sent.', 'success')

        elif action == 'generate_certificate':
            flash('Certificate generation initiated.', 'info')

        else:
            flash('Unknown action.', 'warning')

    except Exception as e:
        db.session.rollback()
        logger.error(f"Error processing investment action: {str(e)}")
        flash(f'Error: {str(e)}', 'danger')

    return redirect(url_for('investment.details_view', id=investment_id))


@app.route('/admin/esign/<esign_id>')
@staff_required
def admin_esign_detail(esign_id):
    """E-Signature request detail page with admin actions"""
    try:
        esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    except (ValueError, TypeError):
        flash('Invalid e-signature request.', 'danger')
        return redirect(url_for('esignaturerequest.index_view'))

    if not esign:
        flash('E-signature request not found.', 'danger')
        return redirect(url_for('esignaturerequest.index_view'))

    return render_template('admin/esign_detail.html', esign=esign, admin_base_template='admin/base.html')


@app.route('/admin/esign/<esign_id>/action', methods=['POST'])
@staff_required
def admin_esign_action(esign_id):
    """Handle e-signature actions: confirm, cancel, send, reminder"""
    try:
        esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    except (ValueError, TypeError):
        flash('Invalid e-signature request.', 'danger')
        return redirect(url_for('esignaturerequest.index_view'))

    if not esign:
        flash('E-signature request not found.', 'danger')
        return redirect(url_for('esignaturerequest.index_view'))

    action = request.form.get('action')
    current_user = get_current_user()

    try:
        if action == 'confirm':
            esign.status = ESignatureStatus.SIGNED
            esign.signed_at = datetime.utcnow()
            if esign.document:
                esign.document.is_signed = True
                esign.document.signed_at = datetime.utcnow()
            if esign.investment:
                esign.investment.status = InvestmentStatus.CONTRACT_SIGNED
                esign.investment.contract_signed_at = datetime.utcnow()
            db.session.commit()
            flash('E-signature confirmed and marked as signed.', 'success')
            logger.info(f"ESign {esign_id} confirmed by {current_user.email}")

        elif action == 'cancel':
            esign.status = ESignatureStatus.CANCELLED
            db.session.commit()
            flash('E-signature request cancelled.', 'success')
            logger.info(f"ESign {esign_id} cancelled by {current_user.email}")

        elif action == 'send':
            esign.status = ESignatureStatus.SENT
            esign.sent_at = datetime.utcnow()
            db.session.commit()
            flash('E-signature request marked as sent.', 'success')
            logger.info(f"ESign {esign_id} sent by {current_user.email}")

        elif action == 'reminder':
            esign.reminder_count = (esign.reminder_count or 0) + 1
            esign.last_reminder_at = datetime.utcnow()
            db.session.commit()
            flash('Reminder sent successfully.', 'success')
            logger.info(f"ESign {esign_id} reminder sent by {current_user.email}")

        else:
            flash('Unknown action.', 'warning')

    except Exception as e:
        db.session.rollback()
        logger.error(f"Error processing esign action: {str(e)}")
        flash(f'Error: {str(e)}', 'danger')

    return redirect(url_for('admin_esign_detail', esign_id=esign_id))


@app.route('/admin/deleted-items')
@admin_required
def admin_deleted_items():
    """View all deleted items from audit log"""
    deleted_items = AuditLog.query.filter(
        AuditLog.action.in_(['DELETE_USER', 'DELETE_INVESTMENT', 'DELETE_PROPERTY', 'DELETE_DOCUMENT'])
    ).order_by(AuditLog.created_at.desc()).all()

    return render_template('admin/deleted_items.html', deleted_items=deleted_items, admin_base_template='admin/base.html')


@app.route('/api/stripe/create-checkout', methods=['POST'])
@login_required
def create_stripe_checkout():
    data = request.get_json()
    investment_id = data.get('investment_id')

    investment = db.session.get(Investment, investment_id)
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    user = get_current_user()
    if str(investment.investor_id) != str(user.id):
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        import stripe
        stripe.api_key = os.environ.get('STRIPE_SECRET_KEY')

        if not stripe.api_key:
            return jsonify({'error': 'Stripe not configured'}), 500

        domain = os.environ.get('REPLIT_DEV_DOMAIN', 'localhost:5000')
        protocol = 'https' if 'replit' in domain else 'http'

        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'usd',
                    'unit_amount': int(investment.amount * 100),
                    'product_data': {
                        'name': f'Investment in {investment.property.title}',
                        'description': f'{investment.tickets_purchased} ticket(s) - Ref: {investment.reference_number}',
                    },
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=f'{protocol}://{domain}/payment/success/{investment.id}',
            cancel_url=f'{protocol}://{domain}/payment/{investment.id}',
            metadata={
                'investment_id': str(investment.id),
            },
        )

        payment = Payment(
            investment=investment,
            stripe_checkout_session_id=checkout_session.id,
            amount=investment.amount,
            status=PaymentStatus.PENDING,
            payment_method='stripe'
        )
        db.session.add(payment)
        db.session.commit()

        return jsonify({'checkout_url': checkout_session.url})

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/payment/success/<investment_id>')
@login_required
def payment_success(investment_id):
    investment = db.session.get(Investment, investment_id)
    if not investment:
        flash('Investment not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    return render_template('payment_success.html', investment=investment)


@app.route('/api/stripe/webhook', methods=['POST'])
def stripe_webhook():
    payload = request.data
    sig_header = request.headers.get('Stripe-Signature')

    try:
        import stripe
        stripe.api_key = os.environ.get('STRIPE_SECRET_KEY')
        webhook_secret = os.environ.get('STRIPE_WEBHOOK_SECRET')

        if webhook_secret:
            event = stripe.Webhook.construct_event(
                payload, sig_header, webhook_secret
            )
        else:
            event = json.loads(payload)

        if event['type'] == 'checkout.session.completed':
            session_data = event['data']['object']
            investment_id = session_data.get('metadata', {}).get('investment_id')

            if investment_id:
                investment = db.session.get(Investment, investment_id)
                if investment:
                    payment = Payment.query.filter_by(
                        stripe_checkout_session_id=session_data['id']
                    ).first()

                    if payment:
                        payment.status = PaymentStatus.COMPLETED
                        payment.stripe_payment_intent_id = session_data.get('payment_intent')
                        payment.processed_at = datetime.utcnow()

                    investment.status = InvestmentStatus.COMPLETED

                    property = investment.property
                    property.current_funding = (property.current_funding or Decimal('0')) + investment.amount
                    property.tickets_sold = (property.tickets_sold or 0) + investment.tickets_purchased

                    if property.current_funding >= property.funding_target:
                        property.status = PropertyStatus.FUNDED
                        if property.spv:
                            property.spv.status = SPVStatus.ACTIVE

                    create_journal_entry(
                        description=f"Investment received - {investment.reference_number}",
                        lines=[
                            {'account_code': '1100', 'amount': investment.amount, 'is_debit': True},
                            {'account_code': '2100', 'amount': investment.net_amount, 'is_debit': False},
                            {'account_code': '4100', 'amount': investment.platform_fee, 'is_debit': False},
                        ],
                        reference_type='investment',
                        reference_id=investment.id
                    )

                    db.session.commit()

        elif event['type'] == 'payment_intent.payment_failed':
            payment_intent = event['data']['object']
            investment_id = payment_intent.get('metadata', {}).get('investment_id')

            if investment_id:
                investment = db.session.get(Investment, investment_id)
                if investment:
                    payment = Payment.query.filter_by(
                        stripe_payment_intent_id=payment_intent['id']
                    ).first()

                    if payment:
                        payment.status = PaymentStatus.FAILED
                        payment.failure_reason = payment_intent.get('last_payment_error', {}).get('message')

                    db.session.commit()

        return jsonify({'received': True})

    except Exception as e:
        return jsonify({'error': str(e)}), 400


def create_journal_entry(description, lines, reference_type=None, reference_id=None):
    entry = JournalEntry(
        date=date.today(),
        description=description,
        reference_type=reference_type,
        reference_id=reference_id
    )
    db.session.add(entry)
    db.session.flush()

    for line_data in lines:
        line = JournalLine(
            journal_entry=entry,
            account_code=line_data['account_code'],
            amount=Decimal(str(line_data['amount'])),
            is_debit=line_data['is_debit']
        )
        db.session.add(line)

    return entry


def get_fee_rate(fee_type):
    """Get fee rate from FeesConfig by fee type"""
    config = FeesConfig.query.filter_by(fee_type=fee_type, is_active=True).first()
    if config:
        return config.rate
    defaults = {
        'platform_fee': Decimal('0.02'),
        'distribution_fee': Decimal('0.10'),
        'sales_commission': Decimal('0.05'),
        'management_fee': Decimal('0.015')
    }
    return defaults.get(fee_type, Decimal('0'))


def calculate_fee(amount, fee_type):
    """Calculate fee for a given amount based on fee type"""
    rate = get_fee_rate(fee_type)
    config = FeesConfig.query.filter_by(fee_type=fee_type, is_active=True).first()
    fee = Decimal(str(amount)) * rate
    if config:
        if config.min_amount and fee < config.min_amount:
            fee = config.min_amount
        if config.max_amount and fee > config.max_amount:
            fee = config.max_amount
    return fee


def create_investment_journal_entries(investment):
    """Create journal entries for investment events"""
    logger.info(f"Creating journal entries for investment: {investment.id}")
    platform_fee = investment.platform_fee or Decimal('0')
    net_amount = investment.amount - platform_fee

    entry = create_journal_entry(
        description=f"Investment {investment.reference_number} - {investment.property.title if investment.property else 'N/A'}",
        lines=[
            {'account_code': '1100', 'amount': investment.amount, 'is_debit': True},
            {'account_code': '2100', 'amount': net_amount, 'is_debit': False},
            {'account_code': '4100', 'amount': platform_fee, 'is_debit': False}
        ],
        reference_type='investment',
        reference_id=investment.id
    )
    logger.info(f"Investment journal entry created: {entry.id}")
    return entry


def create_payment_journal_entries(payment):
    """Create journal entries for payment events"""
    logger.info(f"Creating journal entries for payment: {payment.id}")
    amount = payment.amount

    entry = create_journal_entry(
        description=f"Payment received for investment {payment.investment.reference_number if payment.investment else 'N/A'}",
        lines=[
            {'account_code': '1100', 'amount': amount, 'is_debit': True},
            {'account_code': '2100', 'amount': amount, 'is_debit': False}
        ],
        reference_type='payment',
        reference_id=payment.id
    )
    logger.info(f"Payment journal entry created: {entry.id}")
    return entry


def calculate_waterfall_distribution(total_profit, irr_achieved):
    """
    Calculate distribution splits based on waterfall tiers.
    Returns dict with investor_share, pact_share, and tier_name.
    """
    tiers = PerformanceWaterfall.query.filter_by(is_active=True).order_by(PerformanceWaterfall.tier_order).all()

    if not tiers:
        return {
            'investor_share': total_profit * Decimal('0.80'),
            'pact_share': total_profit * Decimal('0.20'),
            'tier_name': 'Default (80/20)',
            'investor_pct': Decimal('80'),
            'pact_pct': Decimal('20')
        }

    for tier in tiers:
        irr_min = tier.irr_min or Decimal('-999')
        irr_max = tier.irr_max or Decimal('999')

        if irr_min <= irr_achieved <= irr_max:
            investor_pct = tier.investor_share / Decimal('100')
            pact_pct = tier.pact_share / Decimal('100')

            return {
                'investor_share': total_profit * investor_pct,
                'pact_share': total_profit * pact_pct,
                'tier_name': tier.tier_name,
                'investor_pct': tier.investor_share,
                'pact_pct': tier.pact_share
            }

    last_tier = tiers[-1]
    investor_pct = last_tier.investor_share / Decimal('100')
    pact_pct = last_tier.pact_share / Decimal('100')
    return {
        'investor_share': total_profit * investor_pct,
        'pact_share': total_profit * pact_pct,
        'tier_name': last_tier.tier_name,
        'investor_pct': last_tier.investor_share,
        'pact_pct': last_tier.pact_share
    }


def create_distribution_journal_entries(distribution, distribution_fee):
    """Create journal entries for distribution events"""
    logger.info(f"Creating journal entries for distribution: {distribution.id}")
    gross_amount = distribution.total_amount
    net_amount = gross_amount - distribution_fee

    entry = create_journal_entry(
        description=f"Distribution {distribution.distribution_type.value} - {distribution.spv.name if distribution.spv else 'N/A'}",
        lines=[
            {'account_code': '2150', 'amount': net_amount, 'is_debit': True},
            {'account_code': '4200', 'amount': distribution_fee, 'is_debit': False},
            {'account_code': '1100', 'amount': gross_amount, 'is_debit': False}
        ],
        reference_type='distribution',
        reference_id=distribution.id
    )
    logger.info(f"Distribution journal entry created: {entry.id}")
    return entry


def init_performance_waterfall():
    """Initialize default performance waterfall tiers"""
    tiers = [
        {
            'tier_name': 'Preferred Return',
            'tier_order': 1,
            'irr_min': Decimal('0'),
            'irr_max': Decimal('8'),
            'investor_share': Decimal('100'),
            'pact_share': Decimal('0'),
            'description': 'Investor receives 100% of returns up to 8% IRR'
        },
        {
            'tier_name': 'Catch-Up',
            'tier_order': 2,
            'irr_min': Decimal('8.01'),
            'irr_max': Decimal('12'),
            'investor_share': Decimal('80'),
            'pact_share': Decimal('20'),
            'description': 'PACT receives 20% catch-up between 8-12% IRR'
        },
        {
            'tier_name': 'Standard Split',
            'tier_order': 3,
            'irr_min': Decimal('12.01'),
            'irr_max': Decimal('18'),
            'investor_share': Decimal('75'),
            'pact_share': Decimal('25'),
            'description': 'Standard 75/25 split between 12-18% IRR'
        },
        {
            'tier_name': 'Performance Tier',
            'tier_order': 4,
            'irr_min': Decimal('18.01'),
            'irr_max': None,
            'investor_share': Decimal('70'),
            'pact_share': Decimal('30'),
            'description': 'High performance tier with 70/30 split above 18% IRR'
        }
    ]

    for tier_data in tiers:
        existing = PerformanceWaterfall.query.filter_by(tier_name=tier_data['tier_name']).first()
        if not existing:
            tier = PerformanceWaterfall(**tier_data)
            db.session.add(tier)

    db.session.commit()
    logger.info("Performance waterfall tiers initialized")


def process_spv_share_issuance(property_id):
    property = db.session.get(Property, property_id)
    if not property or not property.spv:
        return

    spv = property.spv
    investments = Investment.query.filter_by(
        property_id=property_id,
        status=InvestmentStatus.COMPLETED
    ).all()

    total_investment = sum(i.amount for i in investments)

    for investment in investments:
        existing = Shareholder.query.filter_by(
            spv_id=spv.id,
            investment_id=investment.id
        ).first()

        if existing:
            continue

        share_percentage = (investment.amount / total_investment) * 100 if total_investment > 0 else 0

        shareholder = Shareholder(
            spv=spv,
            investor_id=investment.investor_id,
            investment=investment,
            shares_owned=investment.tickets_purchased,
            share_percentage=share_percentage,
            certificate_number=f"CERT-{str(spv.id)[:8].upper()}-{secrets.token_hex(4).upper()}",
            issue_date=date.today()
        )
        db.session.add(shareholder)


def init_chart_of_accounts():
    accounts = [
        {'account_code': '1100', 'account_name': 'Cash/Bank - Operating', 'account_type': 'Asset'},
        {'account_code': '1110', 'account_name': 'Admin Fee Receivable - Developer', 'account_type': 'Asset'},
        {'account_code': '1120', 'account_name': 'Admin Fee Receivable - Investor', 'account_type': 'Asset'},
        {'account_code': '2100', 'account_name': 'Investor Funds Payable', 'account_type': 'Liability'},
        {'account_code': '2150', 'account_name': 'Sales Distribution Payable', 'account_type': 'Liability'},
        {'account_code': '3100', 'account_name': 'Share Capital', 'account_type': 'Equity'},
        {'account_code': '4100', 'account_name': 'Platform Fee Revenue', 'account_type': 'Revenue'},
        {'account_code': '4110', 'account_name': 'Admin Fee Revenue - Investor', 'account_type': 'Revenue'},
        {'account_code': '4200', 'account_name': 'Distribution Fee Revenue', 'account_type': 'Revenue'},
        {'account_code': '4300', 'account_name': 'Sales Commission Revenue', 'account_type': 'Revenue'},
    ]

    for acc in accounts:
        existing = Account.query.filter_by(account_code=acc['account_code']).first()
        if not existing:
            account = Account(**acc)
            db.session.add(account)

    db.session.commit()


def init_fee_config():
    fees = [
        {'fee_type': 'platform_fee', 'rate': Decimal('0.02'), 'is_percentage': True, 'effective_date': date.today(), 'description': 'Platform fee on investments'},
        {'fee_type': 'distribution_fee', 'rate': Decimal('0.10'), 'is_percentage': True, 'effective_date': date.today(), 'description': 'Fee on distributions'},
        {'fee_type': 'sales_commission', 'rate': Decimal('0.05'), 'is_percentage': True, 'effective_date': date.today(), 'description': 'Commission on property sales'},
    ]

    for fee in fees:
        existing = FeesConfig.query.filter_by(fee_type=fee['fee_type']).first()
        if not existing:
            config = FeesConfig(**fee)
            db.session.add(config)

    db.session.commit()


def create_default_admin():
    admin_email = os.environ.get('ADMIN_EMAIL', 'admin@pact.com')
    admin_password = os.environ.get('ADMIN_PASSWORD', 'admin123456')

    existing = User.query.filter_by(email=admin_email).first()
    if not existing:
        admin_user = User(
            email=admin_email,
            password_hash=generate_password_hash(admin_password),
            first_name='Admin',
            last_name='User',
            role=UserRole.SUPER_ADMIN,
            is_active=True,
            email_verified=True
        )
        db.session.add(admin_user)

        wallet = Wallet(user=admin_user)
        db.session.add(wallet)

        kyc = KYC(user=admin_user, status=KYCStatus.APPROVED)
        db.session.add(kyc)

        db.session.commit()
        print(f"Default admin created: {admin_email}")

    create_sample_properties()


def create_sample_properties():
    """Create sample properties if none exist"""
    if Property.query.first() is None:
        sample_properties = [
            {
                'title': 'Marina Bay Residences',
                'slug': generate_slug('Marina Bay Residences'),
                'description': 'Luxury waterfront residential complex featuring modern apartments with stunning marina views. This premium development offers world-class amenities including a rooftop infinity pool, fitness center, and 24/7 concierge services.',
                'short_description': 'Luxury waterfront apartments with premium amenities',
                'city': 'Dubai',
                'country': 'UAE',
                'property_type': 'residential',
                'funding_target': Decimal('500000'),
                'ticket_price': Decimal('1000'),
                'expected_roi': Decimal('12.5'),
                'investment_term_months': 36,
                'status': PropertyStatus.FUNDING,
                'featured_image_url': 'https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?w=800',
            },
            {
                'title': 'Downtown Commercial Tower',
                'slug': generate_slug('Downtown Commercial Tower'),
                'description': 'Prime Grade A office space in the heart of the business district. Fully leased to blue-chip tenants with long-term contracts ensuring stable rental income.',
                'short_description': 'Grade A office space with stable rental income',
                'city': 'Amman',
                'country': 'Jordan',
                'property_type': 'commercial',
                'funding_target': Decimal('750000'),
                'ticket_price': Decimal('2500'),
                'expected_roi': Decimal('10.0'),
                'investment_term_months': 48,
                'status': PropertyStatus.FUNDING,
                'featured_image_url': 'https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?w=800',
            },
            {
                'title': 'Sunset Valley Apartments',
                'slug': generate_slug('Sunset Valley Apartments'),
                'description': 'Modern residential complex with 120 units, targeting young professionals and families. Located near major transportation hubs with excellent rental demand.',
                'short_description': 'Modern apartments with high rental demand',
                'city': 'Cairo',
                'country': 'Egypt',
                'property_type': 'residential',
                'funding_target': Decimal('400000'),
                'ticket_price': Decimal('500'),
                'expected_roi': Decimal('11.0'),
                'investment_term_months': 36,
                'status': PropertyStatus.FUNDING,
                'featured_image_url': 'https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?w=800',
            },
        ]

        for prop_data in sample_properties:
            prop = Property(**prop_data)
            db.session.add(prop)

            spv = SPV(
                name=f"SPV - {prop_data['title']}",
                property=prop,
                status=SPVStatus.ACTIVE,
                total_shares=int(prop_data['funding_target'] / prop_data['ticket_price']),
                share_price=prop_data['ticket_price']
            )
            db.session.add(spv)

        db.session.commit()
        logger.info("Sample properties created for production")


UPLOAD_FOLDER = 'static/uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def get_page_template(template_type):
    """Get predefined page templates for quick page creation"""
    templates = {
        'blank': {
            'html': '<div class="container py-5"><h1>New Page</h1><p>Start editing this page by adding blocks from the sidebar...</p></div>',
            'css': '',
            'javascript': ''
        },
        'about': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">About Us</h1><p class="lead">Learn more about our company and mission</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row align-items-center">
                    <div class="col-md-6"><img src="https://via.placeholder.com/600x400" class="img-fluid rounded shadow" alt="About Us"></div>
                    <div class="col-md-6"><h2>Our Story</h2><p>Founded with a vision to democratize real estate investing, PACT makes property investment accessible to everyone. Our platform enables fractional ownership of premium properties.</p><p>We believe that everyone should have the opportunity to build wealth through real estate.</p><a href="/register" class="btn btn-primary">Join Us Today</a></div>
                </div>
            </div></section>
            <section class="py-5" style="background: #f8fafc;"><div class="container text-center">
                <h2 class="mb-5">Our Values</h2>
                <div class="row g-4">
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-shield-check fs-1 text-primary d-block mb-3"></i><h4>Trust</h4><p class="text-muted">Transparency in every transaction</p></div></div>
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-lightbulb fs-1 text-primary d-block mb-3"></i><h4>Innovation</h4><p class="text-muted">Modern solutions for investing</p></div></div>
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-people fs-1 text-primary d-block mb-3"></i><h4>Community</h4><p class="text-muted">Growing together as investors</p></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'contact': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Contact Us</h1><p class="lead">We'd love to hear from you</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-5">
                    <div class="col-md-6">
                        <h3 class="mb-4">Get in Touch</h3>
                        <form class="contact-form">
                            <div class="mb-3"><label class="form-label">Full Name</label><input type="text" class="form-control" name="name" required></div>
                            <div class="mb-3"><label class="form-label">Email Address</label><input type="email" class="form-control" name="email" required></div>
                            <div class="mb-3"><label class="form-label">Phone Number</label><input type="tel" class="form-control" name="phone"></div>
                            <div class="mb-3"><label class="form-label">Subject</label><select class="form-select" name="subject"><option>General Inquiry</option><option>Investment Questions</option><option>Technical Support</option><option>Partnership</option></select></div>
                            <div class="mb-3"><label class="form-label">Message</label><textarea class="form-control" name="message" rows="5" required></textarea></div>
                            <button type="submit" class="btn btn-primary btn-lg">Send Message</button>
                        </form>
                    </div>
                    <div class="col-md-6">
                        <h3 class="mb-4">Contact Information</h3>
                        <div class="mb-4"><h5><i class="bi bi-geo-alt text-primary me-2"></i>Address</h5><p class="text-muted">123 Investment Street<br>Financial District<br>New York, NY 10001</p></div>
                        <div class="mb-4"><h5><i class="bi bi-envelope text-primary me-2"></i>Email</h5><p class="text-muted">info@pact-invest.com</p></div>
                        <div class="mb-4"><h5><i class="bi bi-telephone text-primary me-2"></i>Phone</h5><p class="text-muted">+1 (555) 123-4567</p></div>
                        <div class="mb-4"><h5><i class="bi bi-clock text-primary me-2"></i>Business Hours</h5><p class="text-muted">Monday - Friday: 9am - 6pm<br>Saturday - Sunday: Closed</p></div>
                    </div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'faq': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">FAQ</h1><p class="lead">Frequently Asked Questions</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row justify-content-center"><div class="col-lg-8">
                    <div class="accordion" id="faqAccordion">
                        <div class="accordion-item"><h2 class="accordion-header"><button class="accordion-button" type="button" data-bs-toggle="collapse" data-bs-target="#faq1">What is fractional real estate investing?</button></h2><div id="faq1" class="accordion-collapse collapse show"><div class="accordion-body">Fractional investing allows you to purchase a share of a property rather than the entire asset. This makes real estate investment accessible with smaller amounts of capital.</div></div></div>
                        <div class="accordion-item"><h2 class="accordion-header"><button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#faq2">What is the minimum investment?</button></h2><div id="faq2" class="accordion-collapse collapse"><div class="accordion-body">Our minimum investment starts at $1,000, making it accessible for investors at various financial levels.</div></div></div>
                        <div class="accordion-item"><h2 class="accordion-header"><button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#faq3">How do I receive returns?</button></h2><div id="faq3" class="accordion-collapse collapse"><div class="accordion-body">Returns are distributed quarterly to your wallet. You can withdraw funds or reinvest at any time.</div></div></div>
                        <div class="accordion-item"><h2 class="accordion-header"><button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#faq4">Is my investment secure?</button></h2><div id="faq4" class="accordion-collapse collapse"><div class="accordion-body">Yes, all investments are backed by real property assets and managed through legally structured SPVs (Special Purpose Vehicles).</div></div></div>
                        <div class="accordion-item"><h2 class="accordion-header"><button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#faq5">How do I get started?</button></h2><div id="faq5" class="accordion-collapse collapse"><div class="accordion-body">Simply create an account, complete our KYC verification, browse available properties, and make your first investment!</div></div></div>
                    </div>
                </div></div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'gallery': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Our Properties</h1><p class="lead">Explore our premium real estate portfolio</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4">
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Luxury Apartment</h5><p class="card-text text-muted">Modern living in the heart of the city</p></div></div></div>
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Commercial Office</h5><p class="card-text text-muted">Prime business location</p></div></div></div>
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Retail Space</h5><p class="card-text text-muted">High-traffic shopping area</p></div></div></div>
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Beachfront Villa</h5><p class="card-text text-muted">Exclusive coastal property</p></div></div></div>
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Industrial Warehouse</h5><p class="card-text text-muted">Strategic logistics hub</p></div></div></div>
                    <div class="col-md-4"><div class="card h-100 shadow-sm"><img src="https://via.placeholder.com/400x300" class="card-img-top" alt="Property"><div class="card-body"><h5 class="card-title">Student Housing</h5><p class="card-text text-muted">Near major university</p></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'landing': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white; min-height: 80vh; display: flex; align-items: center;">
                <div class="container">
                    <h1 class="display-3 fw-bold mb-4">Invest in Premium Real Estate</h1>
                    <p class="lead mb-4 opacity-90">Build wealth through fractional property investment. Start with as little as $1,000.</p>
                    <div class="d-flex gap-3 justify-content-center"><a href="/register" class="btn btn-light btn-lg">Get Started Free</a><a href="/properties" class="btn btn-outline-light btn-lg">View Properties</a></div>
                    <div class="row mt-5 pt-4">
                        <div class="col-md-4"><h3 class="display-5 fw-bold">$50M+</h3><p class="opacity-75">Properties Under Management</p></div>
                        <div class="col-md-4"><h3 class="display-5 fw-bold">12%</h3><p class="opacity-75">Average Annual Returns</p></div>
                        <div class="col-md-4"><h3 class="display-5 fw-bold">5,000+</h3><p class="opacity-75">Happy Investors</p></div>
                    </div>
                </div>
            </section>
            <section class="py-5"><div class="container text-center">
                <h2 class="mb-5">Why Choose PACT?</h2>
                <div class="row g-4">
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-shield-check fs-1 text-primary d-block mb-3"></i><h4>Secure & Regulated</h4><p class="text-muted">All investments are legally structured and protected</p></div></div>
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-graph-up-arrow fs-1 text-primary d-block mb-3"></i><h4>Strong Returns</h4><p class="text-muted">Competitive returns from premium properties</p></div></div>
                    <div class="col-md-4"><div class="p-4"><i class="bi bi-cash-stack fs-1 text-primary d-block mb-3"></i><h4>Low Minimum</h4><p class="text-muted">Start investing with just $1,000</p></div></div>
                </div>
            </div></section>
            <section class="py-5" style="background: #f8fafc;"><div class="container text-center">
                <h2 class="mb-4">Ready to Start Investing?</h2>
                <p class="lead text-muted mb-4">Join thousands of investors building wealth through real estate.</p>
                <a href="/register" class="btn btn-primary btn-lg">Create Your Free Account</a>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'blog': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Blog</h1><p class="lead">Insights and updates from our team</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4">
                    <div class="col-md-4"><div class="card h-100"><img src="https://via.placeholder.com/400x250" class="card-img-top" alt="Blog Post"><div class="card-body"><span class="badge bg-primary mb-2">Investment</span><h5 class="card-title">Getting Started with Real Estate Investing</h5><p class="card-text text-muted">Learn the basics of real estate investment and how to build your portfolio.</p><a href="#" class="btn btn-outline-primary btn-sm">Read More</a></div><div class="card-footer text-muted"><small>December 1, 2024</small></div></div></div>
                    <div class="col-md-4"><div class="card h-100"><img src="https://via.placeholder.com/400x250" class="card-img-top" alt="Blog Post"><div class="card-body"><span class="badge bg-success mb-2">Market</span><h5 class="card-title">Real Estate Market Trends 2024</h5><p class="card-text text-muted">Analysis of current market conditions and investment opportunities.</p><a href="#" class="btn btn-outline-primary btn-sm">Read More</a></div><div class="card-footer text-muted"><small>November 28, 2024</small></div></div></div>
                    <div class="col-md-4"><div class="card h-100"><img src="https://via.placeholder.com/400x250" class="card-img-top" alt="Blog Post"><div class="card-body"><span class="badge bg-info mb-2">Tips</span><h5 class="card-title">Diversifying Your Investment Portfolio</h5><p class="card-text text-muted">Strategies for building a balanced real estate portfolio.</p><a href="#" class="btn btn-outline-primary btn-sm">Read More</a></div><div class="card-footer text-muted"><small>November 20, 2024</small></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'events': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Events</h1><p class="lead">Join us at our upcoming events</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4">
                    <div class="col-12"><div class="card border-primary"><div class="card-body"><div class="row align-items-center"><div class="col-md-2 text-center"><div class="bg-primary text-white p-3 rounded"><h3 class="mb-0">15</h3><p class="mb-0">DEC</p></div></div><div class="col-md-7"><h4>Investor Summit 2024</h4><p class="text-muted mb-0"><i class="bi bi-geo-alt me-2"></i>Virtual Event | <i class="bi bi-clock ms-2 me-2"></i>2:00 PM EST</p></div><div class="col-md-3 text-end"><a href="#" class="btn btn-primary">Register Now</a></div></div></div></div></div>
                    <div class="col-12"><div class="card"><div class="card-body"><div class="row align-items-center"><div class="col-md-2 text-center"><div class="bg-secondary text-white p-3 rounded"><h3 class="mb-0">22</h3><p class="mb-0">DEC</p></div></div><div class="col-md-7"><h4>Property Showcase Webinar</h4><p class="text-muted mb-0"><i class="bi bi-geo-alt me-2"></i>Online | <i class="bi bi-clock ms-2 me-2"></i>11:00 AM EST</p></div><div class="col-md-3 text-end"><a href="#" class="btn btn-outline-primary">Learn More</a></div></div></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'menu': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Our Services</h1><p class="lead">Investment solutions tailored to your needs</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4">
                    <div class="col-md-6"><div class="card h-100 border-0 shadow-sm"><div class="card-body p-4"><h4><i class="bi bi-building text-primary me-2"></i>Residential Investment</h4><p class="text-muted">Invest in premium residential properties including apartments, condos, and single-family homes.</p><ul class="list-unstyled"><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Minimum: $1,000</li><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Expected Return: 8-12%</li><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Quarterly Distributions</li></ul><a href="/properties" class="btn btn-primary">View Properties</a></div></div></div>
                    <div class="col-md-6"><div class="card h-100 border-0 shadow-sm"><div class="card-body p-4"><h4><i class="bi bi-shop text-primary me-2"></i>Commercial Investment</h4><p class="text-muted">Access commercial real estate including office spaces, retail locations, and mixed-use developments.</p><ul class="list-unstyled"><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Minimum: $5,000</li><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Expected Return: 10-15%</li><li class="mb-2"><i class="bi bi-check text-success me-2"></i>Monthly Distributions</li></ul><a href="/properties" class="btn btn-primary">View Properties</a></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'team': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Our Team</h1><p class="lead">Meet the experts behind PACT</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4 justify-content-center">
                    <div class="col-md-4 text-center"><div class="card border-0 shadow-sm"><div class="card-body p-4"><img src="https://via.placeholder.com/200" class="rounded-circle mb-3" alt="Team Member"><h5>Jane Smith</h5><p class="text-primary mb-2">CEO & Founder</p><p class="text-muted small">20+ years in real estate investment</p><div class="d-flex justify-content-center gap-2"><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-linkedin"></i></a><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-twitter"></i></a></div></div></div></div>
                    <div class="col-md-4 text-center"><div class="card border-0 shadow-sm"><div class="card-body p-4"><img src="https://via.placeholder.com/200" class="rounded-circle mb-3" alt="Team Member"><h5>John Davis</h5><p class="text-primary mb-2">Chief Investment Officer</p><p class="text-muted small">Former Goldman Sachs Managing Director</p><div class="d-flex justify-content-center gap-2"><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-linkedin"></i></a><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-twitter"></i></a></div></div></div></div>
                    <div class="col-md-4 text-center"><div class="card border-0 shadow-sm"><div class="card-body p-4"><img src="https://via.placeholder.com/200" class="rounded-circle mb-3" alt="Team Member"><h5>Emily Brown</h5><p class="text-primary mb-2">Head of Operations</p><p class="text-muted small">15+ years in property management</p><div class="d-flex justify-content-center gap-2"><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-linkedin"></i></a><a href="#" class="btn btn-sm btn-outline-primary"><i class="bi bi-twitter"></i></a></div></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'pricing': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Investment Plans</h1><p class="lead">Choose the right plan for your investment goals</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4 justify-content-center">
                    <div class="col-md-4"><div class="card h-100 text-center"><div class="card-header py-3 bg-light"><h5 class="mb-0">Starter</h5></div><div class="card-body"><h2 class="display-5 fw-bold mb-0">$1,000</h2><p class="text-muted">Minimum Investment</p><hr><ul class="list-unstyled text-start mb-4"><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Access all properties</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Quarterly distributions</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Basic reporting</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Email support</li></ul><a href="/register" class="btn btn-outline-primary btn-lg w-100">Get Started</a></div></div></div>
                    <div class="col-md-4"><div class="card h-100 text-center border-primary"><div class="card-header py-3 bg-primary text-white"><h5 class="mb-0">Premium</h5><span class="badge bg-warning">Most Popular</span></div><div class="card-body"><h2 class="display-5 fw-bold mb-0">$10,000</h2><p class="text-muted">Minimum Investment</p><hr><ul class="list-unstyled text-start mb-4"><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Priority property access</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Monthly distributions</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Advanced analytics</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Dedicated support</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Tax documents</li></ul><a href="/register" class="btn btn-primary btn-lg w-100">Get Started</a></div></div></div>
                    <div class="col-md-4"><div class="card h-100 text-center"><div class="card-header py-3 bg-dark text-white"><h5 class="mb-0">Enterprise</h5></div><div class="card-body"><h2 class="display-5 fw-bold mb-0">$100,000+</h2><p class="text-muted">Minimum Investment</p><hr><ul class="list-unstyled text-start mb-4"><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Exclusive opportunities</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Custom distributions</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Personal advisor</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>White-glove service</li><li class="py-2"><i class="bi bi-check2 text-success me-2"></i>Co-investment options</li></ul><a href="/page/contact" class="btn btn-dark btn-lg w-100">Contact Us</a></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
        'testimonials': {
            'html': '''<section class="py-5 text-center" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); color: white;">
                <div class="container"><h1 class="display-4 fw-bold">Testimonials</h1><p class="lead">What our investors say about us</p></div>
            </section>
            <section class="py-5"><div class="container">
                <div class="row g-4">
                    <div class="col-md-4"><div class="card h-100 border-0 shadow-sm"><div class="card-body p-4"><div class="mb-3"><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i></div><p class="mb-4">"PACT made real estate investing accessible for me. The returns have been fantastic and the platform is incredibly easy to use!"</p><div class="d-flex align-items-center"><img src="https://via.placeholder.com/60" class="rounded-circle me-3" alt="Investor"><div><strong>Sarah Johnson</strong><br><small class="text-muted">Investor since 2022</small></div></div></div></div></div>
                    <div class="col-md-4"><div class="card h-100 border-0 shadow-sm"><div class="card-body p-4"><div class="mb-3"><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i></div><p class="mb-4">"The transparency and quality of properties on this platform is unmatched. I've diversified my portfolio significantly."</p><div class="d-flex align-items-center"><img src="https://via.placeholder.com/60" class="rounded-circle me-3" alt="Investor"><div><strong>Michael Chen</strong><br><small class="text-muted">Investor since 2023</small></div></div></div></div></div>
                    <div class="col-md-4"><div class="card h-100 border-0 shadow-sm"><div class="card-body p-4"><div class="mb-3"><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i><i class="bi bi-star-fill text-warning"></i></div><p class="mb-4">"Excellent customer support and the quarterly distributions are always on time. Highly recommend PACT!"</p><div class="d-flex align-items-center"><img src="https://via.placeholder.com/60" class="rounded-circle me-3" alt="Investor"><div><strong>Emily Rodriguez</strong><br><small class="text-muted">Investor since 2022</small></div></div></div></div></div>
                </div>
            </div></section>''',
            'css': '',
            'javascript': ''
        },
    }
    return templates.get(template_type, templates['blank'])


@app.route('/admin/page-editor/<int:page_id>')
@admin_required
def admin_page_editor(page_id):
    """Page editor with GrapesJS drag-and-drop interface"""
    page = db.session.get(Page, page_id)
    if not page:
        flash('Page not found.', 'danger')
        return redirect(url_for('admin.index'))
    return render_template('admin/page_editor.html', page=page, admin_base_template='admin/base.html')


@app.route('/admin/pages')
@admin_required
def admin_pages():
    """Website builder pages management"""
    pages = Page.query.order_by(Page.updated_at.desc()).all()
    form_submissions = FormSubmission.query.order_by(FormSubmission.submitted_at.desc()).limit(50).all()
    form_count = FormSubmission.query.filter_by(is_read=False).count()
    return render_template('admin/pages.html', pages=pages, form_submissions=form_submissions, form_count=form_count, admin_base_template='admin/base.html')


@app.route('/admin/edit-homepage')
@admin_required
def admin_edit_homepage():
    """Edit the homepage with the website builder"""
    homepage = Page.query.filter_by(slug='homepage').first()
    if not homepage:
        homepage = Page(
            title='Homepage',
            slug='homepage',
            page_type='landing',
            is_published=True,
            project_json=get_homepage_template()
        )
        db.session.add(homepage)
        db.session.commit()
    return render_template('admin/page_editor.html', page=homepage, is_homepage=True, admin_base_template='admin/base.html')


def get_homepage_template():
    """Get the default homepage template for GrapesJS editor"""
    return {
        'html': '''<nav class="navbar navbar-expand-lg navbar-dark" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%);">
            <div class="container">
                <a class="navbar-brand fw-bold" href="/"><i class="bi bi-building me-2"></i>PACT</a>
                <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav">
                    <span class="navbar-toggler-icon"></span>
                </button>
                <div class="collapse navbar-collapse" id="navbarNav">
                    <ul class="navbar-nav me-auto">
                        <li class="nav-item"><a class="nav-link" href="/properties">Properties</a></li>
                    </ul>
                    <a href="/login" class="btn btn-outline-light me-2">Login</a>
                    <a href="/register" class="btn btn-light">Get Started</a>
                </div>
            </div>
        </nav>

        <section class="py-5 text-white" style="background: linear-gradient(135deg, #1a365d 0%, #2c5282 100%); min-height: 70vh; display: flex; align-items: center;">
            <div class="container">
                <div class="row align-items-center">
                    <div class="col-lg-6">
                        <h1 class="display-4 fw-bold mb-4">Invest in Premium Real Estate</h1>
                        <p class="lead mb-4">Access institutional-grade property investments with as little as $1,000. Earn passive income through rental yields and capital appreciation.</p>
                        <div class="d-flex gap-3">
                            <a href="/properties" class="btn btn-light btn-lg">Browse Properties</a>
                            <a href="/register" class="btn btn-outline-light btn-lg">Start Investing</a>
                        </div>
                    </div>
                    <div class="col-lg-6 text-center">
                        <div class="row g-4 mt-4">
                            <div class="col-6">
                                <div class="bg-white bg-opacity-10 rounded-3 p-4">
                                    <h3 class="fw-bold mb-1">$10M+</h3>
                                    <p class="mb-0 opacity-75">Total Invested</p>
                                </div>
                            </div>
                            <div class="col-6">
                                <div class="bg-white bg-opacity-10 rounded-3 p-4">
                                    <h3 class="fw-bold mb-1">500+</h3>
                                    <p class="mb-0 opacity-75">Investors</p>
                                </div>
                            </div>
                            <div class="col-6">
                                <div class="bg-white bg-opacity-10 rounded-3 p-4">
                                    <h3 class="fw-bold mb-1">12%</h3>
                                    <p class="mb-0 opacity-75">Avg. Returns</p>
                                </div>
                            </div>
                            <div class="col-6">
                                <div class="bg-white bg-opacity-10 rounded-3 p-4">
                                    <h3 class="fw-bold mb-1">25+</h3>
                                    <p class="mb-0 opacity-75">Properties</p>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <section class="py-5">
            <div class="container">
                <div class="text-center mb-5">
                    <h2 class="fw-bold">Featured Properties</h2>
                    <p class="text-muted">Discover curated investment opportunities in prime locations</p>
                </div>
                <div class="row g-4">
                    <div class="col-md-4">
                        <div class="card h-100">
                            <img src="https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?w=400" class="card-img-top" alt="Property">
                            <div class="card-body">
                                <span class="badge bg-success mb-2">Funding</span>
                                <h5 class="card-title">Luxury Apartments</h5>
                                <p class="text-muted small">Premium residential complex in downtown area</p>
                                <a href="/properties" class="btn btn-primary w-100">View Details</a>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="card h-100">
                            <img src="https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?w=400" class="card-img-top" alt="Property">
                            <div class="card-body">
                                <span class="badge bg-success mb-2">Funding</span>
                                <h5 class="card-title">Commercial Complex</h5>
                                <p class="text-muted small">Mixed-use development with retail and office space</p>
                                <a href="/properties" class="btn btn-primary w-100">View Details</a>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="card h-100">
                            <img src="https://images.unsplash.com/photo-1580587771525-78b9dba3b914?w=400" class="card-img-top" alt="Property">
                            <div class="card-body">
                                <span class="badge bg-primary mb-2">Coming Soon</span>
                                <h5 class="card-title">Beachfront Villa</h5>
                                <p class="text-muted small">Exclusive beachfront property with ocean views</p>
                                <a href="/properties" class="btn btn-primary w-100">View Details</a>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="text-center mt-4">
                    <a href="/properties" class="btn btn-outline-primary btn-lg">View All Properties</a>
                </div>
            </div>
        </section>

        <section class="bg-light py-5">
            <div class="container">
                <div class="text-center mb-5">
                    <h2 class="fw-bold">How It Works</h2>
                    <p class="text-muted">Start your real estate investment journey in 4 simple steps</p>
                </div>
                <div class="row g-4">
                    <div class="col-md-3 text-center">
                        <div class="rounded-circle bg-primary bg-opacity-10 d-inline-flex align-items-center justify-content-center mb-3" style="width: 80px; height: 80px;">
                            <i class="bi bi-person-plus display-5 text-primary"></i>
                        </div>
                        <h5>1. Sign Up</h5>
                        <p class="text-muted mb-0">Create your account and complete KYC verification</p>
                    </div>
                    <div class="col-md-3 text-center">
                        <div class="rounded-circle bg-primary bg-opacity-10 d-inline-flex align-items-center justify-content-center mb-3" style="width: 80px; height: 80px;">
                            <i class="bi bi-search display-5 text-primary"></i>
                        </div>
                        <h5>2. Browse</h5>
                        <p class="text-muted mb-0">Explore curated property listings</p>
                    </div>
                    <div class="col-md-3 text-center">
                        <div class="rounded-circle bg-primary bg-opacity-10 d-inline-flex align-items-center justify-content-center mb-3" style="width: 80px; height: 80px;">
                            <i class="bi bi-credit-card display-5 text-primary"></i>
                        </div>
                        <h5>3. Invest</h5>
                        <p class="text-muted mb-0">Purchase fractional shares securely</p>
                    </div>
                    <div class="col-md-3 text-center">
                        <div class="rounded-circle bg-primary bg-opacity-10 d-inline-flex align-items-center justify-content-center mb-3" style="width: 80px; height: 80px;">
                            <i class="bi bi-graph-up-arrow display-5 text-primary"></i>
                        </div>
                        <h5>4. Earn</h5>
                        <p class="text-muted mb-0">Receive rental income distributions</p>
                    </div>
                </div>
            </div>
        </section>

        <footer class="py-5" style="background: #1a365d; color: white;">
            <div class="container">
                <div class="row">
                    <div class="col-md-4 mb-4">
                        <h5 class="fw-bold mb-3"><i class="bi bi-building me-2"></i>PACT</h5>
                        <p class="text-light opacity-75">Invest in premium real estate with confidence. Fractional ownership made simple.</p>
                    </div>
                    <div class="col-md-4 mb-4">
                        <h6 class="fw-bold mb-3">Quick Links</h6>
                        <ul class="list-unstyled">
                            <li class="mb-2"><a href="/properties" class="text-light text-decoration-none">Properties</a></li>
                            <li class="mb-2"><a href="/page/about" class="text-light text-decoration-none">About Us</a></li>
                            <li class="mb-2"><a href="/page/contact" class="text-light text-decoration-none">Contact</a></li>
                        </ul>
                    </div>
                    <div class="col-md-4 mb-4">
                        <h6 class="fw-bold mb-3">Connect</h6>
                        <div class="d-flex gap-3">
                            <a href="#" class="text-light fs-4"><i class="bi bi-facebook"></i></a>
                            <a href="#" class="text-light fs-4"><i class="bi bi-twitter"></i></a>
                            <a href="#" class="text-light fs-4"><i class="bi bi-linkedin"></i></a>
                            <a href="#" class="text-light fs-4"><i class="bi bi-instagram"></i></a>
                        </div>
                    </div>
                </div>
                <hr class="my-4 opacity-25">
                <div class="text-center opacity-75">
                    <p class="mb-0">&copy; 2024 PACT Investment Platform. All rights reserved.</p>
                </div>
            </div>
        </footer>''',
        'css': '',
        'javascript': ''
    }


@app.route('/api/pages', methods=['POST'])
@admin_required
def api_create_page():
    """Create a new page"""
    data = request.get_json()
    title = data.get('title', 'New Page')
    slug = data.get('slug') or generate_slug(title)
    page_type = data.get('page_type', 'blank')

    existing = Page.query.filter_by(slug=slug).first()
    if existing:
        return jsonify({'error': 'A page with this slug already exists'}), 400

    user = get_current_user()
    page = Page(
        title=title,
        slug=slug,
        project_json=get_page_template(page_type),
        page_type=page_type,
        created_by=user.id if user else None
    )
    db.session.add(page)
    db.session.commit()

    return jsonify({'success': True, 'id': page.id, 'slug': page.slug})


@app.route('/api/pages/<int:page_id>', methods=['DELETE'])
@admin_required
def api_delete_page(page_id):
    """Delete a page"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    if page.slug == 'homepage':
        return jsonify({'error': 'Cannot delete the homepage'}), 400

    db.session.delete(page)
    db.session.commit()

    return jsonify({'success': True})


@app.route('/api/pages/<int:page_id>/duplicate', methods=['POST'])
@admin_required
def api_duplicate_page(page_id):
    """Duplicate a page"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    base_slug = page.slug + '-copy'
    slug = base_slug
    counter = 1
    while Page.query.filter_by(slug=slug).first():
        slug = f"{base_slug}-{counter}"
        counter += 1

    user = get_current_user()
    new_page = Page(
        title=f"{page.title} (Copy)",
        slug=slug,
        project_json=page.project_json.copy() if page.project_json else {},
        page_type=page.page_type,
        is_published=False,
        created_by=user.id if user else None
    )
    db.session.add(new_page)
    db.session.commit()

    return jsonify({'success': True, 'id': new_page.id, 'slug': new_page.slug})


@app.route('/api/pages/<int:page_id>/load', methods=['GET'])
@admin_required
def api_load_page(page_id):
    """Load page data for GrapesJS editor"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'html': '', 'css': '', 'javascript': ''}), 200

    data = page.project_json or {}
    if not isinstance(data, dict):
        data = {}

    return jsonify({
        'html': data.get('html', ''),
        'css': data.get('css', ''),
        'javascript': data.get('javascript', '')
    })


@app.route('/api/pages/<int:page_id>/save', methods=['POST'])
@admin_required
def api_save_page(page_id):
    """Save page data from GrapesJS editor"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    data = request.get_json()
    page.project_json = data
    page.updated_at = datetime.utcnow()
    db.session.commit()

    return jsonify({'success': True})


@app.route('/api/pages/<int:page_id>/publish', methods=['POST'])
@admin_required
def api_publish_page(page_id):
    """Publish a page to make it publicly accessible"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    page.is_published = True
    db.session.commit()

    return jsonify({'success': True, 'published': True})


@app.route('/api/pages/<int:page_id>/unpublish', methods=['POST'])
@admin_required
def api_unpublish_page(page_id):
    """Unpublish a page"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    page.is_published = False
    db.session.commit()

    return jsonify({'success': True, 'published': False})


@app.route('/api/upload-asset', methods=['POST'])
@admin_required
def api_upload_asset():
    """Upload an image or file for use in pages"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if file:
        filename = secure_filename(file.filename)
        unique_filename = f"{secrets.token_hex(8)}_{filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(file_path)

        url = url_for('serve_upload', filename=unique_filename, _external=True)
        return jsonify({
            'src': url,
            'data': {'url': url, 'filename': filename}
        })

    return jsonify({'error': 'Upload failed'}), 500


@app.route('/uploads/<filename>')
def serve_upload(filename):
    """Serve uploaded files"""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/api/form-submit/<int:page_id>', methods=['POST'])
def api_submit_form(page_id):
    """Handle form submissions from public pages"""
    page = db.session.get(Page, page_id)
    if not page:
        return jsonify({'error': 'Page not found'}), 404

    data = request.get_json() or request.form.to_dict()

    submission = FormSubmission(
        page_id=page_id,
        form_name=data.get('_form_name', 'Contact Form'),
        data=data,
        ip_address=request.remote_addr,
        user_agent=request.headers.get('User-Agent', '')[:500]
    )
    db.session.add(submission)
    db.session.commit()

    return jsonify({'success': True, 'message': 'Form submitted successfully'})


@app.route('/api/site-settings', methods=['GET'])
@admin_required
def api_get_site_settings():
    """Get all site settings"""
    settings = {}
    for s in SiteSettings.query.all():
        settings[s.key] = s.value
    return jsonify(settings)


@app.route('/api/site-settings', methods=['POST'])
@admin_required
def api_save_site_settings():
    """Save site settings"""
    data = request.get_json()

    for key, value in data.items():
        setting = SiteSettings.query.filter_by(key=key).first()
        if setting:
            setting.value = value
        else:
            setting = SiteSettings(key=key, value=value)
            db.session.add(setting)

    db.session.commit()
    return jsonify({'success': True})


@app.route('/api/site-settings/<key>', methods=['GET'])
def api_get_site_setting(key):
    """Get a specific site setting"""
    setting = SiteSettings.query.filter_by(key=key).first()
    if not setting:
        return jsonify({'value': None})
    return jsonify({'value': setting.value})


@app.route('/api/all-pages', methods=['GET'])
@admin_required
def api_get_all_pages():
    """Get all pages for navigation management"""
    pages = Page.query.order_by(Page.title).all()
    return jsonify([{
        'id': p.id,
        'title': p.title,
        'slug': p.slug,
        'is_published': p.is_published,
        'page_type': p.page_type
    } for p in pages])


@app.route('/page/<slug>')
def view_public_page(slug):
    """View a published page"""
    page = Page.query.filter_by(slug=slug, is_published=True).first()
    if not page:
        abort(404)

    project = page.project_json or {}
    html_content = project.get('html', '')
    css_content = project.get('css', '')
    js_content = project.get('javascript', '')

    return render_template('public_page.html', 
                          page=page, 
                          html_content=html_content,
                          css_content=css_content,
                          js_content=js_content)


from flask import send_from_directory


@app.route('/api/file-attachments/upload', methods=['POST'])
@admin_required
def api_upload_file_attachment():
    """Upload a file and create a FileAttachment record"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    attachment_type = request.form.get('attachment_type', 'general')
    entity_type = request.form.get('entity_type')
    entity_id = request.form.get('entity_id')
    description = request.form.get('description', '')

    if file:
        original_filename = file.filename
        filename = secure_filename(original_filename)
        unique_filename = f"{secrets.token_hex(8)}_{filename}"
        file_path = os.path.join(app.config.get('UPLOAD_FOLDER', 'static/uploads'), unique_filename)

        os.makedirs(os.path.dirname(file_path) if os.path.dirname(file_path) else 'static/uploads', exist_ok=True)
        file.save(file_path)

        file_size = os.path.getsize(file_path)
        mime_type = file.content_type or 'application/octet-stream'

        file_url = url_for('serve_upload', filename=unique_filename, _external=True)

        try:
            att_type = FileAttachmentType(attachment_type)
        except ValueError:
            att_type = FileAttachmentType.GENERAL

        current_user = get_current_user()

        attachment = FileAttachment(
            original_filename=original_filename,
            stored_filename=unique_filename,
            file_url=file_url,
            file_size=file_size,
            mime_type=mime_type,
            attachment_type=att_type,
            entity_type=entity_type,
            entity_id=uuid.UUID(entity_id) if entity_id else None,
            description=description,
            uploaded_by=current_user.id if current_user else None
        )
        db.session.add(attachment)
        db.session.commit()

        return jsonify({
            'success': True,
            'attachment': {
                'id': str(attachment.id),
                'filename': attachment.original_filename,
                'url': attachment.file_url,
                'size': attachment.file_size,
                'type': attachment.attachment_type.value
            }
        })

    return jsonify({'error': 'Upload failed'}), 500


@app.route('/api/file-attachments', methods=['GET'])
@admin_required
def api_list_file_attachments():
    """List file attachments with optional filtering"""
    entity_type = request.args.get('entity_type')
    entity_id = request.args.get('entity_id')
    attachment_type = request.args.get('attachment_type')

    query = FileAttachment.query

    if entity_type:
        query = query.filter(FileAttachment.entity_type == entity_type)
    if entity_id:
        query = query.filter(FileAttachment.entity_id == uuid.UUID(entity_id))
    if attachment_type:
        query = query.filter(FileAttachment.attachment_type == FileAttachmentType(attachment_type))

    attachments = query.order_by(FileAttachment.created_at.desc()).limit(100).all()

    return jsonify([{
        'id': str(a.id),
        'filename': a.original_filename,
        'url': a.file_url,
        'size': a.file_size,
        'type': a.attachment_type.value,
        'mime_type': a.mime_type,
        'created_at': a.created_at.isoformat() if a.created_at else None
    } for a in attachments])


@app.route('/api/file-attachments/<attachment_id>', methods=['DELETE'])
@admin_required
def api_delete_file_attachment(attachment_id):
    """Delete a file attachment"""
    attachment = db.session.get(FileAttachment, uuid.UUID(attachment_id))
    if not attachment:
        return jsonify({'error': 'Attachment not found'}), 404

    if attachment.stored_filename:
        file_path = os.path.join(app.config.get('UPLOAD_FOLDER', 'static/uploads'), attachment.stored_filename)
        if os.path.exists(file_path):
            os.remove(file_path)

    db.session.delete(attachment)
    db.session.commit()

    return jsonify({'success': True})


ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
ALLOWED_DOCUMENT_EXTENSIONS = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


def allowed_file(filename, file_type='image'):
    """Check if file extension is allowed"""
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    if file_type == 'image':
        return ext in ALLOWED_IMAGE_EXTENSIONS
    elif file_type == 'document':
        return ext in ALLOWED_DOCUMENT_EXTENSIONS
    return ext in ALLOWED_IMAGE_EXTENSIONS | ALLOWED_DOCUMENT_EXTENSIONS


def validate_property_media_for_publish(property_id):
    """Validate that property has all required media uploaded via admin"""
    errors = []

    if not property_id:
        errors.append("Property ID is required for publishing")
        return errors

    property_obj = db.session.get(Property, property_id)
    if not property_obj:
        errors.append("Property not found")
        return errors

    featured_image = PropertyMedia.query.filter_by(
        property_id=property_id,
        media_type=PropertyMediaType.FEATURED_IMAGE,
        is_active=True,
        uploaded_via_admin=True
    ).first()

    if not featured_image:
        errors.append("Featured image must be uploaded via admin")
    elif featured_image.property_id != property_id:
        errors.append("Featured image is not associated with this property")
    elif featured_image.original_property_id is not None and featured_image.original_property_id != property_id:
        errors.append("Featured image was originally uploaded for a different property - media from other projects cannot be used")

    gallery_images = PropertyMedia.query.filter_by(
        property_id=property_id,
        media_type=PropertyMediaType.GALLERY_IMAGE,
        is_active=True,
        uploaded_via_admin=True
    ).all()

    if len(gallery_images) < 1:
        errors.append("At least one gallery image must be uploaded via admin")

    for img in gallery_images:
        if img.property_id != property_id:
            errors.append(f"Gallery image {img.id} is not properly associated with this property")
        elif img.original_property_id is not None and img.original_property_id != property_id:
            errors.append(f"Gallery image was originally uploaded for a different property - media from other projects cannot be used")

    all_media = PropertyMedia.query.filter_by(
        property_id=property_id,
        is_active=True
    ).all()

    for media in all_media:
        if media.property_id is None:
            errors.append(f"Media {media.id} has NULL property_id - integrity error detected")
        if media.original_property_id is not None and media.original_property_id != property_id:
            errors.append(f"Media {media.original_filename} was not uploaded for this property")

    return errors


@app.route('/api/properties/<property_id>/media/upload', methods=['POST'])
@admin_required
def api_upload_property_media(property_id):
    if not property_id or property_id == 'None':
        return jsonify({'error': 'Invalid property ID. Save property as draft first.'}), 400

    try:
        property_uuid = uuid.UUID(property_id)
    except ValueError:
        return jsonify({'error': 'Invalid property ID format'}), 400

    property_obj = db.session.get(Property, property_uuid)
    if not property_obj:
        return jsonify({'error': 'Property not found'}), 404

    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    media_type_str = request.form.get('media_type', 'gallery_image')

    try:
        media_type = PropertyMediaType(media_type_str)
    except ValueError:
        return jsonify({'error': f'Invalid media type: {media_type_str}'}), 400

    file_type = (
        'image'
        if media_type in [PropertyMediaType.FEATURED_IMAGE, PropertyMediaType.GALLERY_IMAGE]
        else 'document'
    )

    if not allowed_file(file.filename, file_type):
        allowed_exts = (
            ALLOWED_IMAGE_EXTENSIONS
            if file_type == 'image'
            else ALLOWED_DOCUMENT_EXTENSIONS
        )
        return jsonify({'error': f'File type not allowed. Allowed types: {", ".join(allowed_exts)}'}), 400

    original_filename = file.filename
    filename = secure_filename(original_filename)
    unique_filename = f"property_{property_id}_{secrets.token_hex(8)}_{filename}"

    upload_folder = os.path.join('static', 'uploads', 'properties', str(property_id))
    os.makedirs(upload_folder, exist_ok=True)

    file_path = os.path.join(upload_folder, unique_filename)
    file.save(file_path)

    file_size = os.path.getsize(file_path)
    if file_size > MAX_FILE_SIZE:
        os.remove(file_path)
        return jsonify({'error': 'File too large'}), 400

    mime_type = file.content_type or 'application/octet-stream'
    # Use relative URL so it works across different domains (dev/prod)
    file_url = url_for(
        'serve_property_media',
        property_id=property_id,
        filename=unique_filename
    )

    # ===== تحديث properties =====
    if media_type == PropertyMediaType.FEATURED_IMAGE:
        property_obj.featured_image_url = file_url

    elif media_type == PropertyMediaType.GALLERY_IMAGE:
        gallery = property_obj.gallery_images or []
        if isinstance(gallery, str):
            try:
                gallery = json.loads(gallery)
            except:
                gallery = []
        gallery.append(file_url)
        property_obj.gallery_images = gallery

    elif media_type == PropertyMediaType.DOCUMENT:
        docs = property_obj.documents_list or []
        if isinstance(docs, str):
            try:
                docs = json.loads(docs)
            except:
                docs = []
        docs.append({
            "url": file_url,
            "filename": original_filename,
            "mime_type": mime_type,
            "size": file_size,
            "uploaded_at": datetime.utcnow().isoformat()
        })
        property_obj.documents_list = docs

    # ===== PropertyMedia =====
    current_user = get_current_user()
    display_order = PropertyMedia.query.filter_by(
        property_id=property_uuid,
        media_type=media_type
    ).count()

    media = PropertyMedia(
        property_id=property_uuid,
        original_property_id=property_uuid,
        media_type=media_type,
        original_filename=original_filename,
        stored_filename=unique_filename,
        file_url=file_url,
        mime_type=mime_type,
        file_size=file_size,
        display_order=display_order,
        is_active=True,
        uploaded_via_admin=True,
        uploaded_by=current_user.id if current_user else None
    )

    db.session.add(media)
    db.session.commit()

    return jsonify({
        'success': True,
        'media': {
            'id': str(media.id),
            'filename': media.original_filename,
            'url': media.file_url,
            'size': media.file_size,
            'type': media.media_type.value,
            'mime_type': media.mime_type
        }
    })



@app.route('/api/properties/<property_id>/media', methods=['GET'])
@admin_required
def api_list_property_media(property_id):
    """List all media files for a property"""
    property_obj = db.session.get(Property, uuid.UUID(property_id))
    if not property_obj:
        return jsonify({'error': 'Property not found'}), 404

    media_type_str = request.args.get('media_type')

    query = PropertyMedia.query.filter_by(
        property_id=uuid.UUID(property_id),
        is_active=True
    )

    if media_type_str:
        try:
            media_type = PropertyMediaType(media_type_str)
            query = query.filter_by(media_type=media_type)
        except ValueError:
            pass

    media_files = query.order_by(PropertyMedia.display_order, PropertyMedia.created_at.desc()).all()

    return jsonify([{
        'id': str(m.id),
        'filename': m.original_filename,
        'url': m.file_url,
        'size': m.file_size,
        'type': m.media_type.value,
        'mime_type': m.mime_type,
        'uploaded_via_admin': m.uploaded_via_admin,
        'created_at': m.created_at.isoformat() if m.created_at else None
    } for m in media_files])


@app.route('/api/properties/<property_id>/media/<media_id>', methods=['DELETE'])
@admin_required
def api_delete_property_media(property_id, media_id):
    """Delete a property media file - admin can delete any media with audit logging"""
    media = PropertyMedia.query.filter_by(
        id=uuid.UUID(media_id),
        property_id=uuid.UUID(property_id)
    ).first()

    if not media:
        return jsonify({'error': 'Media not found'}), 404

    # Log deletion for audit trail
    logger.info(f"Admin deleting media {media_id} for property {property_id} (locked: {media.locked_at is not None}, uploaded_by: {media.uploaded_by})")

    file_path = os.path.join('static', 'uploads', 'properties', property_id, media.stored_filename)
    if os.path.exists(file_path):
        os.remove(file_path)

    property_obj = db.session.get(Property, uuid.UUID(property_id))

    if media.media_type == PropertyMediaType.FEATURED_IMAGE and property_obj:
        property_obj.featured_image_url = None
    elif media.media_type == PropertyMediaType.GALLERY_IMAGE and property_obj:
        gallery = property_obj.gallery_images or []
        if isinstance(gallery, str):
            try:
                gallery = json.loads(gallery)
            except:
                gallery = []
        if media.file_url in gallery:
            gallery.remove(media.file_url)
        property_obj.gallery_images = gallery

    db.session.delete(media)
    db.session.commit()

    return jsonify({'success': True})


@app.route('/uploads/properties/<property_id>/<filename>')
def serve_property_media(property_id, filename):
    """Serve property media files"""
    return send_from_directory(os.path.join('static', 'uploads', 'properties', property_id), filename)


@app.route('/api/contracts/generate/<investment_id>', methods=['POST'])
@admin_required
def api_generate_contract(investment_id):
    """Generate a contract for an investment using a template"""
    investment = db.session.get(Investment, uuid.UUID(investment_id))
    if not investment:
        return jsonify({'error': 'Investment not found'}), 404

    template = ContractTemplate.query.filter_by(
        property_id=investment.property_id,
        is_default=True,
        is_active=True
    ).first()

    if not template:
        template = ContractTemplate.query.filter_by(
            is_default=True,
            is_active=True
        ).first()

    if not template:
        return jsonify({'error': 'No active contract template found'}), 400

    variables = {
        'investor_name': investment.investor.full_name,
        'investor_email': investment.investor.email,
        'property_title': investment.property.title,
        'property_address': investment.property.address or '',
        'investment_amount': f"${investment.amount:,.2f}",
        'tickets_purchased': investment.tickets_purchased,
        'reference_number': investment.reference_number,
        'date': datetime.utcnow().strftime('%B %d, %Y'),
        'ticket_price': f"${investment.property.ticket_price:,.2f}" if investment.property.ticket_price else 'N/A',
    }

    contract_content = template.template_content or ''
    for key, value in variables.items():
        contract_content = contract_content.replace(f'{{{{{key}}}}}', str(value))

    doc = Document(
        user_id=investment.investor_id,
        property_id=investment.property_id,
        name=f"Investment Contract - {investment.reference_number}",
        description=f"Generated from template: {template.name}",
        document_type=DocumentType.CONTRACT,
        file_url=template.template_file_url or '/static/contracts/placeholder.pdf',
        document_metadata={'template_id': str(template.id), 'variables': variables, 'content': contract_content}
    )
    db.session.add(doc)
    db.session.flush()

    investment.contract_id = doc.id
    investment.status = InvestmentStatus.CONTRACT_SENT

    esign_request = ESignatureRequest(
        user_id=investment.investor_id,
        document_id=doc.id,
        investment_id=investment.id,
        status=ESignatureStatus.DRAFT,
        provider='internal',
        expires_at=datetime.utcnow() + timedelta(days=30),
        created_by=session.get('user_id')
    )
    db.session.add(esign_request)
    db.session.flush()

    create_notification(
        user_id=investment.investor_id,
        title='Contract Ready for Review',
        message=f'Your investment contract for {investment.property.title} is ready. Please review and sign to proceed.',
        notification_type='contract_generated',
        reference_type='esignature_request',
        reference_id=esign_request.id
    )

    db.session.commit()

    return jsonify({
        'success': True,
        'document_id': str(doc.id),
        'esign_request_id': str(esign_request.id),
        'contract': {
            'id': str(doc.id),
            'name': doc.name,
            'file_url': doc.file_url,
            'type': doc.document_type.value
        },
        'esign_request': {
            'id': str(esign_request.id),
            'status': esign_request.status.value,
            'expires_at': esign_request.expires_at.isoformat() if esign_request.expires_at else None
        },
        'message': 'Contract generated successfully'
    })


@app.route('/api/contracts/send/<esign_id>', methods=['POST'])
@admin_required
def api_send_contract(esign_id):
    """Send an e-signature request to the signer"""
    esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    if not esign:
        return jsonify({'error': 'E-signature request not found'}), 404

    if esign.status != ESignatureStatus.DRAFT:
        return jsonify({'error': 'Contract has already been sent'}), 400

    esign.status = ESignatureStatus.SENT
    esign.sent_at = datetime.utcnow()

    if esign.investment:
        esign.investment.status = InvestmentStatus.CONTRACT_SENT
        property_title = esign.investment.property.title if esign.investment.property else 'your investment'
        create_notification(
            user_id=esign.user_id,
            title='Contract Sent for Signature',
            message=f'Your investment contract for {property_title} has been sent. Please review and sign at your earliest convenience.',
            notification_type='contract_sent',
            reference_type='esignature_request',
            reference_id=esign.id
        )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Contract sent to signer'
    })


@app.route('/api/contracts/sign/<esign_id>', methods=['POST'])
@admin_required
def api_mark_contract_signed(esign_id):
    """Mark a contract as signed (for manual/internal signing)"""
    esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    if not esign:
        return jsonify({'error': 'E-signature request not found'}), 404

    if esign.status not in [ESignatureStatus.SENT, ESignatureStatus.VIEWED]:
        return jsonify({'error': 'Contract cannot be signed in current state'}), 400

    esign.status = ESignatureStatus.SIGNED
    esign.signed_at = datetime.utcnow()

    if esign.document:
        esign.document.is_signed = True
        esign.document.signed_at = datetime.utcnow()

    if esign.investment:
        esign.investment.status = InvestmentStatus.CONTRACT_SIGNED
        esign.investment.contract_signed_at = datetime.utcnow()

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Contract marked as signed'
    })


@app.route('/api/contracts/reminder/<esign_id>', methods=['POST'])
@admin_required
def api_send_reminder(esign_id):
    """Send a reminder for pending signature"""
    esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    if not esign:
        return jsonify({'error': 'E-signature request not found'}), 404

    if esign.status not in [ESignatureStatus.SENT, ESignatureStatus.VIEWED]:
        return jsonify({'error': 'Cannot send reminder for current status'}), 400

    if esign.last_reminder_at and (datetime.utcnow() - esign.last_reminder_at).total_seconds() < 86400:
        return jsonify({'error': 'Please wait 24 hours between reminders'}), 429

    esign.reminder_count = (esign.reminder_count or 0) + 1
    esign.last_reminder_at = datetime.utcnow()

    if esign.investment:
        property_title = esign.investment.property.title if esign.investment.property else 'your investment'
        create_notification(
            user_id=esign.user_id,
            title='Reminder: Contract Awaiting Signature',
            message=f'Friendly reminder: Your investment contract for {property_title} is still awaiting your signature. This is reminder #{esign.reminder_count}.',
            notification_type='contract_reminder',
            reference_type='esignature_request',
            reference_id=esign.id
        )

    db.session.commit()

    return jsonify({
        'success': True,
        'reminder_count': esign.reminder_count,
        'message': 'Reminder sent successfully'
    })


@app.route('/contract/sign/<esign_id>')
@login_required
def investor_sign_contract(esign_id):
    """Investor-facing contract signing page"""
    user = get_current_user()
    try:
        esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    except (ValueError, TypeError):
        flash('Invalid contract request.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if not esign:
        flash('Contract request not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if str(esign.user_id) != str(user.id):
        flash('You are not authorized to view this contract.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if esign.status == ESignatureStatus.DRAFT:
        flash('This contract has not been sent yet.', 'warning')
        return redirect(url_for('investor_dashboard'))

    if esign.status == ESignatureStatus.SIGNED:
        flash('This contract has already been signed.', 'info')
        return redirect(url_for('investor_dashboard'))

    if esign.expires_at and esign.expires_at < datetime.utcnow():
        esign.status = ESignatureStatus.EXPIRED
        db.session.commit()
        flash('This contract request has expired.', 'warning')
        return redirect(url_for('investor_dashboard'))

    if esign.status == ESignatureStatus.SENT:
        esign.status = ESignatureStatus.VIEWED
        esign.viewed_at = datetime.utcnow()
        db.session.commit()
        logger.info(f"Contract viewed by investor: esign_id={esign.id}, user_id={user.id}")

    investment = esign.investment
    contract_content = None
    if esign.document and esign.document.document_metadata:
        contract_content = esign.document.document_metadata.get('content', '')

    return render_template('contract_sign.html',
                           esign=esign,
                           investment=investment,
                           contract_content=contract_content,
                           current_user=user)


@app.route('/contract/sign/<esign_id>', methods=['POST'])
@login_required
def investor_submit_signature(esign_id):
    """Process investor contract signature"""
    user = get_current_user()
    try:
        esign = db.session.get(ESignatureRequest, uuid.UUID(esign_id))
    except (ValueError, TypeError):
        flash('Invalid contract request.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if not esign:
        flash('Contract request not found.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if str(esign.user_id) != str(user.id):
        flash('You are not authorized to sign this contract.', 'danger')
        return redirect(url_for('investor_dashboard'))

    if esign.status not in [ESignatureStatus.SENT, ESignatureStatus.VIEWED]:
        flash('This contract cannot be signed in its current state.', 'warning')
        return redirect(url_for('investor_dashboard'))

    signature_data = request.form.get('signature', '')
    agree_terms = request.form.get('agree_terms') == 'on'

    if not agree_terms:
        flash('You must agree to the terms to sign the contract.', 'warning')
        return redirect(url_for('investor_sign_contract', esign_id=esign_id))

    esign.status = ESignatureStatus.SIGNED
    esign.signed_at = datetime.utcnow()
    esign.esign_metadata = esign.esign_metadata or {}
    esign.esign_metadata['signature_data'] = signature_data
    esign.esign_metadata['signed_by_ip'] = request.remote_addr
    esign.esign_metadata['user_agent'] = request.headers.get('User-Agent', '')

    if esign.document:
        esign.document.is_signed = True
        esign.document.signed_at = datetime.utcnow()

    if esign.investment:
        esign.investment.status = InvestmentStatus.CONTRACT_SIGNED
        esign.investment.contract_signed_at = datetime.utcnow()
        property_title = esign.investment.property.title if esign.investment.property else 'your investment'

        create_notification(
            user_id=user.id,
            title='Contract Signed Successfully',
            message=f'You have successfully signed the investment contract for {property_title}. Proceed to payment to complete your investment.',
            notification_type='contract_signed',
            reference_type='investment',
            reference_id=esign.investment.id
        )

    db.session.commit()
    logger.info(f"Contract signed: esign_id={esign.id}, user_id={user.id}, investment_id={esign.investment_id}")

    flash('Contract signed successfully! You can now proceed with payment.', 'success')

    if esign.investment:
        return redirect(url_for('payment', investment_id=esign.investment.id))
    return redirect(url_for('investor_dashboard'))


def ensure_enum_values():
    """Ensure new role enum values exist in the database"""
    try:
        with db.engine.connect() as conn:
            conn.execute(db.text("ALTER TYPE userrole ADD VALUE IF NOT EXISTS 'COMPLIANCE'"))
            conn.execute(db.text("ALTER TYPE userrole ADD VALUE IF NOT EXISTS 'SPV_MANAGER'"))
            conn.commit()
            logger.info("Role enum values verified/updated")
    except Exception as e:
        logger.debug(f"Enum check completed (may already exist): {e}")


def ensure_property_media_columns():
    """Ensure new columns exist in property_media table for immutability protection"""
    try:
        with db.engine.connect() as conn:
            result = conn.execute(db.text("""
                SELECT column_name FROM information_schema.columns 
                WHERE table_name = 'property_media' AND column_name = 'locked_at'
            """))
            if not result.fetchone():
                conn.execute(db.text("ALTER TABLE property_media ADD COLUMN locked_at TIMESTAMP"))
                logger.info("Added locked_at column to property_media table")

            result = conn.execute(db.text("""
                SELECT column_name FROM information_schema.columns 
                WHERE table_name = 'property_media' AND column_name = 'original_property_id'
            """))
            if not result.fetchone():
                conn.execute(db.text("ALTER TABLE property_media ADD COLUMN original_property_id UUID"))
                logger.info("Added original_property_id column to property_media table")

            conn.execute(db.text("""
                UPDATE property_media 
                SET original_property_id = property_id 
                WHERE original_property_id IS NULL AND property_id IS NOT NULL
            """))

            conn.commit()
            logger.info("Property media columns verified/updated")
    except Exception as e:
        logger.debug(f"Property media column check completed: {e}")


with app.app_context():
    logger.info("Initializing PACT Platform database...")
    db.create_all()
    logger.info("Database tables created")
    ensure_enum_values()
    ensure_property_media_columns()
    init_chart_of_accounts()
    logger.info("Chart of accounts initialized")
    init_fee_config()
    logger.info("Fee configuration initialized")
    init_performance_waterfall()
    logger.info("Performance waterfall initialized")
    create_default_admin()
    logger.info("Default admin user created/verified")
    logger.info("PACT Platform initialization complete")


if __name__ == '__main__':
    logger.info("Starting PACT Platform server on port 5000...")
    app.run(host='0.0.0.0', port=5000, debug=True)
