-- ============================================================
-- Car Plant Production Management System
-- Database Schema with Sample Data
-- ============================================================

CREATE DATABASE IF NOT EXISTS car_plant_db;
USE car_plant_db;

-- ============================================================
-- TABLE: DEALERSHIP
-- Stores information about car dealerships that are associated
-- with customers and salespersons.
-- ============================================================
CREATE TABLE DEALERSHIP (
    Dealership_ID INT AUTO_INCREMENT PRIMARY KEY,
    Name          VARCHAR(150) NOT NULL,
    Location      VARCHAR(255) NOT NULL,
    Contact       VARCHAR(50)  NOT NULL
);

-- ============================================================
-- TABLE: USER
-- Stores all system users: managers, salespersons, and factory
-- workers. Dealership_ID is nullable because factory workers
-- and managers are not tied to a specific dealership.
-- ============================================================
CREATE TABLE USER (
    User_ID        INT AUTO_INCREMENT PRIMARY KEY,
    Name           VARCHAR(150) NOT NULL,
    Email          VARCHAR(255) NOT NULL UNIQUE,
    Password       VARCHAR(255) NOT NULL,
    Role           ENUM('salesperson', 'factory_worker', 'manager') NOT NULL,
    Dealership_ID  INT NULL,
    CONSTRAINT fk_user_dealership FOREIGN KEY (Dealership_ID)
        REFERENCES DEALERSHIP(Dealership_ID)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: CUSTOMER
-- Stores customer information. Each customer is associated with
-- a dealership through which they make their car purchases.
-- ============================================================
CREATE TABLE CUSTOMER (
    Customer_ID   INT AUTO_INCREMENT PRIMARY KEY,
    Name          VARCHAR(150) NOT NULL,
    Phone         VARCHAR(20)  NOT NULL,
    Email         VARCHAR(255) NOT NULL UNIQUE,
    Address       VARCHAR(255) NOT NULL,
    Dealership_ID INT NOT NULL,
    CONSTRAINT fk_customer_dealership FOREIGN KEY (Dealership_ID)
        REFERENCES DEALERSHIP(Dealership_ID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: MODEL
-- Stores the car models available in the system. Each model
-- can have multiple variants.
-- ============================================================
CREATE TABLE MODEL (
    Model_ID      INT AUTO_INCREMENT PRIMARY KEY,
    Model_Name    VARCHAR(150) NOT NULL,
    Manufacturer  VARCHAR(150) NOT NULL,
    Launch_Year   YEAR         NOT NULL
);

-- ============================================================
-- TABLE: VARIANT
-- Stores specific variants of a car model, including engine
-- type, fuel type, transmission, and cost.
-- ============================================================
CREATE TABLE VARIANT (
    Variant_ID    INT AUTO_INCREMENT PRIMARY KEY,
    Model_ID      INT            NOT NULL,
    Variant_Name  VARCHAR(150)   NOT NULL,
    Engine_Type   VARCHAR(100)   NOT NULL,
    Fuel_Type     VARCHAR(50)    NOT NULL,
    Transmission  VARCHAR(50)    NOT NULL,
    Cost          DECIMAL(12, 2) NOT NULL,
    CONSTRAINT fk_variant_model FOREIGN KEY (Model_ID)
        REFERENCES MODEL(Model_ID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: PART
-- Stores individual parts/components used in car production.
-- ============================================================
CREATE TABLE PART (
    Part_ID     INT AUTO_INCREMENT PRIMARY KEY,
    Part_Name   VARCHAR(150) NOT NULL,
    Description TEXT
);

-- ============================================================
-- TABLE: VARIANT_PART
-- Junction table linking variants to the parts they require,
-- along with the required quantity of each part.
-- ============================================================
CREATE TABLE VARIANT_PART (
    Variant_ID        INT NOT NULL,
    Part_ID           INT NOT NULL,
    Required_Quantity INT NOT NULL DEFAULT 1,
    PRIMARY KEY (Variant_ID, Part_ID),
    CONSTRAINT fk_vp_variant FOREIGN KEY (Variant_ID)
        REFERENCES VARIANT(Variant_ID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_vp_part FOREIGN KEY (Part_ID)
        REFERENCES PART(Part_ID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: ORDER_TABLE
-- Stores customer orders. Each order is placed by a customer
-- for a specific variant and is handled by a salesperson.
-- ============================================================
CREATE TABLE ORDER_TABLE (
    Order_ID       INT AUTO_INCREMENT PRIMARY KEY,
    Customer_ID    INT NOT NULL,
    Variant_ID     INT NOT NULL,
    Salesperson_ID INT NOT NULL,
    Order_Date     DATE NOT NULL,
    Status         ENUM('pending', 'accepted', 'in_production', 'completed', 'delivered') NOT NULL DEFAULT 'pending',
    CONSTRAINT fk_order_customer    FOREIGN KEY (Customer_ID)    REFERENCES CUSTOMER(Customer_ID) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_order_variant     FOREIGN KEY (Variant_ID)     REFERENCES VARIANT(Variant_ID)   ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_order_salesperson FOREIGN KEY (Salesperson_ID) REFERENCES USER(User_ID)         ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: CAR_PRODUCTION
-- Tracks production records for each car being manufactured.
-- Linked to an order and a specific variant.
-- ============================================================
CREATE TABLE CAR_PRODUCTION (
    Car_ID                INT AUTO_INCREMENT PRIMARY KEY,
    Order_ID              INT  NOT NULL,
    Variant_ID            INT  NOT NULL,
    Production_Start_Date DATE NOT NULL,
    Status                ENUM('in_production', 'completed') NOT NULL DEFAULT 'in_production',
    CONSTRAINT fk_cp_order   FOREIGN KEY (Order_ID)   REFERENCES ORDER_TABLE(Order_ID) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_cp_variant FOREIGN KEY (Variant_ID) REFERENCES VARIANT(Variant_ID)   ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: PRODUCTION_SECTION
-- Defines the distinct sections in the factory through which
-- a car passes during production.
-- ============================================================
CREATE TABLE PRODUCTION_SECTION (
    Section_ID   INT AUTO_INCREMENT PRIMARY KEY,
    Section_Name VARCHAR(150) NOT NULL UNIQUE
);

-- Pre-populate fixed production sections
INSERT INTO PRODUCTION_SECTION (Section_Name) VALUES
    ('Body Shop'),
    ('Paint Shop'),
    ('Engine Assembly'),
    ('Trim and Chassis'),
    ('Final Assembly'),
    ('Quality Inspection');

-- ============================================================
-- TABLE: SECTION_PROGRESS
-- Tracks the progress of each car through every production
-- section. Records which worker handled the section and when
-- it was completed.
-- ============================================================
CREATE TABLE SECTION_PROGRESS (
    Progress_ID        INT AUTO_INCREMENT PRIMARY KEY,
    Car_ID             INT  NOT NULL,
    Section_ID         INT  NOT NULL,
    Worker_ID          INT  NOT NULL,
    Completion_Status  ENUM('pending', 'completed', 'failed') NOT NULL DEFAULT 'pending',
    Completion_Date    DATE NULL,
    CONSTRAINT fk_sp_car     FOREIGN KEY (Car_ID)     REFERENCES CAR_PRODUCTION(Car_ID)      ON DELETE CASCADE  ON UPDATE CASCADE,
    CONSTRAINT fk_sp_section FOREIGN KEY (Section_ID) REFERENCES PRODUCTION_SECTION(Section_ID) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_sp_worker  FOREIGN KEY (Worker_ID)  REFERENCES USER(User_ID)               ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: ISSUE_LOG
-- Stores quality control issues raised by workers or managers.
-- ============================================================
CREATE TABLE ISSUE_LOG (
    Issue_ID       INT AUTO_INCREMENT PRIMARY KEY,
    Car_ID         INT NOT NULL,
    Reporter_ID    INT NOT NULL,
    Description    TEXT NOT NULL,
    Status         ENUM('open', 'resolved') NOT NULL DEFAULT 'open',
    Created_At     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    Resolved_At    TIMESTAMP NULL,
    CONSTRAINT fk_il_car FOREIGN KEY (Car_ID) REFERENCES CAR_PRODUCTION(Car_ID) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_il_reporter FOREIGN KEY (Reporter_ID) REFERENCES USER(User_ID) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- TABLE: PRODUCED_CAR
-- Stores the final record of a completed car along with
-- its quality inspection result.
-- ============================================================
CREATE TABLE PRODUCED_CAR (
    Produced_Car_ID  INT AUTO_INCREMENT PRIMARY KEY,
    Car_ID           INT  NOT NULL UNIQUE,
    Completion_Date  DATE NOT NULL,
    Quality_Status   ENUM('passed', 'failed') NOT NULL,
    CONSTRAINT fk_pc_car FOREIGN KEY (Car_ID)
        REFERENCES CAR_PRODUCTION(Car_ID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);


-- ============================================================
-- SAMPLE DATA
-- ============================================================

-- ----------------------------------------
-- Dealerships (2)
-- ----------------------------------------
INSERT INTO DEALERSHIP (Name, Location, Contact) VALUES
    ('AutoPrime Motors', '12 Elm Street, Detroit, MI', '+1-313-555-0101'),
    ('DriveZone Showroom', '88 Market Road, Chicago, IL', '+1-312-555-0202');

-- ----------------------------------------
-- Users: 1 manager, 2 salespersons, 3 factory workers
-- ----------------------------------------
INSERT INTO USER (Name, Email, Password, Role, Dealership_ID) VALUES
    -- Manager (no dealership)
    ('Alice Johnson',  'alice.manager@carplant.com',   'hashed_pw_alice',   'manager',        NULL),
    -- Salespersons (tied to dealerships)
    ('Bob Smith',      'bob.sales@autoprime.com',      'hashed_pw_bob',     'salesperson',    1),
    ('Carol White',    'carol.sales@drivezone.com',    'hashed_pw_carol',   'salesperson',    2),
    -- Factory Workers (no dealership)
    ('David Brown',    'david.worker@carplant.com',    'hashed_pw_david',   'factory_worker', NULL),
    ('Eva Green',      'eva.worker@carplant.com',      'hashed_pw_eva',     'factory_worker', NULL),
    ('Frank Lee',      'frank.worker@carplant.com',    'hashed_pw_frank',   'factory_worker', NULL);

-- ----------------------------------------
-- Customers (3)
-- ----------------------------------------
INSERT INTO CUSTOMER (Name, Phone, Email, Address, Dealership_ID) VALUES
    ('George Harris',  '+1-313-555-1001', 'george.h@email.com', '45 Oak Ave, Detroit, MI',    1),
    ('Hannah Evans',   '+1-312-555-1002', 'hannah.e@email.com', '77 Pine Rd, Chicago, IL',    2),
    ('Ivan Martinez',  '+1-312-555-1003', 'ivan.m@email.com',   '12 Cedar Lane, Chicago, IL', 2);

-- ----------------------------------------
-- Car Models (2)
-- ----------------------------------------
INSERT INTO MODEL (Model_Name, Manufacturer, Launch_Year) VALUES
    ('Apex Cruiser', 'NovaDrive Motors', 2023),
    ('Terrain Pro',  'NovaDrive Motors', 2024);

-- ----------------------------------------
-- Variants (2 per model = 4 total)
-- ----------------------------------------
INSERT INTO VARIANT (Model_ID, Variant_Name, Engine_Type, Fuel_Type, Transmission, Cost) VALUES
    -- Apex Cruiser variants
    (1, 'Apex Cruiser Standard', '2.0L 4-Cylinder', 'Petrol',   'Automatic', 28000.00),
    (1, 'Apex Cruiser Sport',    '2.5L 4-Cylinder', 'Petrol',   'Manual',    34500.00),
    -- Terrain Pro variants
    (2, 'Terrain Pro Base',      '3.0L V6',         'Diesel',   'Automatic', 42000.00),
    (2, 'Terrain Pro Electric',  '150kW Motor',     'Electric', 'Automatic', 55000.00);

-- ----------------------------------------
-- Parts (10 distinct parts)
-- ----------------------------------------
INSERT INTO PART (Part_Name, Description) VALUES
    ('Steel Body Panel',        'Stamped steel panel used for car body frames'),
    ('Windshield Glass',        'Laminated safety glass for front windshield'),
    ('Engine Block',            'Cast iron/aluminium block housing engine cylinders'),
    ('Transmission Gearbox',    'Manual or automatic gearbox assembly'),
    ('Battery Pack',            'High-voltage battery pack for electric variants'),
    ('Exhaust System',          'Full exhaust pipe and muffler assembly'),
    ('Suspension Assembly',     'Front and rear suspension components'),
    ('Dashboard Console',       'Integrated instrument cluster and infotainment unit'),
    ('Seat Assembly',           'Full seat set including frames, foam, and upholstery'),
    ('Alloy Wheel Set',         'Set of 4 alloy wheels with tyres');

-- ----------------------------------------
-- Variant Parts: 5 parts per variant
-- ----------------------------------------
-- Apex Cruiser Standard (Variant 1)
INSERT INTO VARIANT_PART (Variant_ID, Part_ID, Required_Quantity) VALUES
    (1, 1, 8),   -- Steel Body Panel x8
    (1, 2, 1),   -- Windshield Glass x1
    (1, 3, 1),   -- Engine Block x1
    (1, 4, 1),   -- Transmission Gearbox x1
    (1, 7, 4);   -- Suspension Assembly x4

-- Apex Cruiser Sport (Variant 2)
INSERT INTO VARIANT_PART (Variant_ID, Part_ID, Required_Quantity) VALUES
    (2, 1, 8),   -- Steel Body Panel x8
    (2, 2, 1),   -- Windshield Glass x1
    (2, 3, 1),   -- Engine Block x1
    (2, 6, 1),   -- Exhaust System x1
    (2, 10, 1);  -- Alloy Wheel Set x1

-- Terrain Pro Base (Variant 3)
INSERT INTO VARIANT_PART (Variant_ID, Part_ID, Required_Quantity) VALUES
    (3, 1, 10),  -- Steel Body Panel x10
    (3, 3, 1),   -- Engine Block x1
    (3, 4, 1),   -- Transmission Gearbox x1
    (3, 7, 4),   -- Suspension Assembly x4
    (3, 9, 1);   -- Seat Assembly x1

-- Terrain Pro Electric (Variant 4)
INSERT INTO VARIANT_PART (Variant_ID, Part_ID, Required_Quantity) VALUES
    (4, 1, 10),  -- Steel Body Panel x10
    (4, 2, 1),   -- Windshield Glass x1
    (4, 5, 2),   -- Battery Pack x2
    (4, 8, 1),   -- Dashboard Console x1
    (4, 10, 1);  -- Alloy Wheel Set x1

-- ----------------------------------------
-- Orders (3, in different statuses)
-- Salesperson Bob (User_ID=2) serves Dealership 1 customers
-- Salesperson Carol (User_ID=3) serves Dealership 2 customers
-- ----------------------------------------
INSERT INTO ORDER_TABLE (Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status) VALUES
    (1, 1, 2, '2025-12-01', 'delivered'),     -- George → Apex Cruiser Standard, completed journey
    (2, 3, 3, '2026-01-15', 'in_production'), -- Hannah → Terrain Pro Base, currently in production
    (3, 4, 3, '2026-02-20', 'accepted');      -- Ivan → Terrain Pro Electric, accepted, not yet in production

-- ----------------------------------------
-- Car Production (2 cars)
-- ----------------------------------------
INSERT INTO CAR_PRODUCTION (Order_ID, Variant_ID, Production_Start_Date, Status) VALUES
    (1, 1, '2025-12-05', 'completed'),    -- Car for Order 1 (delivered)
    (2, 3, '2026-01-20', 'in_production'); -- Car for Order 2 (in production)

-- ----------------------------------------
-- Section Progress
-- Workers: David (ID=4) → Body Shop, Eva (ID=5) → Paint Shop, Frank (ID=6) → Engine Assembly
-- ----------------------------------------

-- Car 1 (completed): all 6 sections done
INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date) VALUES
    (1, 1, 4, 'completed', '2025-12-06'),  -- Body Shop
    (1, 2, 5, 'completed', '2025-12-08'),  -- Paint Shop
    (1, 3, 6, 'completed', '2025-12-10'),  -- Engine Assembly
    (1, 4, 4, 'completed', '2025-12-12'),  -- Trim and Chassis
    (1, 5, 5, 'completed', '2025-12-14'),  -- Final Assembly
    (1, 6, 6, 'completed', '2025-12-15'); -- Quality Inspection

-- Car 2 (in_production): 3 sections done, 3 pending
INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date) VALUES
    (2, 1, 4, 'completed', '2026-01-21'),  -- Body Shop done
    (2, 2, 5, 'completed', '2026-01-23'),  -- Paint Shop done
    (2, 3, 6, 'completed', '2026-01-25'),  -- Engine Assembly done
    (2, 4, 4, 'pending',   NULL),           -- Trim and Chassis pending
    (2, 5, 5, 'pending',   NULL),           -- Final Assembly pending
    (2, 6, 6, 'pending',   NULL);           -- Quality Inspection pending

-- ----------------------------------------
-- Produced Car (only the completed/delivered car)
-- ----------------------------------------
INSERT INTO PRODUCED_CAR (Car_ID, Completion_Date, Quality_Status) VALUES
    (1, '2025-12-15', 'passed');
