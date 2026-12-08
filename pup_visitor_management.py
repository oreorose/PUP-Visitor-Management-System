"""PUP Visitor Management System
Academic desktop prototype built with Python, Tkinter, and SQLite3.
Run: python pup_visitor_management.py
The SQLite database is created beside this source file when first launched.
"""
from __future__ import annotations
 
import csv
import re
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import datetime
from pathlib import Path
 
APP_TITLE = "PUP | Visitor Management System"
DB_PATH = Path(__file__).resolve().with_name("pup_visitor_management.db")
MAROON = "#800000"
DEEP_MAROON = "#570000"
GOLD = "#D4AF37"
PALE_GOLD = "#F5EBCB"
WHITE = "#FFFFFF"
PAPER = "#FAF9F6"
INK = "#292524"
MUTED = "#716B64"
BORDER = "#E7DFD2"
 
PURPOSES = [
    "General Campus Visitor / Guest",
    "Administrative Office Transaction / Transferring Inquiries",
    "Academic Office / Department Transaction",
    "Faculty Consultation",
    "Director’s Office Appointment",
    "Cashier Transaction",
    "Clinic / Dental Consultation",
    "Academic Program Event Participant",
    "Alumni / Former Student",
    "Contractor / Maintenance / Vendor",
    "Official Guest / Institutional Partner",
]
ID_TYPES = ["National ID", "Passport", "Driver's License", "UMID", "PhilHealth ID", "Voter's ID", "Other"]
 
 
def timestamp() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
 
 
def today_string() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")
 
 
class Database:
    """SQLite data-access layer. All user values are passed as SQL parameters."""
    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)
        self.initialize()
 
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 10000")
        return con
 
    def initialize(self):
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS purposes (
                    purpose_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purpose_name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS visitors (
                    visitor_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL CHECK(length(trim(full_name)) >= 2),
                    contact_number TEXT NOT NULL,
                    organization TEXT NOT NULL DEFAULT '',
                    identification_type TEXT NOT NULL,
                    identification_number TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(identification_type, identification_number)
                );
                CREATE TABLE IF NOT EXISTS visits (
                    visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visitor_id INTEGER NOT NULL,
                    purpose_id INTEGER NOT NULL,
                    person_to_visit TEXT NOT NULL DEFAULT '',
                    office_to_visit TEXT NOT NULL,
                    time_in TEXT NOT NULL,
                    time_out TEXT,
                    visit_status TEXT NOT NULL DEFAULT 'INSIDE'
                        CHECK(visit_status IN ('INSIDE','COMPLETED')),
                    remarks TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(visitor_id) REFERENCES visitors(visitor_id) ON DELETE RESTRICT,
                    FOREIGN KEY(purpose_id) REFERENCES purposes(purpose_id) ON DELETE RESTRICT,
                    CHECK((visit_status='INSIDE' AND time_out IS NULL) OR
                          (visit_status='COMPLETED' AND time_out IS NOT NULL))
                );
                CREATE INDEX IF NOT EXISTS idx_visits_time_in ON visits(time_in);
                CREATE INDEX IF NOT EXISTS idx_visits_status ON visits(visit_status);
                CREATE INDEX IF NOT EXISTS idx_visitors_name ON visitors(full_name);
                CREATE INDEX IF NOT EXISTS idx_visits_visitor_status ON visits(visitor_id, visit_status);
            """)
            # Migrate databases created by the earlier classroom prototype.
            visitor_columns = {row[1] for row in con.execute("PRAGMA table_info(visitors)")}
            if "updated_at" not in visitor_columns:
                con.execute("ALTER TABLE visitors ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
                con.execute("UPDATE visitors SET updated_at=created_at WHERE updated_at=''")
            # Enforce unique visitor identity even on databases created by an earlier version.
            duplicates = con.execute("""SELECT 1 FROM visitors GROUP BY identification_type,
                identification_number COLLATE NOCASE HAVING COUNT(*) > 1 LIMIT 1""").fetchone()
            if not duplicates:
                con.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_visitor_identity ON visitors(identification_type, identification_number COLLATE NOCASE)")
            # Seed the required dropdown lookup values. Existing custom rows are retained.
            for purpose in PURPOSES:
                con.execute("INSERT OR IGNORE INTO purposes(purpose_name) VALUES (?)", (purpose,))
 
    @staticmethod
    def _validate_identity(data):
        required = ("name", "contact", "id_type", "id_number")
        if any(not str(data.get(k, "")).strip() for k in required):
            raise ValueError("Complete all required visitor identity fields.")
        if len(data["name"].strip()) < 2:
            raise ValueError("Full name must contain at least two characters.")
        digits = re.sub(r"\D", "", data["contact"])
        if not 7 <= len(digits) <= 15:
            raise ValueError("Contact number must contain 7 to 15 digits.")
        if len(data["id_number"].strip()) < 3:
            raise ValueError("Identification number must contain at least three characters.")
 
    def list_purposes(self, active_only=False):
        with self.connect() as con:
            sql = "SELECT purpose_id,purpose_name,is_active FROM purposes"
            if active_only:
                sql += " WHERE is_active=1"
            return con.execute(sql + " ORDER BY purpose_id").fetchall()
 
    def add_purpose(self, name):
        with self.connect() as con:
            con.execute("INSERT INTO purposes(purpose_name) VALUES(?)", (name.strip(),))
 
    def update_purpose(self, purpose_id, name):
        with self.connect() as con:
            con.execute("UPDATE purposes SET purpose_name=? WHERE purpose_id=?", (name.strip(), purpose_id))
 
    def set_purpose_active(self, purpose_id, active):
        with self.connect() as con:
            cur = con.execute("UPDATE purposes SET is_active=? WHERE purpose_id=?", (int(active), purpose_id))
            if not cur.rowcount:
                raise ValueError("The selected purpose no longer exists.")
 
    def delete_purpose(self, purpose_id):
        with self.connect() as con:
            cur = con.execute("DELETE FROM purposes WHERE purpose_id=?", (purpose_id,))
            if not cur.rowcount:
                raise ValueError("The selected purpose no longer exists.")
 
    def list_visitors(self, search=""):
        sql = "SELECT * FROM visitors WHERE 1=1"
        args = []
        if search.strip():
            term = f"%{search.strip()}%"
            sql += " AND (full_name LIKE ? OR contact_number LIKE ? OR identification_number LIKE ? OR organization LIKE ?)"
            args.extend([term] * 4)
        sql += " ORDER BY full_name COLLATE NOCASE"
        with self.connect() as con:
            return con.execute(sql, args).fetchall()
 
    def create_visitor(self, data):
        self._validate_identity(data)
        with self.connect() as con:
            cur = con.execute("""INSERT INTO visitors(full_name,contact_number,organization,
                identification_type,identification_number,created_at,updated_at) VALUES(?,?,?,?,?,?,?)""",
                (data["name"].strip(), data["contact"].strip(), data.get("organization", "").strip(),
                 data["id_type"].strip(), data["id_number"].strip(), timestamp(), timestamp()))
            return cur.lastrowid
 
    def update_visitor(self, visitor_id, data):
        self._validate_identity(data)
        with self.connect() as con:
            cur = con.execute("""UPDATE visitors SET full_name=?,contact_number=?,organization=?,
                identification_type=?,identification_number=?,updated_at=? WHERE visitor_id=?""",
                (data["name"].strip(), data["contact"].strip(), data.get("organization", "").strip(),
                 data["id_type"].strip(), data["id_number"].strip(), timestamp(), visitor_id))
            if not cur.rowcount:
                raise ValueError("The selected visitor no longer exists.")
 
    def delete_visitor(self, visitor_id):
        with self.connect() as con:
            cur = con.execute("DELETE FROM visitors WHERE visitor_id=?", (visitor_id,))
            if not cur.rowcount:
                raise ValueError("The selected visitor no longer exists.")
 
    def _get_or_create_visitor(self, con, data):
        row = con.execute("""SELECT visitor_id FROM visitors WHERE identification_type=?
            AND identification_number=? COLLATE NOCASE""", (data["id_type"].strip(), data["id_number"].strip())).fetchone()
        if row:
            con.execute("""UPDATE visitors SET full_name=?,contact_number=?,organization=?,updated_at=?
                WHERE visitor_id=?""", (data["name"].strip(), data["contact"].strip(),
                data.get("organization", "").strip(), timestamp(), row["visitor_id"]))
            return row["visitor_id"]
        cur = con.execute("""INSERT INTO visitors(full_name,contact_number,organization,
            identification_type,identification_number,created_at,updated_at) VALUES(?,?,?,?,?,?,?)""",
            (data["name"].strip(), data["contact"].strip(), data.get("organization", "").strip(),
             data["id_type"].strip(), data["id_number"].strip(), timestamp(), timestamp()))
        return cur.lastrowid
 
    def register_visit(self, data):
        self._validate_identity(data)
        if not data.get("purpose_id") or not data.get("office", "").strip():
            raise ValueError("Select a purpose of visit and enter the office or destination.")
        with self.connect() as con:
            visitor_id = self._get_or_create_visitor(con, data)
            active = con.execute("SELECT visit_id FROM visits WHERE visitor_id=? AND visit_status='INSIDE'", (visitor_id,)).fetchone()
            if active:
                raise ValueError(f"This visitor already has an active visit (Visit ID {active['visit_id']}). Record time-out first.")
            cur = con.execute("""INSERT INTO visits(visitor_id,purpose_id,person_to_visit,office_to_visit,
                time_in,visit_status,remarks) VALUES(?,?,?,?,?,'INSIDE',?)""",
                (visitor_id, data["purpose_id"], data.get("person", "").strip(), data["office"].strip(), timestamp(), data.get("remarks", "").strip()))
            return cur.lastrowid
 
    def time_out(self, visit_id):
        with self.connect() as con:
            cur = con.execute("""UPDATE visits SET time_out=?,visit_status='COMPLETED'
                WHERE visit_id=? AND visit_status='INSIDE' AND time_out IS NULL""", (timestamp(), visit_id))
            if cur.rowcount != 1:
                raise ValueError("This visit is no longer active. Refresh the records and try again.")
 
    def list_visits(self, search="", status="All"):
        sql = """SELECT v.visit_id,v.visitor_id,v.purpose_id,p.full_name,p.contact_number,p.organization,
            p.identification_type,p.identification_number,pu.purpose_name,v.person_to_visit,v.office_to_visit,
            v.time_in,v.time_out,v.visit_status,v.remarks FROM visits v
            JOIN visitors p ON p.visitor_id=v.visitor_id JOIN purposes pu ON pu.purpose_id=v.purpose_id WHERE 1=1"""
        args = []
        if status in ("INSIDE", "COMPLETED"):
            sql += " AND v.visit_status=?"; args.append(status)
        if search.strip():
            term = f"%{search.strip()}%"
            sql += " AND (p.full_name LIKE ? OR p.contact_number LIKE ? OR p.identification_number LIKE ? OR v.office_to_visit LIKE ? OR pu.purpose_name LIKE ? OR CAST(v.visit_id AS TEXT) LIKE ?)"
            args.extend([term] * 6)
        sql += " ORDER BY v.visit_id DESC"
        with self.connect() as con:
            return con.execute(sql, args).fetchall()
 
    def update_visit(self, visit_id, data):
        self._validate_identity(data)
        if not data.get("purpose_id") or not data.get("office", "").strip():
            raise ValueError("Select a purpose and enter an office or destination.")
        with self.connect() as con:
            visit = con.execute("SELECT visitor_id FROM visits WHERE visit_id=?", (visit_id,)).fetchone()
            if not visit:
                raise ValueError("The selected visit no longer exists.")
            visitor_id = visit["visitor_id"]
            # Resolve the identity to an existing visitor, or safely change the current visitor identity.
            duplicate = con.execute("""SELECT visitor_id FROM visitors WHERE identification_type=?
                AND identification_number=? COLLATE NOCASE AND visitor_id<>?""",
                (data["id_type"].strip(), data["id_number"].strip(), visitor_id)).fetchone()
            if duplicate:
                other_active = con.execute("SELECT 1 FROM visits WHERE visitor_id=? AND visit_status='INSIDE' AND visit_id<>?", (duplicate["visitor_id"], visit_id)).fetchone()
                if other_active:
                    raise ValueError("The identification number belongs to another visitor with an active visit.")
                visitor_id = duplicate["visitor_id"]
            else:
                con.execute("""UPDATE visitors SET full_name=?,contact_number=?,organization=?,identification_type=?,
                    identification_number=?,updated_at=? WHERE visitor_id=?""",
                    (data["name"].strip(), data["contact"].strip(), data.get("organization", "").strip(),
                     data["id_type"].strip(), data["id_number"].strip(), timestamp(), visitor_id))
            active = con.execute("SELECT 1 FROM visits WHERE visitor_id=? AND visit_status='INSIDE' AND visit_id<>?", (visitor_id, visit_id)).fetchone()
            current = con.execute("SELECT visit_status FROM visits WHERE visit_id=?", (visit_id,)).fetchone()
            if active and current["visit_status"] == "INSIDE":
                raise ValueError("This change would create two active visits for the same visitor.")
            con.execute("""UPDATE visits SET visitor_id=?,purpose_id=?,person_to_visit=?,office_to_visit=?,remarks=?
                WHERE visit_id=?""", (visitor_id, data["purpose_id"], data.get("person", "").strip(), data["office"].strip(), data.get("remarks", "").strip(), visit_id))
 
    def delete_visit(self, visit_id):
        with self.connect() as con:
            cur = con.execute("DELETE FROM visits WHERE visit_id=?", (visit_id,))
            if not cur.rowcount:
                raise ValueError("The selected visit no longer exists.")
 
    def dashboard_stats(self):
        with self.connect() as con:
            total = con.execute("SELECT COUNT(*) FROM visits WHERE substr(time_in,1,10)=?", (today_string(),)).fetchone()[0]
            inside = con.execute("SELECT COUNT(*) FROM visits WHERE visit_status='INSIDE'").fetchone()[0]
            completed = con.execute("SELECT COUNT(*) FROM visits WHERE visit_status='COMPLETED' AND substr(time_in,1,10)=?", (today_string(),)).fetchone()[0]
            unique = con.execute("SELECT COUNT(*) FROM visitors").fetchone()[0]
            return total, inside, completed, unique
 
 
class VisitorManagementApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.title(APP_TITLE)
        self.geometry("1400x850")
        self.minsize(1120, 720)
        self.configure(bg=PAPER)
        self.selected_visit_id = None
        self.selected_visitor_id = None
        self.selected_purpose_id = None
        self.purpose_map = {}
        self._configure_styles()
        self._build_header()
        self._build_notebook()
        self.refresh_all()
 
    def _configure_styles(self):
        s = ttk.Style(self)
        try: s.theme_use("clam")
        except tk.TclError: pass
        s.configure("TFrame", background=PAPER)
        s.configure("TLabel", background=PAPER, foreground=INK, font=("Segoe UI", 10))
        s.configure("Heading.TLabel", background=PAPER, foreground=MAROON, font=("Segoe UI", 17, "bold"))
        s.configure("Muted.TLabel", background=PAPER, foreground=MUTED, font=("Segoe UI", 9))
        s.configure("TButton", font=("Segoe UI", 9, "bold"), padding=(11, 7), background=WHITE, foreground=MAROON)
        s.map("TButton", background=[("active", PALE_GOLD), ("disabled", "#E8E4DD")], foreground=[("disabled", "#999999")])
        s.configure("Primary.TButton", background=MAROON, foreground=WHITE)
        s.map("Primary.TButton", background=[("active", DEEP_MAROON)])
        s.configure("Gold.TButton", background=GOLD, foreground=DEEP_MAROON)
        s.map("Gold.TButton", background=[("active", "#C29A26")])
        s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=30, font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background=MAROON, foreground=WHITE, font=("Segoe UI", 9, "bold"), padding=7)
        s.map("Treeview", background=[("selected", PALE_GOLD)], foreground=[("selected", DEEP_MAROON)])
        s.configure("TNotebook", background=PAPER, borderwidth=0)
        s.configure("TNotebook.Tab", background="#EEE8DE", foreground=MAROON, padding=(15, 10), font=("Segoe UI", 9, "bold"))
        s.map("TNotebook.Tab", background=[("selected", MAROON)], foreground=[("selected", WHITE)])
        s.configure("TEntry", padding=6)
        s.configure("TCombobox", padding=6)
 
    def _build_header(self):
        header = tk.Frame(self, bg=MAROON, height=104, highlightbackground=GOLD, highlightthickness=0)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Frame(header, bg=GOLD, height=5).pack(side="bottom", fill="x")
        tk.Label(header, text="PUP", bg=MAROON, fg=GOLD, font=("Georgia", 30, "bold")).pack(side="left", padx=(28, 20))
        brand = tk.Frame(header, bg=MAROON); brand.pack(side="left", fill="y", pady=17)
        tk.Label(brand, text="VISITOR MANAGEMENT SYSTEM", bg=MAROON, fg=WHITE, font=("Segoe UI", 19, "bold")).pack(anchor="w")
        tk.Label(brand, text="POLYTECHNIC UNIVERSITY OF THE PHILIPPINES  |  CAMPUS ENTRANCE MONITORING", bg=MAROON, fg="#F4E7C5", font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))
        tk.Label(header, text="GUARDHOUSE\nVISITOR CONTROL DESK", bg=MAROON, fg=WHITE, justify="right", font=("Segoe UI", 10, "bold")).pack(side="right", padx=28)
 
    def _build_notebook(self):
        self.nb = ttk.Notebook(self); self.nb.pack(fill="both", expand=True, padx=18, pady=16)
        self.tabs = {}
        for key, title in [("dashboard", "Dashboard"), ("register", "Visitor Registration"), ("visits", "Visit Records"), ("visitors", "Visitor Directory"), ("purposes", "Purpose Lookup")]:
            frame = ttk.Frame(self.nb, padding=17); self.tabs[key] = frame; self.nb.add(frame, text=title)
        self._build_dashboard(); self._build_registration(); self._build_visits(); self._build_visitors(); self._build_purposes()
 
    def _section(self, parent, title, subtitle):
        ttk.Label(parent, text=title, style="Heading.TLabel").pack(anchor="w")
        ttk.Label(parent, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(3, 12))
 
    def _tree(self, parent, columns, specs, height=12):
        frame = ttk.Frame(parent); frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse", height=height)
        for key, heading, width in specs:
            tree.heading(key, text=heading); tree.column(key, width=width, minwidth=65, anchor="w")
        y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        tree.grid(row=0, column=0, sticky="nsew"); y.grid(row=0, column=1, sticky="ns"); x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1); frame.columnconfigure(0, weight=1)
        return tree
 
    def _build_dashboard(self):
        p = self.tabs["dashboard"]
        self._section(p, "Guardhouse Overview", "Current campus visitor activity and daily entrance monitoring.")
        cards = tk.Frame(p, bg=PAPER); cards.pack(fill="x", pady=(5, 17))
        self.stat_vars = []
        for i, label in enumerate(["VISITS TODAY", "CURRENTLY INSIDE", "COMPLETED TODAY", "REGISTERED VISITORS"]):
            card = tk.Frame(cards, bg=WHITE, highlightbackground=BORDER, highlightthickness=1, padx=17, pady=14)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0)); cards.grid_columnconfigure(i, weight=1)
            tk.Frame(card, bg=GOLD, height=3).pack(fill="x", pady=(0, 9))
            tk.Label(card, text=label, bg=WHITE, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            v = tk.StringVar(value="0"); self.stat_vars.append(v)
            tk.Label(card, textvariable=v, bg=WHITE, fg=MAROON, font=("Segoe UI", 25, "bold")).pack(anchor="w", pady=(4, 0))
        bar = ttk.Frame(p); bar.pack(fill="x", pady=(0, 13))
        ttk.Button(bar, text="＋ Register Visitor", style="Primary.TButton", command=lambda: self.nb.select(self.tabs["register"])).pack(side="left")
        ttk.Button(bar, text="Refresh Dashboard", command=self.refresh_all).pack(side="left", padx=8)
        ttk.Label(p, text="VISITORS CURRENTLY INSIDE", foreground=MAROON, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(2, 8))
        self.dashboard_tree = self._tree(p, ("id", "name", "purpose", "office", "timein"), [("id", "Visit ID", 80), ("name", "Visitor Name", 220), ("purpose", "Purpose of Visit", 390), ("office", "Office / Destination", 240), ("timein", "Time-In", 190)], 10)
 
    def _build_registration(self):
        p = self.tabs["register"]
        self._section(p, "Visitor Registration & Time-In", "Enter visitor details. The system records the time-in when registration is confirmed.")
        body = ttk.Frame(p); body.pack(fill="both", expand=True)
        self.reg_vars = {k: tk.StringVar() for k in ["name", "contact", "organization", "id_type", "id_number", "purpose", "person", "office"]}
        self.reg_vars["id_type"].set(ID_TYPES[0])
        fields = [("Visitor Full Name *", "name", 0, 0), ("Contact Number *", "contact", 0, 1), ("Organization / Institution", "organization", 1, 0), ("Identification Type *", "id_type", 1, 1), ("Identification Number *", "id_number", 2, 0), ("Purpose of Visit *", "purpose", 2, 1), ("Person to Visit", "person", 3, 0), ("Office / Destination *", "office", 3, 1)]
        self.reg_widgets = {}
        for label, key, r, c in fields:
            cell = ttk.Frame(body); cell.grid(row=r, column=c, sticky="ew", padx=(0, 16 if c == 0 else 0), pady=9)
            ttk.Label(cell, text=label, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 5))
            if key == "id_type": w = ttk.Combobox(cell, textvariable=self.reg_vars[key], state="readonly", values=ID_TYPES)
            elif key == "purpose": w = ttk.Combobox(cell, textvariable=self.reg_vars[key], state="readonly")
            else: w = ttk.Entry(cell, textvariable=self.reg_vars[key])
            w.pack(fill="x"); self.reg_widgets[key] = w
        body.columnconfigure(0, weight=1); body.columnconfigure(1, weight=1)
        rm = ttk.Frame(body); rm.grid(row=4, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(rm, text="Remarks (optional)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 5))
        self.reg_remarks = tk.Text(rm, height=4, font=("Segoe UI", 10), relief="solid", bd=1, wrap="word", highlightthickness=1, highlightbackground=BORDER)
        self.reg_remarks.pack(fill="x")
        note = tk.Label(body, text="  REQUIRED FIELDS ARE MARKED WITH *     •     TIME-IN IS AUTOMATIC     •     ONE ACTIVE VISIT PER IDENTIFICATION", bg=PALE_GOLD, fg=DEEP_MAROON, anchor="w", padx=10, pady=10, font=("Segoe UI", 9, "bold"))
        note.grid(row=5, column=0, columnspan=2, sticky="ew", pady=10)
        buttons = ttk.Frame(body); buttons.grid(row=6, column=0, columnspan=2, sticky="w", pady=5)
        ttk.Button(buttons, text="Confirm Registration / Time-In", style="Primary.TButton", command=self.register_visit).pack(side="left")
        ttk.Button(buttons, text="Clear Form", command=self.clear_registration).pack(side="left", padx=8)
 
    def _build_visits(self):
        p = self.tabs["visits"]
        self._section(p, "Visit Records", "Search visit transactions, update visit details, record time-out, or delete a transaction.")
        bar = ttk.Frame(p); bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.visit_search = tk.StringVar(); entry = ttk.Entry(bar, textvariable=self.visit_search, width=32); entry.pack(side="left", padx=7); entry.bind("<Return>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Search", command=self.refresh_visits).pack(side="left")
        ttk.Button(bar, text="Clear", command=self.clear_visit_search).pack(side="left", padx=5)
        ttk.Label(bar, text="Status:").pack(side="left", padx=(16, 5))
        self.visit_filter = tk.StringVar(value="All")
        status = ttk.Combobox(bar, textvariable=self.visit_filter, state="readonly", width=13, values=["All", "INSIDE", "COMPLETED"]); status.pack(side="left"); status.bind("<<ComboboxSelected>>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Export CSV", style="Gold.TButton", command=self.export_visits).pack(side="right")
        self.visit_tree = self._tree(p, ("id", "name", "contact", "purpose", "office", "in", "out", "status"), [("id", "ID", 55), ("name", "Visitor Name", 160), ("contact", "Contact", 110), ("purpose", "Purpose of Visit", 300), ("office", "Office / Destination", 165), ("in", "Time-In", 165), ("out", "Time-Out", 165), ("status", "Status", 95)], 13)
        actions = ttk.Frame(p); actions.pack(fill="x", pady=11)
        ttk.Button(actions, text="Record Time-Out", style="Primary.TButton", command=self.record_timeout).pack(side="left")
        ttk.Button(actions, text="Update Selected", command=self.edit_visit).pack(side="left", padx=7)
        ttk.Button(actions, text="Delete Selected", command=self.delete_visit).pack(side="left")
 
    def _build_visitors(self):
        p = self.tabs["visitors"]
        self._section(p, "Visitor Directory", "Manage the visitor master table. Existing visit history is retained when a visitor is updated.")
        bar = ttk.Frame(p); bar.pack(fill="x", pady=(0, 10))
        self.visitor_search = tk.StringVar(); e = ttk.Entry(bar, textvariable=self.visitor_search, width=38); e.pack(side="left", padx=(0, 7)); e.bind("<Return>", lambda _e: self.refresh_visitors())
        ttk.Button(bar, text="Search", command=self.refresh_visitors).pack(side="left")
        ttk.Button(bar, text="Clear", command=lambda: (self.visitor_search.set(""), self.refresh_visitors())).pack(side="left", padx=5)
        self.visitor_tree = self._tree(p, ("id", "name", "contact", "organization", "idtype", "idnumber", "created"), [("id", "Visitor ID", 75), ("name", "Full Name", 190), ("contact", "Contact", 125), ("organization", "Organization", 180), ("idtype", "ID Type", 125), ("idnumber", "ID Number", 150), ("created", "Registered", 165)], 14)
        actions = ttk.Frame(p); actions.pack(fill="x", pady=11)
        ttk.Button(actions, text="Add Visitor", style="Primary.TButton", command=lambda: self.open_visitor_editor()).pack(side="left")
        ttk.Button(actions, text="Update Selected", command=self.edit_visitor).pack(side="left", padx=7)
        ttk.Button(actions, text="Delete Selected", command=self.delete_visitor).pack(side="left")
        ttk.Label(actions, text="Visitors with visit history cannot be deleted (referential integrity).", style="Muted.TLabel").pack(side="right")
 
    def _build_purposes(self):
        p = self.tabs["purposes"]
        self._section(p, "Purpose of Visit Lookup Table", "The registration dropdown reads active purpose options directly from SQLite.")
        bar = ttk.Frame(p); bar.pack(fill="x", pady=(0, 10))
        self.purpose_name = tk.StringVar()
        ttk.Label(bar, text="Purpose name:").pack(side="left")
        ttk.Entry(bar, textvariable=self.purpose_name, width=58).pack(side="left", padx=8)
        ttk.Button(bar, text="Add Purpose", style="Primary.TButton", command=self.add_purpose).pack(side="left")
        self.purpose_tree = self._tree(p, ("id", "name", "status"), [("id", "Purpose ID", 100), ("name", "Purpose Name", 720), ("status", "Availability", 130)], 14)
        actions = ttk.Frame(p); actions.pack(fill="x", pady=11)
        ttk.Button(actions, text="Update Selected", command=self.edit_purpose).pack(side="left")
        ttk.Button(actions, text="Deactivate", command=lambda: self.set_purpose_active(False)).pack(side="left", padx=7)
        ttk.Button(actions, text="Reactivate", command=lambda: self.set_purpose_active(True)).pack(side="left")
        ttk.Button(actions, text="Delete Unused", command=self.delete_purpose).pack(side="left", padx=7)
        ttk.Label(actions, text="A purpose linked to visit history cannot be deleted.", style="Muted.TLabel").pack(side="right")
 
    @staticmethod
    def validate_form(data):
        Database._validate_identity(data)
        if not data.get("purpose_id") or not data.get("office", "").strip():
            raise ValueError("Select a purpose of visit and enter the office or destination.")
        if len(data["office"].strip()) > 120: raise ValueError("Office / destination must not exceed 120 characters.")
        if len(data.get("person", "")) > 120: raise ValueError("Person to visit must not exceed 120 characters.")
 
    def form_data(self, editing=False):
        vars_ = self.edit_vars if editing else self.reg_vars
        pmap = self.edit_purpose_map if editing else self.purpose_map
        data = {"name": vars_["name"].get().strip(), "contact": vars_["contact"].get().strip(), "organization": vars_["organization"].get().strip(),
                "id_type": vars_["id_type"].get().strip(), "id_number": vars_["id_number"].get().strip(), "purpose_id": pmap.get(vars_["purpose"].get()),
                "person": vars_["person"].get().strip(), "office": vars_["office"].get().strip(),
                "remarks": (self.edit_remarks if editing else self.reg_remarks).get("1.0", "end").strip()}
        self.validate_form(data)
        return data
 
    def register_visit(self):
        try:
            data = self.form_data()
            if not messagebox.askyesno("Confirm Registration", f"Register {data['name']} and record time-in now?", parent=self): return
            visit_id = self.db.register_visit(data)
            messagebox.showinfo("Registration Successful", f"Visitor registration completed.\nVisit Reference: {visit_id}\nTime-In: {timestamp()}", parent=self)
            self.clear_registration(); self.refresh_all(); self.nb.select(self.tabs["dashboard"])
        except ValueError as e: messagebox.showwarning("Validation", str(e), parent=self)
        except sqlite3.IntegrityError as e: messagebox.showerror("Data Integrity Error", f"The record conflicts with an existing database entry.\n\n{e}", parent=self)
        except sqlite3.Error as e: messagebox.showerror("Database Error", f"Unable to register visitor.\n\n{e}", parent=self)
 
    def clear_registration(self):
        for k, v in self.reg_vars.items(): v.set(ID_TYPES[0] if k == "id_type" else "")
        self.reg_remarks.delete("1.0", "end")
 
    def refresh_purpose_choices(self):
        rows = self.db.list_purposes(True)
        self.purpose_map = {r["purpose_name"]: r["purpose_id"] for r in rows}
        values = list(self.purpose_map)
        self.reg_widgets["purpose"]["values"] = values
        if self.reg_vars["purpose"].get() not in values: self.reg_vars["purpose"].set("")
 
    def refresh_dashboard(self):
        for var, val in zip(self.stat_vars, self.db.dashboard_stats()): var.set(f"{val:,}")
        for item in self.dashboard_tree.get_children(): self.dashboard_tree.delete(item)
        for r in self.db.list_visits(status="INSIDE"):
            self.dashboard_tree.insert("", "end", values=(r["visit_id"], r["full_name"], r["purpose_name"], r["office_to_visit"], r["time_in"]))
 
    def refresh_visits(self):
        for item in self.visit_tree.get_children(): self.visit_tree.delete(item)
        for r in self.db.list_visits(self.visit_search.get(), self.visit_filter.get()):
            self.visit_tree.insert("", "end", iid=str(r["visit_id"]), values=(r["visit_id"], r["full_name"], r["contact_number"], r["purpose_name"], r["office_to_visit"], r["time_in"], r["time_out"] or "—", r["visit_status"]))
 
    def refresh_visitors(self):
        for item in self.visitor_tree.get_children(): self.visitor_tree.delete(item)
        for r in self.db.list_visitors(self.visitor_search.get()):
            self.visitor_tree.insert("", "end", iid=str(r["visitor_id"]), values=(r["visitor_id"], r["full_name"], r["contact_number"], r["organization"], r["identification_type"], r["identification_number"], r["created_at"]))
 
    def refresh_purposes(self):
        for item in self.purpose_tree.get_children(): self.purpose_tree.delete(item)
        for r in self.db.list_purposes():
            self.purpose_tree.insert("", "end", iid=str(r["purpose_id"]), values=(r["purpose_id"], r["purpose_name"], "Active" if r["is_active"] else "Inactive"))
 
    def refresh_all(self):
        try:
            self.refresh_purpose_choices(); self.refresh_dashboard(); self.refresh_visits(); self.refresh_visitors(); self.refresh_purposes()
        except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=self)
 
    def selected_id(self, tree, label):
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("No Selection", f"Select a {label} first.", parent=self); return None
        return int(sel[0])
 
    def clear_visit_search(self):
        self.visit_search.set(""); self.visit_filter.set("All"); self.refresh_visits()
 
    def selected_visit(self):
        vid = self.selected_id(self.visit_tree, "visit record")
        if vid is None: return None
        return next((r for r in self.db.list_visits() if r["visit_id"] == vid), None)
 
    def record_timeout(self):
        row = self.selected_visit()
        if not row: return
        if row["visit_status"] != "INSIDE":
            messagebox.showinfo("Already Completed", "This visit already has a recorded time-out.", parent=self); return
        if not messagebox.askyesno("Confirm Time-Out", f"Record time-out for {row['full_name']} (Visit #{row['visit_id']})?", parent=self): return
        try:
            self.db.time_out(row["visit_id"]); messagebox.showinfo("Time-Out Recorded", f"Time-out recorded for {row['full_name']}.\n{timestamp()}", parent=self); self.refresh_all()
        except (ValueError, sqlite3.Error) as e: messagebox.showerror("Time-Out Error", str(e), parent=self)
 
    def edit_visit(self):
        row = self.selected_visit()
        if row: self.open_visit_editor(row)
 
    def open_visit_editor(self, row):
        win = tk.Toplevel(self); win.title(f"Update Visit #{row['visit_id']}"); win.geometry("700x700"); win.minsize(620, 620); win.configure(bg=PAPER); win.transient(self); win.grab_set()
        ttk.Label(win, text=f"UPDATE VISIT RECORD  |  #{row['visit_id']}", style="Heading.TLabel").pack(anchor="w", padx=22, pady=(20, 4))
        ttk.Label(win, text="Time-in and time-out audit timestamps cannot be edited from this form.", style="Muted.TLabel").pack(anchor="w", padx=22, pady=(0, 10))
        body = ttk.Frame(win, padding=22); body.pack(fill="both", expand=True)
        self.edit_vars = {"name": tk.StringVar(value=row["full_name"]), "contact": tk.StringVar(value=row["contact_number"]), "organization": tk.StringVar(value=row["organization"]), "id_type": tk.StringVar(value=row["identification_type"]), "id_number": tk.StringVar(value=row["identification_number"]), "purpose": tk.StringVar(value=row["purpose_name"]), "person": tk.StringVar(value=row["person_to_visit"]), "office": tk.StringVar(value=row["office_to_visit"])}
        all_purposes = self.db.list_purposes()
        self.edit_purpose_map = {r["purpose_name"]: r["purpose_id"] for r in all_purposes}
        fields = [("Full Name *", "name"), ("Contact Number *", "contact"), ("Organization", "organization"), ("Identification Type *", "id_type"), ("Identification Number *", "id_number"), ("Purpose of Visit *", "purpose"), ("Person to Visit", "person"), ("Office / Destination *", "office")]
        for i, (label, key) in enumerate(fields):
            r, c = divmod(i, 2); cell = ttk.Frame(body); cell.grid(row=r, column=c, sticky="ew", padx=(0, 12 if c == 0 else 0), pady=8)
            ttk.Label(cell, text=label, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
            if key == "id_type": w = ttk.Combobox(cell, textvariable=self.edit_vars[key], state="readonly", values=ID_TYPES)
            elif key == "purpose": w = ttk.Combobox(cell, textvariable=self.edit_vars[key], state="readonly", values=list(self.edit_purpose_map))
            else: w = ttk.Entry(cell, textvariable=self.edit_vars[key])
            w.pack(fill="x")
        body.columnconfigure(0, weight=1); body.columnconfigure(1, weight=1)
        ttk.Label(body, text="Remarks (optional)", font=("Segoe UI", 9, "bold")).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 4))
        self.edit_remarks = tk.Text(body, height=5, font=("Segoe UI", 10), relief="solid", bd=1); self.edit_remarks.grid(row=5, column=0, columnspan=2, sticky="ew"); self.edit_remarks.insert("1.0", row["remarks"])
        buttons = ttk.Frame(body); buttons.grid(row=6, column=0, columnspan=2, sticky="w", pady=15)
        def save():
            try:
                data = self.form_data(True)
                if messagebox.askyesno("Confirm Update", "Save changes to this visit record?", parent=win):
                    self.db.update_visit(row["visit_id"], data); messagebox.showinfo("Updated", "Visit record updated successfully.", parent=win); win.destroy(); self.refresh_all()
            except ValueError as e: messagebox.showwarning("Validation", str(e), parent=win)
            except sqlite3.IntegrityError as e: messagebox.showerror("Data Integrity Error", f"The visitor identity conflicts with another record.\n\n{e}", parent=win)
            except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=win)
        ttk.Button(buttons, text="Save Changes", style="Primary.TButton", command=save).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="left", padx=8)
 
    def delete_visit(self):
        row = self.selected_visit()
        if not row: return
        if messagebox.askyesno("Confirm Deletion", f"Permanently delete visit #{row['visit_id']} for {row['full_name']}?\nThis cannot be undone.", icon="warning", parent=self):
            try: self.db.delete_visit(row["visit_id"]); messagebox.showinfo("Deleted", "Visit transaction deleted.", parent=self); self.refresh_all()
            except (ValueError, sqlite3.Error) as e: messagebox.showerror("Delete Error", str(e), parent=self)
 
    def export_visits(self):
        rows = self.db.list_visits(self.visit_search.get(), self.visit_filter.get())
        if not rows:
            messagebox.showinfo("No Records", "There are no visit records to export.", parent=self); return
        path = filedialog.asksaveasfilename(parent=self, title="Export Visit Records", defaultextension=".csv", filetypes=[("CSV files", "*.csv")], initialfile=f"PUP_Visitor_Records_{today_string()}.csv")
        if not path: return
        columns = ["visit_id", "full_name", "contact_number", "organization", "identification_type", "identification_number", "purpose_name", "person_to_visit", "office_to_visit", "time_in", "time_out", "visit_status", "remarks"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f); writer.writerow([c.replace("_", " ").title() for c in columns])
                for r in rows: writer.writerow([r[c] for c in columns])
            messagebox.showinfo("Export Complete", f"{len(rows)} record(s) exported successfully.\n{path}", parent=self)
        except OSError as e: messagebox.showerror("Export Error", str(e), parent=self)
 
    def edit_visitor(self):
        vid = self.selected_id(self.visitor_tree, "visitor")
        if vid is None: return
        row = next((r for r in self.db.list_visitors() if r["visitor_id"] == vid), None)
        if row: self.open_visitor_editor(row)
 
    def open_visitor_editor(self, row=None):
        win = tk.Toplevel(self); win.title("Add Visitor" if row is None else f"Update Visitor #{row['visitor_id']}"); win.geometry("560x480"); win.configure(bg=PAPER); win.transient(self); win.grab_set()
        ttk.Label(win, text="VISITOR DETAILS", style="Heading.TLabel").pack(anchor="w", padx=22, pady=(20, 12))
        body = ttk.Frame(win, padding=22); body.pack(fill="both", expand=True)
        defaults = {"name": row["full_name"], "contact": row["contact_number"], "organization": row["organization"], "id_type": row["identification_type"], "id_number": row["identification_number"]} if row else {"name": "", "contact": "", "organization": "", "id_type": ID_TYPES[0], "id_number": ""}
        vars_ = {k: tk.StringVar(value=v) for k, v in defaults.items()}
        for i, (key, label) in enumerate([("name", "Full Name *"), ("contact", "Contact Number *"), ("organization", "Organization"), ("id_type", "Identification Type *"), ("id_number", "Identification Number *")]):
            ttk.Label(body, text=label, font=("Segoe UI", 9, "bold")).grid(row=i, column=0, sticky="w", pady=7)
            w = ttk.Combobox(body, textvariable=vars_[key], values=ID_TYPES, state="readonly") if key == "id_type" else ttk.Entry(body, textvariable=vars_[key])
            w.grid(row=i, column=1, sticky="ew", padx=(12, 0), pady=7)
        body.columnconfigure(1, weight=1)
        def save():
            data = {k: v.get().strip() for k, v in vars_.items()}
            try:
                Database._validate_identity(data)
                if row: self.db.update_visitor(row["visitor_id"], data)
                else: self.db.create_visitor(data)
                messagebox.showinfo("Saved", "Visitor information saved successfully.", parent=win); win.destroy(); self.refresh_visitors()
            except ValueError as e: messagebox.showwarning("Validation", str(e), parent=win)
            except sqlite3.IntegrityError: messagebox.showwarning("Duplicate Visitor", "A visitor with this identification type and number already exists.", parent=win)
            except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=win)
        buttons = ttk.Frame(body); buttons.grid(row=5, column=0, columnspan=2, sticky="w", pady=17)
        ttk.Button(buttons, text="Save Visitor", style="Primary.TButton", command=save).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="left", padx=8)
 
    def delete_visitor(self):
        vid = self.selected_id(self.visitor_tree, "visitor")
        if vid is None: return
        if not messagebox.askyesno("Confirm Deletion", "Delete this visitor profile? Profiles with visit history are protected.", icon="warning", parent=self): return
        try: self.db.delete_visitor(vid); messagebox.showinfo("Deleted", "Visitor profile deleted.", parent=self); self.refresh_visitors()
        except sqlite3.IntegrityError: messagebox.showwarning("Deletion Restricted", "This visitor has visit history and cannot be deleted. This protects historical records.", parent=self)
        except (ValueError, sqlite3.Error) as e: messagebox.showerror("Delete Error", str(e), parent=self)
 
    def selected_purpose(self):
        pid = self.selected_id(self.purpose_tree, "purpose")
        if pid is None: return None
        return next((r for r in self.db.list_purposes() if r["purpose_id"] == pid), None)
 
    def add_purpose(self):
        name = self.purpose_name.get().strip()
        if len(name) < 3: messagebox.showwarning("Validation", "Purpose name must contain at least 3 characters.", parent=self); return
        if len(name) > 120: messagebox.showwarning("Validation", "Purpose name must not exceed 120 characters.", parent=self); return
        try: self.db.add_purpose(name); self.purpose_name.set(""); self.refresh_all(); messagebox.showinfo("Added", "Purpose added to the lookup table.", parent=self)
        except sqlite3.IntegrityError: messagebox.showwarning("Duplicate Purpose", "That purpose already exists.", parent=self)
        except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=self)
 
    def edit_purpose(self):
        row = self.selected_purpose()
        if not row: return
        new_name = simpledialog.askstring("Update Purpose", "Enter the revised purpose name:", initialvalue=row["purpose_name"], parent=self)
        if new_name is None: return
        if len(new_name.strip()) < 3 or len(new_name.strip()) > 120: messagebox.showwarning("Validation", "Purpose name must contain 3 to 120 characters.", parent=self); return
        try: self.db.update_purpose(row["purpose_id"], new_name); self.refresh_all(); messagebox.showinfo("Updated", "Purpose name updated.", parent=self)
        except sqlite3.IntegrityError: messagebox.showwarning("Duplicate Purpose", "That purpose name already exists.", parent=self)
        except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=self)
 
    def set_purpose_active(self, active):
        row = self.selected_purpose()
        if not row: return
        if bool(row["is_active"]) == active: messagebox.showinfo("No Change", "The selected purpose already has that status.", parent=self); return
        verb = "reactivate" if active else "deactivate"
        if not messagebox.askyesno("Confirm", f"Are you sure you want to {verb} '{row['purpose_name']}'?", parent=self): return
        try: self.db.set_purpose_active(row["purpose_id"], active); self.refresh_all(); messagebox.showinfo("Updated", f"Purpose {verb}d successfully.", parent=self)
        except sqlite3.Error as e: messagebox.showerror("Database Error", str(e), parent=self)
 
    def delete_purpose(self):
        row = self.selected_purpose()
        if not row: return
        if not messagebox.askyesno("Confirm Deletion", f"Delete purpose '{row['purpose_name']}'? It can only be deleted if no visit references it.", parent=self): return
        try: self.db.delete_purpose(row["purpose_id"]); self.refresh_all(); messagebox.showinfo("Deleted", "Purpose deleted from lookup table.", parent=self)
        except sqlite3.IntegrityError: messagebox.showwarning("Deletion Restricted", "This purpose is referenced by existing visits. Deactivate it instead.", parent=self)
        except (ValueError, sqlite3.Error) as e: messagebox.showerror("Delete Error", str(e), parent=self)
 
 
if __name__ == "__main__":
    try:
        app = VisitorManagementApp()
        app.mainloop()
    except (sqlite3.Error, tk.TclError) as exc:
        # GUI startup errors are reported clearly when a graphical display is available.
        try: messagebox.showerror("Application Startup Error", f"The application could not start.\n\n{exc}")
        except tk.TclError: print(f"Application startup error: {exc}")
