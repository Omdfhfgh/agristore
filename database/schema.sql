-- AgriStore Relational Database Schema
PRAGMA foreign_keys = ON;

-- Application Settings
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Product Categories (Agricultural Classifications)
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    code TEXT UNIQUE,
    description TEXT
);

-- Brands / Chemical Manufacturers
CREATE TABLE IF NOT EXISTS brands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    origin TEXT,
    agent TEXT
);

-- Units of Measurement
CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    symbol TEXT,
    is_active INTEGER NOT NULL DEFAULT 1
);

-- Products
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    barcode TEXT UNIQUE,
    category_id INTEGER,
    brand_id INTEGER,
    active_ingredient TEXT,       -- المادة الفعالة
    formulation TEXT,             -- نوع المستحضر (EC, WP, SC, SL, GR, etc.)
    package_size TEXT,            -- حجم العبوة (مثال: 1 لتر، 500 مل، 25 كجم)
    base_unit_id INTEGER,
    purchase_price REAL NOT NULL DEFAULT 0.0,
    selling_price REAL NOT NULL DEFAULT 0.0,
    min_stock REAL NOT NULL DEFAULT 10.0,
    has_expiry INTEGER NOT NULL DEFAULT 1,  -- 1 = يتطلب تتبع تاريخ الصلاحية
    safety_notes TEXT,            -- إرشادات التخزين والسلامة وفترة الأمان
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
    FOREIGN KEY (brand_id) REFERENCES brands(id) ON DELETE SET NULL,
    FOREIGN KEY (base_unit_id) REFERENCES units(id) ON DELETE SET NULL
);

-- Packaging Conversions (e.g. 1 Carton = 12 Bottles)
CREATE TABLE IF NOT EXISTS product_units (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    unit_id INTEGER NOT NULL,
    conversion_factor REAL NOT NULL DEFAULT 1.0, -- كمية الوحدة الأساسية في هذه الوحدة
    selling_price REAL NOT NULL DEFAULT 0.0,
    barcode TEXT,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (unit_id) REFERENCES units(id) ON DELETE CASCADE,
    UNIQUE(product_id, unit_id)
);

-- Batches / Lots (التشغيلات وتواريخ الصلاحية)
CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    batch_number TEXT NOT NULL,
    expiry_date DATE,
    quantity_received REAL NOT NULL DEFAULT 0.0,
    quantity_remaining REAL NOT NULL DEFAULT 0.0,
    purchase_cost REAL NOT NULL DEFAULT 0.0,
    supplier_id INTEGER,
    purchase_line_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
);

-- Stock Movements (حركات المخزون التفصيلية)
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    movement_type TEXT NOT NULL, -- 'PURCHASE', 'SALE', 'SALE_RETURN', 'SALE_RETURN_DAMAGED', 'PURCHASE_RETURN', 'EXPIRED_DISPOSAL', 'DAMAGED', 'ADJUSTMENT'
    quantity REAL NOT NULL,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    reference_type TEXT,        -- 'SALES_INVOICE', 'PURCHASE_INVOICE', 'SALES_RETURN', 'MANUAL'
    reference_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    operator TEXT DEFAULT 'مدير النظام',
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL
);

-- Customers (العملاء)
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    name TEXT NOT NULL,
    phone TEXT,
    address TEXT,
    balance REAL NOT NULL DEFAULT 0.0, -- الموجب = مدين (عليه دين للمحل)
    notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Suppliers (الموردون وشركات التوزيع)
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    name TEXT NOT NULL,
    phone TEXT,
    address TEXT,
    company TEXT,
    balance REAL NOT NULL DEFAULT 0.0, -- الموجب = دائن (له مستحقات على المحل)
    notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Sales Invoices (فواتير المبيعات)
