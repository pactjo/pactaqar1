# PACT Investment Platform

## Overview
PACT is a full-stack property investment platform that enables fractional real estate investing through Special Purpose Vehicles (SPVs). The platform handles investor onboarding, KYC verification, property listings, contract management, payment processing, and distribution management.

## Recent Changes (December 2024)

### Admin Panel Enhancements
- **User Navigation**: User detail page tabs now navigate to dedicated pages for KYC, Investments, Payments, Contracts, Documents, and Wallet
- **Investment Navigation**: Investment detail page tabs navigate to dedicated Payments and Contracts pages (Timeline tab removed)
- **Property View Button**: Property admin list now includes View (as investor), Edit, and Investors action buttons
- **E-Signature Requests**: Click-through to dedicated detail page with timeline, actions, and document viewing
- **Delete Functionality**: User and Investment delete with full audit logging to AuditLog table
- **Deleted Items Page**: View all deleted items at /admin/deleted-items with full audit trail

### Investor-Facing Improvements
- **Property Detail**: Shows featured image, gallery images, and downloadable public documents
- **Contract Fees**: Only displays 1.5% acquisition fee (investor-facing), hides developer-side fees

### New Routes
- `/admin/user/<id>/payments` - User payment history
- `/admin/user/<id>/contracts` - User contracts and e-signature requests
- `/admin/esign/<id>` - E-signature request detail page
- `/admin/deleted-items` - Audit trail for deleted records
- `/property/view/<id>` - Direct property view by ID

## Recent Changes (December 2025)

### Property Media Workflow Fixes (Latest - December 16, 2025)
- **PropertyMedia Integrity**: Added SQLAlchemy event listeners for both INSERT and UPDATE to validate/protect property_id
- **Immutability Protection**: Added `locked_at` timestamp and `original_property_id` columns to PropertyMedia for immutability
- **Media Locking on Publish**: Publishing locks media files by setting locked_at timestamp, preventing changes
- **Cross-Property Protection**: original_property_id tracks which property media was originally uploaded for, preventing use across projects
- **Bulk Publish Validation**: action_publish now validates media requirements before publishing each property
- **Direct SQL Updates**: update_model now uses direct SQL to preserve property_id relationships, avoiding ORM cascade issues
- **Enhanced Validation**: validate_property_media_for_publish checks property_id and original_property_id for integrity
- **Form Exclusions**: Added 'creator' to form_excluded_columns to prevent relationship issues
- **Publish Status Only**: Publishing operations only modify status fields (status, published_at), never media relationships
- **Scoped Media Operations**: All media upload/delete endpoints strictly scope operations to the specified property_id
- **Database Migration**: Added ensure_property_media_columns() to automatically add new columns and backfill data

### Dynamic Fee Configuration and Media Immutability (December 20, 2025)
- **Dynamic Fee Display**: Investment and contract pages now pull fee rates from admin-configured FeesConfig table
- **Admin Fee Management**: Fees (platform, management, distribution, acquisition) editable via Admin > Settings > Fees Config
- **User-Uploaded Media Protection**: DELETE endpoint now rejects deletion of media with uploaded_by != NULL or locked_at != NULL
- **Decimal to Float Conversion**: All fee rates converted to float before template rendering to prevent Jinja errors
- **Contract Agreements**: Fully editable via Admin > Settings > Contract Agreements (template_content, sections, covenants)

### Arabic Language Support (December 16, 2025)
- **Language Switcher**: Added globe icon dropdown in navbar for English/Arabic selection
- **RTL Support**: Arabic mode switches to right-to-left text direction
- **Translation System**: Client-side JavaScript translation for common UI elements
- **Persistent Selection**: Language preference saved to localStorage

### Admin Template Updates
- **user_detail.html**: Navigation buttons for Profile, KYC, Investments, Documents, Wallet with proper routing
- **property_detail.html**: View Investors button, Funding, Documents, Settings navigation tabs
- **investment_detail.html**: Functional Confirm/Cancel forms that update status and create ledger entries
- **documents.html**: View, Download, Delete buttons with audit logging
- **master_custom.html**: Info popovers on Accounting section explaining Chart of Accounts and Journal Entries
- **esign_detail.html**: Action buttons (Send, Remind, Confirm Signed, Cancel) with proper form submissions
- **property_detail.html (investor)**: Enhanced image gallery with clickable thumbnails and document rendering with file type icons

