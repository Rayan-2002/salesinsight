PRAGMA foreign_keys = ON;

BEGIN;

-- ==========================================
-- CUSTOMERS
-- ==========================================

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;


-- ==========================================
-- PRODUCTS
-- ==========================================

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,

    unit_price_cents INTEGER NOT NULL
        CHECK (unit_price_cents >= 0),

    stock_quantity INTEGER NOT NULL DEFAULT 0
        CHECK (stock_quantity >= 0),

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;


-- ==========================================
-- ORDERS
-- ==========================================

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,

    customer_id INTEGER NOT NULL
        REFERENCES customers(customer_id),

    placed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (
            status IN (
                'pending',
                'processing',
                'completed',
                'cancelled'
            )
        ),

    shipping_address TEXT NOT NULL,
    shipping_region TEXT NOT NULL,
    completed_at TEXT,

    -- Ensure consistency between status and completion date
    CHECK (
        (status = 'completed' AND completed_at IS NOT NULL)
        OR
        (status <> 'completed' AND completed_at IS NULL)
    ),

    -- An order cannot be completed before being placed
    CHECK (
        completed_at IS NULL OR completed_at >= placed_at
    )
) STRICT;


-- ==========================================
-- ORDER ITEMS
-- ==========================================

CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,

    order_id INTEGER NOT NULL
        REFERENCES orders(order_id),

    product_id INTEGER NOT NULL
        REFERENCES products(product_id),

    quantity INTEGER NOT NULL DEFAULT 1
        CHECK (quantity > 0),

    unit_price_cents INTEGER NOT NULL
        CHECK (unit_price_cents >= 0),

    -- Automatically calculate the order line total
    line_total_cents INTEGER GENERATED ALWAYS AS (
        quantity * unit_price_cents
    ) STORED
) STRICT;


-- ==========================================
-- PAYMENTS
-- ==========================================

CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,

    order_id INTEGER NOT NULL
        REFERENCES orders(order_id),

    payment_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TEXT,

    kind TEXT NOT NULL
        CHECK (kind IN ('charge', 'refund')),

    amount_cents INTEGER NOT NULL
        CHECK (amount_cents > 0),

    fee_cents INTEGER NOT NULL DEFAULT 0
        CHECK (fee_cents >= 0),

    payment_method TEXT NOT NULL
        CHECK (
            payment_method IN (
                'card',
                'paypal',
                'sepa_transfer'
            )
        ),

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (
            status IN (
                'pending',
                'successful',
                'failed'
            )
        ),

    failure_reason TEXT,

    -- Pending payments have not been processed yet
    CHECK (
        (status = 'pending' AND processed_at IS NULL)
        OR
        (status <> 'pending' AND processed_at IS NOT NULL)
    ),

    -- Processing cannot precede payment initiation
    CHECK (
        processed_at IS NULL OR processed_at >= payment_date
    ),

    -- Only failed payments can have a failure reason
    CHECK (
        failure_reason IS NULL OR status = 'failed'
    )
) STRICT;


-- ==========================================
-- PAYMENT INTEGRITY
-- ==========================================

-- Allow multiple payment attempts and refunds,
-- but only one successful charge per order.

CREATE UNIQUE INDEX one_successful_charge_per_order
ON payments(order_id)
WHERE kind = 'charge'
AND status = 'successful';


COMMIT;