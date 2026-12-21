-- =============================================================
-- FILE: 11_neon_create_tables.sql
-- PROJECT: Nate Data — Small Business Intelligence System
-- PURPOSE: Create all tables in Neon PostgreSQL
--          Adapted from 02_create_tables.sql (MySQL version)
--
-- KEY DIFFERENCES FROM MYSQL VERSION:
--   TINYINT(1)       → SMALLINT  (PostgreSQL has no TINYINT)
--   AUTO_INCREMENT   → SERIAL    (PostgreSQL sequence syntax)
--   VARCHAR(n)       → VARCHAR(n) (identical)
--   DECIMAL(p,s)     → NUMERIC(p,s) (identical behaviour)
--   DEFAULT CURRENT_TIMESTAMP → DEFAULT NOW() (PostgreSQL)
--   INSERT IGNORE    → INSERT ... ON CONFLICT DO NOTHING
--   UNSIGNED         → not supported, removed (irrelevant for IDs)
--
-- HOW TO RUN:
--   Paste into the Neon SQL Editor in your Neon dashboard
--   and click Run, OR connect with psql and \i this file.
-- =============================================================

-- TABLE 1: locations
CREATE TABLE IF NOT EXISTS locations (
    location_id   SERIAL       NOT NULL,
    location_name VARCHAR(100) NOT NULL,
    location_type VARCHAR(20)  NOT NULL DEFAULT 'shop',
    city          VARCHAR(100) NOT NULL DEFAULT 'Dessie',
    is_active     SMALLINT     NOT NULL DEFAULT 1,
    PRIMARY KEY (location_id)
);

-- TABLE 2: categories
CREATE TABLE IF NOT EXISTS categories (
    category_id   SERIAL      NOT NULL,
    category_name VARCHAR(50) NOT NULL,
    is_active     SMALLINT    NOT NULL DEFAULT 1,
    PRIMARY KEY (category_id),
    UNIQUE (category_name)
);

-- TABLE 3: products
CREATE TABLE IF NOT EXISTS products (
    product_id    VARCHAR(10)  NOT NULL,
    product_name  VARCHAR(100) NOT NULL,
    category_id   INT          NOT NULL,
    specification VARCHAR(50)  NULL,
    is_active     SMALLINT     NOT NULL DEFAULT 1,
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (product_id),
    FOREIGN KEY (category_id) REFERENCES categories(category_id)
);

-- TABLE 4: users
CREATE TABLE IF NOT EXISTS users (
    user_id     SERIAL       NOT NULL,
    full_name   VARCHAR(100) NOT NULL,
    role        VARCHAR(20)  NOT NULL DEFAULT 'staff',
    location_id INT          NULL,
    is_active   SMALLINT     NOT NULL DEFAULT 1,
    created_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id),
    FOREIGN KEY (location_id) REFERENCES locations(location_id)
);

-- TABLE 5: inventory_snapshots
CREATE TABLE IF NOT EXISTS inventory_snapshots (
    snapshot_id INT         NOT NULL GENERATED ALWAYS AS IDENTITY,
    product_id  VARCHAR(10) NOT NULL,
    location_id INT         NOT NULL,
    quantity    INT         NOT NULL DEFAULT 0,
    count_date  DATE        NOT NULL,
    notes       VARCHAR(255) NULL,
    created_at  TIMESTAMP   NOT NULL DEFAULT NOW(),
    PRIMARY KEY (snapshot_id),
    UNIQUE (product_id, location_id, count_date),
    FOREIGN KEY (product_id)  REFERENCES products(product_id),
    FOREIGN KEY (location_id) REFERENCES locations(location_id)
);

-- TABLE 6: purchases
CREATE TABLE IF NOT EXISTS purchases (
    purchase_id   SERIAL       NOT NULL,
    location_id   INT          NOT NULL,
    user_id       INT          NOT NULL,
    purchase_date DATE         NOT NULL,
    supplier_name VARCHAR(100) NULL,
    notes         VARCHAR(255) NULL,
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (purchase_id),
    FOREIGN KEY (location_id) REFERENCES locations(location_id),
    FOREIGN KEY (user_id)     REFERENCES users(user_id)
);

-- TABLE 7: purchase_items
CREATE TABLE IF NOT EXISTS purchase_items (
    item_id            SERIAL         NOT NULL,
    purchase_id        INT            NOT NULL,
    product_id         VARCHAR(10)    NOT NULL,
    quantity           INT            NOT NULL,
    purchase_price_etb NUMERIC(10,2)  NOT NULL,
    PRIMARY KEY (item_id),
    UNIQUE (purchase_id, product_id),
    FOREIGN KEY (purchase_id) REFERENCES purchases(purchase_id),
    FOREIGN KEY (product_id)  REFERENCES products(product_id)
);

-- TABLE 8: sales
CREATE TABLE IF NOT EXISTS sales (
    sale_id     SERIAL       NOT NULL,
    location_id INT          NOT NULL,
    user_id     INT          NOT NULL,
    sale_date   DATE         NOT NULL,
    notes       VARCHAR(255) NULL,
    created_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (sale_id),
    FOREIGN KEY (location_id) REFERENCES locations(location_id),
    FOREIGN KEY (user_id)     REFERENCES users(user_id)
);

-- TABLE 9: sale_items
CREATE TABLE IF NOT EXISTS sale_items (
    item_id           SERIAL        NOT NULL,
    sale_id           INT           NOT NULL,
    product_id        VARCHAR(10)   NOT NULL,
    quantity_sold     INT           NOT NULL,
    selling_price_etb NUMERIC(10,2) NOT NULL,
    PRIMARY KEY (item_id),
    FOREIGN KEY (sale_id)    REFERENCES sales(sale_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

-- TABLE 10: inventory_adjustments
CREATE TABLE IF NOT EXISTS inventory_adjustments (
    adjustment_id   SERIAL        NOT NULL,
    product_id      VARCHAR(10)   NOT NULL,
    location_id     INT           NOT NULL,
    user_id         INT           NOT NULL,
    quantity        INT           NOT NULL,
    reason          VARCHAR(50)   NOT NULL,
    notes           VARCHAR(255)  NULL,
    adjustment_date DATE          NOT NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (adjustment_id),
    FOREIGN KEY (product_id)  REFERENCES products(product_id),
    FOREIGN KEY (location_id) REFERENCES locations(location_id),
    FOREIGN KEY (user_id)     REFERENCES users(user_id)
);
