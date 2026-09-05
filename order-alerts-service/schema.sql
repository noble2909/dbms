-- ============================================================
-- Order & Alerts Service Database Schema (SQLite)
-- Owns: ORDER_TABLE, ISSUE_LOG
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- TABLE: ORDER_TABLE
-- Stores customer orders for vehicles.
-- Note: Customer_ID, Variant_ID, and Salesperson_ID are logical references to external domains.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ORDER_TABLE (
    Order_ID       INTEGER PRIMARY KEY AUTOINCREMENT,
    Customer_ID    INTEGER NOT NULL,
    Variant_ID     INTEGER NOT NULL,
    Salesperson_ID INTEGER NOT NULL,
    Order_Date     TEXT NOT NULL,
    Status         TEXT NOT NULL CHECK(Status IN ('pending', 'accepted', 'in_production', 'completed', 'delivered')) DEFAULT 'pending'
);

-- ------------------------------------------------------------
-- TABLE: ISSUE_LOG
-- Stores quality control issues and alerts.
-- Note: Car_ID is a logical reference to the production service; Reporter_ID is a logical reference to the user domain.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ISSUE_LOG (
    Issue_ID       INTEGER PRIMARY KEY AUTOINCREMENT,
    Car_ID         INTEGER NOT NULL,
    Reporter_ID    INTEGER NOT NULL,
    Description    TEXT NOT NULL,
    Status         TEXT NOT NULL CHECK(Status IN ('open', 'resolved')) DEFAULT 'open',
    Created_At     TEXT DEFAULT CURRENT_TIMESTAMP,
    Resolved_At    TEXT NULL
);

-- ============================================================
-- SEED DATA
-- ============================================================

-- Sample Orders
INSERT OR IGNORE INTO ORDER_TABLE (Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status) VALUES
    (1, 1, 1, 2, '2025-12-01', 'delivered'),
    (2, 2, 3, 3, '2026-01-15', 'in_production'),
    (3, 3, 4, 3, '2026-02-20', 'accepted');

-- Sample Issue Logs / Alerts
INSERT OR IGNORE INTO ISSUE_LOG (Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At) VALUES
    (1, 2, 4, 'Minor paint imperfection detected on driver side panel during Body Shop stage.', 'resolved', '2026-01-22 10:30:00', '2026-01-22 14:15:00'),
    (2, 2, 6, 'Awaiting specialized sensor calibration tooling for final assembly.', 'open', '2026-01-26 09:00:00', NULL);
