-- ============================================================
-- Production Service Database Schema (SQLite)
-- Owns: CAR_PRODUCTION, PRODUCTION_SECTION, SECTION_PROGRESS
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- TABLE: PRODUCTION_SECTION
-- Defines the distinct stages in the manufacturing pipeline.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS PRODUCTION_SECTION (
    Section_ID   INTEGER PRIMARY KEY AUTOINCREMENT,
    Section_Name TEXT NOT NULL UNIQUE
);

-- ------------------------------------------------------------
-- TABLE: CAR_PRODUCTION
-- Tracks the overall production status of each vehicle.
-- Note: Order_ID and Variant_ID are logical references to external domains.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS CAR_PRODUCTION (
    Car_ID                INTEGER PRIMARY KEY AUTOINCREMENT,
    Order_ID              INTEGER NOT NULL,
    Variant_ID            INTEGER NOT NULL,
    Production_Start_Date TEXT NOT NULL,
    Status                TEXT NOT NULL CHECK(Status IN ('in_production', 'completed')) DEFAULT 'in_production'
);

-- ------------------------------------------------------------
-- TABLE: SECTION_PROGRESS
-- Logs progression through each manufacturing section.
-- Note: Worker_ID is a logical reference to the user management domain.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS SECTION_PROGRESS (
    Progress_ID        INTEGER PRIMARY KEY AUTOINCREMENT,
    Car_ID             INTEGER NOT NULL,
    Section_ID         INTEGER NOT NULL,
    Worker_ID          INTEGER NOT NULL,
    Completion_Status  TEXT NOT NULL CHECK(Completion_Status IN ('pending', 'completed', 'failed')) DEFAULT 'pending',
    Completion_Date    TEXT NULL,
    CONSTRAINT fk_sp_car FOREIGN KEY (Car_ID) REFERENCES CAR_PRODUCTION(Car_ID) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_sp_section FOREIGN KEY (Section_ID) REFERENCES PRODUCTION_SECTION(Section_ID) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- SEED DATA
-- ============================================================

-- Fixed Production Sections
INSERT OR IGNORE INTO PRODUCTION_SECTION (Section_ID, Section_Name) VALUES
    (1, 'Body Shop'),
    (2, 'Paint Shop'),
    (3, 'Engine Assembly'),
    (4, 'Trim and Chassis'),
    (5, 'Final Assembly'),
    (6, 'Quality Inspection');

-- Sample Car Production Records
INSERT OR IGNORE INTO CAR_PRODUCTION (Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status) VALUES
    (1, 1, 1, '2025-12-05', 'completed'),
    (2, 2, 3, '2026-01-20', 'in_production');

-- Section Progress Records
-- Car 1: Completed all 6 stages
INSERT OR IGNORE INTO SECTION_PROGRESS (Progress_ID, Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date) VALUES
    (1, 1, 1, 4, 'completed', '2025-12-06'),
    (2, 1, 2, 5, 'completed', '2025-12-08'),
    (3, 1, 3, 6, 'completed', '2025-12-10'),
    (4, 1, 4, 4, 'completed', '2025-12-12'),
    (5, 1, 5, 5, 'completed', '2025-12-14'),
    (6, 1, 6, 6, 'completed', '2025-12-15');

-- Car 2: 3 completed stages, 3 pending stages
INSERT OR IGNORE INTO SECTION_PROGRESS (Progress_ID, Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date) VALUES
    (7,  2, 1, 4, 'completed', '2026-01-21'),
    (8,  2, 2, 5, 'completed', '2026-01-23'),
    (9,  2, 3, 6, 'completed', '2026-01-25'),
    (10, 2, 4, 4, 'pending',   NULL),
    (11, 2, 5, 5, 'pending',   NULL),
    (12, 2, 6, 6, 'pending',   NULL);