### Critical Bug Fixes
- Payment confirmation now triggers SPV activation and share issuance when funding target is reached
- E-signature actions properly update document signed status and investment contract_signed_at
- Properties list page now loads featured images from PropertyMedia table (investor view displays admin-uploaded images)

### Admin Navigation Enhancements
- User detail tabs (KYC, Investments, Documents, Wallet) now navigate to dedicated pages instead of switching tabs
- Investment detail tabs for Payments and Contracts navigate to dedicated pages
- Timeline tab removed from investment detail
- Added Payments and Contracts navigation links to user profile page

### Property Improvements
- Added View button to property admin list (opens investor view)
- Property detail page now displays gallery images and downloadable documents
- Added quick actions column with View, Edit, and Investors buttons

### E-Signature Requests
- E-signature requests now navigate to dedicated detail page with admin actions
- Detail page shows timeline, signer info, and action buttons (send, remind, mark signed)

### Delete Functionality with Audit Logging
- User delete with full audit trail in AuditLog table
- Investment delete/cancel with audit logging
- Deleted items page accessible at /admin/deleted-items
- All delete actions logged with old_values JSONB for compliance

### Contract Fee Disclosures
- Contracts now show only investor-facing fees (1.5% acquisition fee)
- Developer-side fees and commissions hidden from investor contracts

## Architecture

### Tech Stack
- **Backend**: Flask (Python 3.11)
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Admin Interface**: Flask-Admin
- **Frontend**: Bootstrap 5, Jinja2 Templates
- **Payments**: Stripe Integration
- **Authentication**: Session-based with password hashing

### Key Components

#### Models (models.py)
- **User**: Investors and administrators
- **KYC**: Know Your Customer verification data
- **Property**: Investment property listings
- **SPV**: Special Purpose Vehicle for each property
- **Shareholder**: Investor shares in SPVs
- **Investment**: Investment transactions
- **Payment**: Payment records (Stripe integration)
- **Refund**: Refund processing
- **Document**: Contracts, certificates, KYC documents
- **Wallet**: Investor wallet balances
- **WalletTransaction**: Transaction history
- **Distribution**: Revenue distributions
- **Account/JournalEntry/JournalLine**: Double-entry accounting
- **ContractTemplate**: Investment contract templates
- **Page**: Website pages built with GrapesJS
- **FormSubmission**: Form submissions from public pages
- **SiteSettings**: Site-wide configuration (themes, navigation, footer, SEO)

#### Main Application (main.py)
- Flask app configuration
- Route handlers for all pages
- API endpoints for admin operations
- Stripe webhook handlers
- Authentication decorators
- Flask-Admin setup

### Directory Structure
```
├── main.py              # Main Flask application
├── models.py            # SQLAlchemy database models
├── services.py          # Contract/certificate generation services
├── storage_service.py   # Object storage with presigned URLs
├── templates/           # Jinja2 HTML templates
│   ├── base.html        # Base template with navigation and footer
│   ├── index.html       # Homepage with 5-year goals and fee structure
│   ├── about.html       # About Us page (fractional ownership info)
│   ├── terms.html       # Terms and Conditions page
│   ├── privacy.html     # Privacy Policy page
│   ├── risks.html       # Key Risks disclosure page
│   ├── login.html       # Login page
│   ├── register.html    # Registration page
│   ├── kyc_onboarding.html
│   ├── properties.html
│   ├── property_detail.html
│   ├── invest.html
│   ├── contract_review.html
│   ├── payment.html
│   ├── payment_success.html
│   ├── dashboard.html   # Investor dashboard
│   ├── portfolio.html   # Shareholdings and distributions
│   ├── wallet.html      # Wallet balance and transactions
│   ├── documents.html   # Document management
│   ├── public_page.html # Published custom pages
│   └── admin/
│       ├── index.html   # Admin dashboard
│       └── page_editor.html # GrapesJS drag-and-drop page editor
├── static/              # CSS, JS, images
│   └── uploads/         # Uploaded assets for page builder
└── attached_assets/     # Specification documents
```

## User Flows

### Investor Flow
1. Register account
2. Complete KYC verification
3. Browse properties
4. Select investment tickets
5. Review and sign contract
6. Complete payment
7. Receive share certificate (when funded)
8. Receive distributions