CREATE TABLE IF NOT EXISTS sales_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_number TEXT NOT NULL UNIQUE,
    date DATE NOT NULL,
    invoice_time TEXT,
    customer_id INTEGER,
    customer_name TEXT,
    subtotal REAL NOT NULL DEFAULT 0.0,
    discount REAL NOT NULL DEFAULT 0.0,
    discount_type TEXT NOT NULL DEFAULT 'AMOUNT', -- 'AMOUNT' (legacy fixed) or 'PERCENT' (percentage-based)
    discount_percent REAL NOT NULL DEFAULT 0.0,
    total REAL NOT NULL DEFAULT 0.0,
    paid_amount REAL NOT NULL DEFAULT 0.0,
    remaining_amount REAL NOT NULL DEFAULT 0.0,
    credit_applied REAL NOT NULL DEFAULT 0.0, -- الجزء المسدد من رصيد العميل الدائن (ليس نقدية محصلة)
    payment_type TEXT NOT NULL DEFAULT 'نقدي', -- 'نقدي', 'آجل', 'جزئي'
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

-- Sales Invoice Lines (بنود فواتير المبيعات)
CREATE TABLE IF NOT EXISTS sales_invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    unit_name TEXT NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    unit_cost REAL NOT NULL,       -- التكلفة الفعلية عند البيع لحساب الأرباح الدقيقة
    total_price REAL NOT NULL,
    total_cost REAL NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL
);

-- Sales Batch Allocations (تخصيص التشغيلات المباعة لكل بند فاتورة لدعم FEFO والمرتجعات الدقيقة)
CREATE TABLE IF NOT EXISTS sales_batch_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    invoice_line_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    quantity REAL NOT NULL,
    returned_quantity REAL NOT NULL DEFAULT 0.0,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (invoice_line_id) REFERENCES sales_invoice_lines(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL
);

-- Sales Returns (مرتجعات المبيعات)
CREATE TABLE IF NOT EXISTS sales_returns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_number TEXT NOT NULL UNIQUE,
    invoice_id INTEGER,
    invoice_line_id INTEGER,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    customer_id INTEGER,
    unit_name TEXT DEFAULT 'عبوة',
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL DEFAULT 0.0,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    total_refund REAL NOT NULL DEFAULT 0.0,
    total_cost REAL NOT NULL DEFAULT 0.0,
    return_date DATE NOT NULL,
    return_time TEXT NOT NULL,
    reason TEXT,
    condition TEXT NOT NULL DEFAULT 'SELLABLE', -- 'SELLABLE' or 'DAMAGED'
    refund_method TEXT NOT NULL DEFAULT 'نقدي',
    notes TEXT,
    idempotency_key TEXT UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    operator TEXT DEFAULT 'مدير النظام',
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (invoice_line_id) REFERENCES sales_invoice_lines(id) ON DELETE SET NULL,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

-- Purchase Invoices (فواتير المشتريات من الشركات والموردين)
CREATE TABLE IF NOT EXISTS purchase_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_number TEXT NOT NULL,
    supplier_id INTEGER,
    date DATE NOT NULL,
    subtotal REAL NOT NULL DEFAULT 0.0,
    discount REAL NOT NULL DEFAULT 0.0,
    total REAL NOT NULL DEFAULT 0.0,
    paid_amount REAL NOT NULL DEFAULT 0.0,
    remaining_amount REAL NOT NULL DEFAULT 0.0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
);

-- Purchase Invoice Lines (بنود فواتير المشتريات)
CREATE TABLE IF NOT EXISTS purchase_invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    batch_number TEXT,
    expiry_date DATE,
    quantity REAL NOT NULL,
    unit_name TEXT NOT NULL,
    unit_cost REAL NOT NULL,
    total_cost REAL NOT NULL,
    FOREIGN KEY (purchase_id) REFERENCES purchase_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT
);

-- Customer Payments (سندات قبض من العملاء)
CREATE TABLE IF NOT EXISTS customer_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    invoice_id INTEGER,
    amount REAL NOT NULL,
    date DATE NOT NULL,
    payment_method TEXT DEFAULT 'نقدي',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL
);

