POLYTECHNIC UNIVERSITY OF THE PHILIPPINES
VISITOR MANAGEMENT SYSTEM
Academic Final Project | Python + Tkinter + SQLite3

1. PROJECT CONTENTS
- pup_visitor_management.py : Complete Python desktop GUI application.
- pup_visitor_management.db : SQLite database initialized with the 11 required purposes and persisted automatically on disk.
- test_pup_system.py : Automated database tests for the main workflows, persistence, and legacy-schema migration.

2. SYSTEM REQUIREMENTS
- Python 3.9 or newer recommended.
- Tkinter (normally included with standard Python installations).
- sqlite3 (included in Python standard library).
- No third-party Python packages are required.

3. HOW TO RUN
1) Extract all project files into a permanent folder (avoid running directly inside a ZIP or temporary folder).
2) Open Command Prompt / Terminal in that folder.
3) Run: python pup_visitor_management.py
4) The application opens in a desktop window sized to fit standard screens.
5) Keep pup_visitor_management.db in the same folder as the Python file. If it is missing, a new database and the required lookup entries are created automatically, and all records persist across application closes and laptop restarts.

4. MAIN FEATURES
- PUP-inspired formal maroon, gold, and white interface.
- Dashboard: visits today, currently inside (active visits), completed today, and registered visitor totals, with automatic reload on startup.
- Visitor registration and automatic time-in recording.
- Mandatory fields (*): Visitor Full Name, Contact Number, Address, and Purpose of Visit.
- Optional fields: Identification Type (including Student ID), Vehicle Plate Number, and Remarks.
- Exact 11-option Purpose of Visit dropdown populated from the SQLite lookup table.
- Visit record search and status filtering (All, INSIDE, COMPLETED).
- Time-out recording with confirmation and active-visit checks.
- Visit transaction CRUD: create, read, update, and delete.
- Visitor directory CRUD: create, read, update, and delete where referential integrity permits.
- Purpose lookup maintenance: create, read, update, deactivate/reactivate, and delete only when unused.
- CSV export of the currently filtered visit records.
- Required-field checks, contact-number validation, duplicate active-visit prevention, foreign keys, unique constraints, check constraints, indexes, parameterized SQL, and database error handling.
- Automatic migration for the earlier prototype database schema.

5. SQLITE DATABASE DESIGN
Table: visitors
- visitor_id (Primary Key)
- full_name, contact_number, address
- identification_type, identification_number
- created_at, updated_at

Table: visits
- visit_id (Primary Key)
- visitor_id (Foreign Key -> visitors.visitor_id)
- purpose_id (Foreign Key -> purposes.purpose_id)
- vehicle_plate, office_to_visit
- time_in, time_out, visit_status, remarks

Table: purposes (lookup table)
- purpose_id (Primary Key)
- purpose_name (unique)
- is_active
- created_at

Relationship: One visitor can have multiple visit transactions. Each visit references one purpose. Foreign-key restrictions prevent deleting a visitor or purpose while historical visit rows still reference it.

6. REQUIRED PURPOSES
The following entries are seeded in the lookup table in the order specified for the project:
1. General Campus Visitor / Guest
2. Administrative Office Transaction / Transferring Inquiries
3. Academic Office / Department Transaction
4. Faculty Consultation
5. Director’s Office Appointment
6. Cashier Transaction
7. Clinic / Dental Consultation
8. Academic Program Event Participant
9. Alumni / Former Student
10. Contractor / Maintenance / Vendor
11. Official Guest / Institutional Partner

7. RUN AUTOMATED DATABASE TESTS
Run from the extracted project folder:
python test_pup_system.py
The test script checks lookup seeding, Student ID availability, registration with and without a vehicle plate, duplicate active visit prevention, time-out, repeat visits, updates, visitor CRUD and referential integrity, purpose CRUD, visit deletion, database persistence across re-opening, and migration from the earlier database schema.

8. IMPORTANT PROJECT LIMITATIONS
- This is an academic prototype, not an officially deployed PUP security system.
- It does not authenticate government or student IDs or connect to PUP student/personnel records.
- The application uses the local computer's date and time. The guardhouse computer clock should be maintained accurately.
- The prototype does not include user login, role permissions, encryption, or centralized multi-terminal synchronization. These are necessary considerations before real institutional deployment.
- Visitor information is personal data. Use synthetic/sample records for classroom demonstrations unless the institution has authorized the processing and appropriate privacy controls are in place.
- Back up the SQLite database regularly. Deleting a visit transaction is permanent.