### Admin Flow
1. Login as admin
2. Create property listings
3. Upload contract templates
4. Review KYC applications
5. Confirm payments
6. Issue SPV shares
7. Process distributions
8. Export ledger
9. Build and edit website pages with drag-and-drop editor

### Website Builder (Admin)
1. Access Admin Panel > Website Builder (/admin/pages)
2. View all existing pages with search and filter by status/type
3. Create new pages from templates:
   - Blank, Landing, About, Contact, FAQ, Gallery, Pricing, Team
4. Edit homepage directly with "Edit Homepage" button
5. Use GrapesJS visual editor for drag-and-drop page building:
   - Layout blocks: Container, 2-Column, 3-Column, Sections
   - Text blocks: Headings, Paragraphs, Lists, Quotes
   - Button blocks: Primary, Secondary, CTA, Link buttons
   - Navigation: Navbar, Footer, Breadcrumb, Sidebar
   - Sections: Hero, Features, CTA, Testimonials, Gallery, Pricing, Team, FAQ
   - Forms: Contact, Newsletter, Lead Capture, RSVP, Registration, Appointment, Feedback
   - Form fields: Text, Email, Phone, Textarea, Dropdown, Checkbox, Radio, Date, Time, Number, File Upload, Range Slider
   - Integrations: Payment Button, Checkout Form, Donation, PayPal, Calendly, Google Map, Poll
   - Social/Embeds: YouTube, Vimeo, Spotify, SoundCloud, X/Twitter, Instagram, TikTok, Podcast
6. Upload assets via asset manager
7. Auto-save with manual save option
8. Preview and publish/unpublish pages
9. Duplicate and delete pages
10. View form submissions

## API Endpoints

### Property Management
- `POST /api/properties` - Create property
- `POST /api/properties/{id}/publish` - Publish property
- `POST /api/properties/{id}/start-funding` - Start funding

### Investment Management
- `POST /api/investments/{id}/confirm-payment` - Confirm payment
- `POST /api/investments/{id}/refund` - Process refund

### SPV Management
- `POST /api/spv/{id}/issue-shares` - Issue shares

### Distribution Management
- `POST /api/distributions` - Create distribution
- `POST /api/distributions/{id}/process` - Process distribution

### KYC Management
- `POST /api/kyc/{id}/approve` - Approve KYC
- `POST /api/kyc/{id}/reject` - Reject KYC

### Contract & Certificate Management
- `POST /api/contracts/{investment_id}/generate` - Generate investment contract
- `POST /api/contracts/{investment_id}/sign` - Sign contract (API endpoint)
- `POST /api/certificates/{shareholder_id}/generate` - Generate share certificate

### Document Storage
- `POST /api/storage/upload-url` - Get presigned upload URL
- `POST /api/storage/download-url` - Get presigned download URL
- `GET /api/documents/{doc_id}` - Download document

### Website Builder
- `POST /api/pages` - Create new page
- `DELETE /api/pages/{id}` - Delete a page
- `POST /api/pages/{id}/duplicate` - Duplicate a page
- `GET /api/pages/{id}/load` - Load page data for editor
- `POST /api/pages/{id}/save` - Save page from editor
- `POST /api/pages/{id}/publish` - Publish page
- `POST /api/pages/{id}/unpublish` - Unpublish page
- `POST /api/upload-asset` - Upload image/file for pages
- `POST /api/form-submit/{page_id}` - Handle form submissions
- `GET /page/{slug}` - View published page
- `GET /api/site-settings` - Get all site settings
- `POST /api/site-settings` - Save site settings
- `GET /api/site-settings/{key}` - Get specific setting
- `GET /api/all-pages` - List all pages for navigation management

### Accounting
- `POST /api/ledger/export` - Export ledger
- `GET /api/metrics` - Get platform metrics

## Default Credentials
- **Admin Email**: admin@pact.com
- **Admin Password**: admin123456

## Environment Variables
- `DATABASE_URL` - PostgreSQL connection string
- `SESSION_SECRET` - Flask session secret
- `STRIPE_SECRET_KEY` - Stripe API key (optional)
- `STRIPE_WEBHOOK_SECRET` - Stripe webhook secret (optional)

## Running the Application
```bash
python main.py
```
Access at http://localhost:5000

## Development Notes
- All monetary values stored as Decimal for precision
- Double-entry accounting system with journal entries
- Event-sourced design for transaction logging
- Idempotent API endpoints with reference numbers