-- Supplier Payments (سندات صرف للموردين)
CREATE TABLE IF NOT EXISTS supplier_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL,
    purchase_id INTEGER,
    amount REAL NOT NULL,
    date DATE NOT NULL,
    payment_method TEXT DEFAULT 'نقدي',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE RESTRICT,
    FOREIGN KEY (purchase_id) REFERENCES purchase_invoices(id) ON DELETE SET NULL
);

-- Expense Categories (تصنيفات المصروفات العامة والتشغيلية - مستقلة عن تصنيفات المنتجات)
CREATE TABLE IF NOT EXISTS expense_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Shop Expenses (المصروفات العامة والتشغيلية)
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,       -- إيجار، كهرباء، عمالة، نقل، صيانة، أخرى
    title TEXT NOT NULL,
    amount REAL NOT NULL,
    date DATE NOT NULL,
    payment_method TEXT DEFAULT 'نقدي',
    notes TEXT,
    created_by TEXT DEFAULT 'مدير النظام',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- License & Activation Storage
CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    license_key TEXT,
    hardware_id TEXT NOT NULL,
    shop_name TEXT NOT NULL,
    issued_at TIMESTAMP,
    license_type TEXT NOT NULL DEFAULT 'LIFETIME',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    signature TEXT NOT NULL,
    raw_payload TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Stocktaking sessions (جرد المخزون): one row per saved count, with its lines below.
CREATE TABLE IF NOT EXISTS stocktake_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_number TEXT NOT NULL UNIQUE,
    session_date DATE NOT NULL,
    session_time TEXT,
    items_count INTEGER NOT NULL DEFAULT 0,
    diff_items_count INTEGER NOT NULL DEFAULT 0,
    total_surplus_value REAL NOT NULL DEFAULT 0.0,
    total_shortage_value REAL NOT NULL DEFAULT 0.0,
    net_value REAL NOT NULL DEFAULT 0.0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    operator TEXT DEFAULT 'مدير النظام'
);

-- Stocktaking lines (أصناف الجرد): the counted quantity and the resulting difference per item.
CREATE TABLE IF NOT EXISTS stocktake_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    product_id INTEGER,
    product_code TEXT,
    product_name TEXT,
    unit_name TEXT,
    system_quantity REAL NOT NULL DEFAULT 0.0,
    counted_quantity REAL NOT NULL DEFAULT 0.0,
    difference REAL NOT NULL DEFAULT 0.0,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    value REAL NOT NULL DEFAULT 0.0,
    notes TEXT,
    FOREIGN KEY (session_id) REFERENCES stocktake_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
);

-- Create essential performance indexes
CREATE INDEX IF NOT EXISTS idx_products_code ON products(code);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_batches_product ON batches(product_id);
CREATE INDEX IF NOT EXISTS idx_batches_expiry ON batches(expiry_date);
CREATE INDEX IF NOT EXISTS idx_movements_product ON stock_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales_invoices(date);
CREATE INDEX IF NOT EXISTS idx_sales_alloc_invoice ON sales_batch_allocations(invoice_id);
CREATE INDEX IF NOT EXISTS idx_sales_alloc_line ON sales_batch_allocations(invoice_line_id);
CREATE INDEX IF NOT EXISTS idx_sales_returns_invoice ON sales_returns(invoice_id);
CREATE INDEX IF NOT EXISTS idx_sales_returns_product ON sales_returns(product_id);
CREATE INDEX IF NOT EXISTS idx_sales_returns_date ON sales_returns(return_date);
CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchase_invoices(date);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
CREATE INDEX IF NOT EXISTS idx_stocktake_lines_session ON stocktake_lines(session_id);
CREATE INDEX IF NOT EXISTS idx_stocktake_sessions_date ON stocktake_sessions(session_date);
