"""PUP Visitor Management System
Academic desktop prototype built with Python, Tkinter, and SQLite3.
Run: python pup_visitor_management.py
The SQLite database is stored permanently in your Documents folder so records persist across restarts.
"""
from __future__ import annotations
import csv
import re
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from pathlib import Path

APP_TITLE = "PUP | Visitor Management System"

# Store database in a permanent user directory so records are NEVER erased on restart or temp-folder runs
DATA_DIR = Path.home() / "Documents" / "PUP_Visitor_Management"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "pup_visitor_management.db"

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
    "Director's Office Appointment",
    "Cashier Transaction",
    "Clinic / Dental Consultation",
    "Academic Program Event Participant",
    "Alumni / Former Student",
    "Contractor / Maintenance / Vendor",
    "Official Guest / Institutional Partner",
]

ID_TYPES = [
    "National ID",
    "Student ID",
    "Passport",
    "Driver's License",
    "UMID",
    "PhilHealth ID",
    "Voter's ID",
    "Other",
]


def timestamp() -> str:
    return datetime.now().astimezone().strftime("%Y/%m/%d %I:%M %p")


def today_string() -> str:
    return datetime.now().astimezone().strftime("%Y/%m/%d")


class Database:
    """SQLite data-access layer with guaranteed disk persistence."""

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(Path(path).resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 15000")
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA synchronous = FULL")
        return con

    def initialize(self):
        con = self.connect()
        try:
            with con:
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
                        address TEXT NOT NULL DEFAULT '',
                        identification_type TEXT NOT NULL DEFAULT '',
                        identification_number TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS visits (
                        visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        visitor_id INTEGER NOT NULL,
                        purpose_id INTEGER NOT NULL,
                        vehicle_plate TEXT NOT NULL DEFAULT '',
                        office_to_visit TEXT NOT NULL DEFAULT '',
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

                visitor_cols = {row[1] for row in con.execute("PRAGMA table_info(visitors)")}
                if "address" not in visitor_cols:
                    con.execute("ALTER TABLE visitors ADD COLUMN address TEXT NOT NULL DEFAULT ''")
                    if "organization" in visitor_cols:
                        con.execute("UPDATE visitors SET address = organization WHERE address = ''")
                if "updated_at" not in visitor_cols:
                    con.execute("ALTER TABLE visitors ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
                    con.execute("UPDATE visitors SET updated_at = created_at WHERE updated_at = ''")

                visit_cols = {row[1] for row in con.execute("PRAGMA table_info(visits)")}
                if "vehicle_plate" not in visit_cols:
                    con.execute("ALTER TABLE visits ADD COLUMN vehicle_plate TEXT NOT NULL DEFAULT ''")
                    if "person_to_visit" in visit_cols:
                        con.execute("UPDATE visits SET vehicle_plate = person_to_visit WHERE vehicle_plate = ''")
                if "office_to_visit" not in visit_cols:
                    con.execute("ALTER TABLE visits ADD COLUMN office_to_visit TEXT NOT NULL DEFAULT ''")

                for purpose in PURPOSES:
                    con.execute("INSERT OR IGNORE INTO purposes(purpose_name) VALUES (?)", (purpose,))
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()

    @staticmethod
    def _validate_visitor_fields(data):
        name = str(data.get("name", "")).strip()
        contact = str(data.get("contact", "")).strip()
        address = str(data.get("address", "")).strip()
        if not name or not contact or not address:
            raise ValueError("Visitor Full Name, Contact Number, and Address are required.")
        if len(name) < 2:
            raise ValueError("Full name must contain at least two characters.")
        digits = re.sub(r"\D", "", contact)
        if not 7 <= len(digits) <= 15:
            raise ValueError("Contact number must contain 7 to 15 digits.")
        if len(address) < 3:
            raise ValueError("Address must contain at least three characters.")

    def list_purposes(self, active_only=False):
        con = self.connect()
        try:
            sql = "SELECT purpose_id, purpose_name, is_active FROM purposes"
            if active_only:
                sql += " WHERE is_active = 1"
            return con.execute(sql + " ORDER BY purpose_id").fetchall()
        finally:
            con.close()

    def add_purpose(self, name):
        clean = name.strip()
        if not clean:
            raise ValueError("Purpose name cannot be empty.")
        con = self.connect()
        try:
            with con:
                con.execute("INSERT INTO purposes(purpose_name) VALUES(?)", (clean,))
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def update_purpose(self, purpose_id, name):
        clean = name.strip()
        if not clean:
            raise ValueError("Purpose name cannot be empty.")
        con = self.connect()
        try:
            with con:
                cur = con.execute("UPDATE purposes SET purpose_name=? WHERE purpose_id=?", (clean, purpose_id))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def set_purpose_active(self, purpose_id, active):
        con = self.connect()
        try:
            with con:
                cur = con.execute("UPDATE purposes SET is_active=? WHERE purpose_id=?", (int(active), purpose_id))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def delete_purpose(self, purpose_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("DELETE FROM purposes WHERE purpose_id=?", (purpose_id,))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def list_visitors(self, search=""):
        con = self.connect()
        try:
            sql = """
                SELECT visitor_id, full_name, contact_number, address,
                       identification_type, created_at, updated_at
                FROM visitors WHERE 1=1
            """
            args = []
            if search.strip():
                term = f"%{search.strip()}%"
                sql += " AND (full_name LIKE ? OR contact_number LIKE ? OR address LIKE ? OR identification_type LIKE ?)"
                args.extend([term] * 4)
            sql += " ORDER BY full_name COLLATE NOCASE"
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def create_visitor(self, data):
        self._validate_visitor_fields(data)
        con = self.connect()
        try:
            with con:
                now = timestamp()
                cur = con.execute("""
                    INSERT INTO visitors(full_name, contact_number, address, identification_type,
                        identification_number, created_at, updated_at)
                    VALUES(?, ?, ?, ?, '', ?, ?)
                """, (
                    data["name"].strip(),
                    data["contact"].strip(),
                    data["address"].strip(),
                    data.get("id_type", "").strip(),
                    now,
                    now,
                ))
                last_id = cur.lastrowid
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
            return last_id
        finally:
            con.close()

    def update_visitor(self, visitor_id, data):
        self._validate_visitor_fields(data)
        con = self.connect()
        try:
            with con:
                cur = con.execute("""
                    UPDATE visitors
                    SET full_name=?, contact_number=?, address=?, identification_type=?, updated_at=?
                    WHERE visitor_id=?
                """, (
                    data["name"].strip(),
                    data["contact"].strip(),
                    data["address"].strip(),
                    data.get("id_type", "").strip(),
                    timestamp(),
                    visitor_id,
                ))
                if not cur.rowcount:
                    raise ValueError("The selected visitor no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def delete_visitor(self, visitor_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("DELETE FROM visitors WHERE visitor_id=?", (visitor_id,))
                if not cur.rowcount:
                    raise ValueError("The selected visitor no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def _get_or_create_visitor(self, con, data):
        now = timestamp()
        row = con.execute("""
            SELECT visitor_id FROM visitors
            WHERE lower(trim(full_name)) = lower(trim(?))
              AND contact_number = ?
        """, (data["name"].strip(), data["contact"].strip())).fetchone()
        if row:
            con.execute("""
                UPDATE visitors
                SET full_name=?, contact_number=?, address=?, identification_type=?, updated_at=?
                WHERE visitor_id=?
            """, (
                data["name"].strip(),
                data["contact"].strip(),
                data["address"].strip(),
                data.get("id_type", "").strip(),
                now,
                row["visitor_id"],
            ))
            return row["visitor_id"]
        cur = con.execute("""
            INSERT INTO visitors(full_name, contact_number, address, identification_type,
                identification_number, created_at, updated_at)
            VALUES(?, ?, ?, ?, '', ?, ?)
        """, (
            data["name"].strip(),
            data["contact"].strip(),
            data["address"].strip(),
            data.get("id_type", "").strip(),
            now,
            now,
        ))
        return cur.lastrowid

    def register_visit(self, data):
        self._validate_visitor_fields(data)
        if not data.get("purpose_id"):
            raise ValueError("Please select a Purpose of Visit.")
        con = self.connect()
        try:
            with con:
                visitor_id = self._get_or_create_visitor(con, data)
                active = con.execute(
                    "SELECT visit_id FROM visits WHERE visitor_id=? AND visit_status='INSIDE'",
                    (visitor_id,),
                ).fetchone()
                if active:
                    raise ValueError(
                        f"This visitor already has an active visit (Visit ID {active['visit_id']}). Record time-out first."
                    )
                cur = con.execute("""
                    INSERT INTO visits(visitor_id, purpose_id, vehicle_plate, office_to_visit,
                        time_in, visit_status, remarks)
                    VALUES(?, ?, ?, '', ?, 'INSIDE', ?)
                """, (
                    visitor_id,
                    data["purpose_id"],
                    data.get("vehicle_plate", "").strip().upper(),
                    timestamp(),
                    data.get("remarks", "").strip(),
                ))
                visit_id = cur.lastrowid
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
            return visit_id
        finally:
            con.close()

    def time_out(self, visit_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("""
                    UPDATE visits SET time_out=?, visit_status='COMPLETED'
                    WHERE visit_id=? AND visit_status='INSIDE' AND time_out IS NULL
                """, (timestamp(), visit_id))
                if cur.rowcount != 1:
                    raise ValueError("This visit is no longer active. Refresh the records and try again.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def list_visits(self, search="", status="All"):
        con = self.connect()
        try:
            sql = """
                SELECT v.visit_id, v.visitor_id, v.purpose_id,
                       p.full_name, p.contact_number, p.address, p.identification_type,
                       pu.purpose_name, v.vehicle_plate,
                       v.time_in, v.time_out, v.visit_status, v.remarks
                FROM visits v
                JOIN visitors p ON p.visitor_id = v.visitor_id
                JOIN purposes pu ON pu.purpose_id = v.purpose_id
                WHERE 1=1
            """
            args = []
            if status in ("INSIDE", "COMPLETED"):
                sql += " AND v.visit_status=?"
                args.append(status)
            if search.strip():
                term = f"%{search.strip()}%"
                sql += """
                    AND (p.full_name LIKE ? OR p.contact_number LIKE ? OR p.address LIKE ?
                         OR v.vehicle_plate LIKE ? OR pu.purpose_name LIKE ?
                         OR CAST(v.visit_id AS TEXT) LIKE ?)
                """
                args.extend([term] * 6)
            sql += " ORDER BY v.visit_id DESC"
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def update_visit(self, visit_id, data):
        self._validate_visitor_fields(data)
        if not data.get("purpose_id"):
            raise ValueError("Please select a Purpose of Visit.")
        con = self.connect()
        try:
            with con:
                visit = con.execute("SELECT visitor_id FROM visits WHERE visit_id=?", (visit_id,)).fetchone()
                if not visit:
                    raise ValueError("The selected visit no longer exists.")
                visitor_id = visit["visitor_id"]
                con.execute("""
                    UPDATE visitors
                    SET full_name=?, contact_number=?, address=?, identification_type=?, updated_at=?
                    WHERE visitor_id=?
                """, (
                    data["name"].strip(),
                    data["contact"].strip(),
                    data["address"].strip(),
                    data.get("id_type", "").strip(),
                    timestamp(),
                    visitor_id,
                ))
                con.execute("""
                    UPDATE visits
                    SET purpose_id=?, vehicle_plate=?, remarks=?
                    WHERE visit_id=?
                """, (
                    data["purpose_id"],
                    data.get("vehicle_plate", "").strip().upper(),
                    data.get("remarks", "").strip(),
                    visit_id,
                ))
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def delete_visit(self, visit_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("DELETE FROM visits WHERE visit_id=?", (visit_id,))
                if not cur.rowcount:
                    raise ValueError("The selected visit no longer exists.")
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            con.close()

    def dashboard_stats(self):
        con = self.connect()
        try:
            today_slash = today_string()
            total = con.execute(
                "SELECT COUNT(*) FROM visits WHERE substr(time_in,1,10)=?",
                (today_slash,),
            ).fetchone()[0]
            inside = con.execute(
                "SELECT COUNT(*) FROM visits WHERE visit_status='INSIDE'"
            ).fetchone()[0]
            completed = con.execute(
                "SELECT COUNT(*) FROM visits WHERE visit_status='COMPLETED' AND substr(time_in,1,10)=?",
                (today_slash,),
            ).fetchone()[0]
            unique = con.execute("SELECT COUNT(*) FROM visitors").fetchone()[0]
            return total, inside, completed, unique
        finally:
            con.close()

    def flush_to_disk(self):
        """Force all WAL data into the main database file before closing."""
        con = self.connect()
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()


class VisitorEditorDialog(tk.Toplevel):
    def __init__(self, parent, title, initial=None):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=PAPER)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result = None
        initial = initial or {}
        self.vars = {
            "name": tk.StringVar(value=initial.get("full_name", "")),
            "contact": tk.StringVar(value=initial.get("contact_number", "")),
            "address": tk.StringVar(value=initial.get("address", "")),
            "id_type": tk.StringVar(value=initial.get("identification_type") or ID_TYPES[0]),
        }
        container = ttk.Frame(self, padding=16)
        container.pack(fill="both", expand=True)
        fields = [
            ("Visitor Full Name *", "name", "entry"),
            ("Contact Number *", "contact", "entry"),
            ("Address *", "address", "entry"),
            ("Identification Type", "id_type", "combo"),
        ]
        for row_idx, (lbl, key, kind) in enumerate(fields):
            ttk.Label(container, text=lbl, font=("Segoe UI", 9, "bold")).grid(
                row=row_idx, column=0, sticky="w", pady=(0, 8), padx=(0, 10)
            )
            if kind == "combo":
                w = ttk.Combobox(container, textvariable=self.vars[key], state="readonly", values=ID_TYPES, width=32)
            else:
                w = ttk.Entry(container, textvariable=self.vars[key], width=35)
            w.grid(row=row_idx, column=1, sticky="ew", pady=(0, 8))
        btns = ttk.Frame(container)
        btns.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(btns, text="Save", style="Primary.TButton", command=self._on_save).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left")
        self.wait_window(self)

    def _on_save(self):
        data = {k: v.get().strip() for k, v in self.vars.items()}
        try:
            Database._validate_visitor_fields(data)
        except ValueError as exc:
            messagebox.showwarning("Validation Error", str(exc), parent=self)
            return
        self.result = data
        self.destroy()


class VisitEditDialog(tk.Toplevel):
    def __init__(self, parent, row, purpose_options):
        super().__init__(parent)
        self.title(f"Update Visit #{row['visit_id']}")
        self.configure(bg=PAPER)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result = None
        self.purpose_map = {p["purpose_name"]: p["purpose_id"] for p in purpose_options}
        names = list(self.purpose_map.keys())
        current_purpose = row["purpose_name"] if row["purpose_name"] in self.purpose_map else (names[0] if names else "")
        self.vars = {
            "name": tk.StringVar(value=row["full_name"]),
            "contact": tk.StringVar(value=row["contact_number"]),
            "address": tk.StringVar(value=row["address"]),
            "id_type": tk.StringVar(value=row["identification_type"] or ID_TYPES[0]),
            "purpose": tk.StringVar(value=current_purpose),
            "vehicle_plate": tk.StringVar(value=row["vehicle_plate"]),
        }
        container = ttk.Frame(self, padding=16)
        container.pack(fill="both", expand=True)
        rows = [
            ("Visitor Full Name *", "name", "entry", None),
            ("Contact Number *", "contact", "entry", None),
            ("Address *", "address", "entry", None),
            ("Identification Type", "id_type", "combo", ID_TYPES),
            ("Purpose of Visit *", "purpose", "combo", names),
            ("Vehicle Plate Number", "vehicle_plate", "entry", None),
        ]
        for idx, (lbl, key, kind, vals) in enumerate(rows):
            ttk.Label(container, text=lbl, font=("Segoe UI", 9, "bold")).grid(
                row=idx, column=0, sticky="w", pady=(0, 8), padx=(0, 10)
            )
            if kind == "combo":
                w = ttk.Combobox(container, textvariable=self.vars[key], state="readonly", values=vals, width=36)
            else:
                w = ttk.Entry(container, textvariable=self.vars[key], width=39)
            w.grid(row=idx, column=1, sticky="ew", pady=(0, 8))
        ttk.Label(container, text="Remarks", font=("Segoe UI", 9, "bold")).grid(
            row=len(rows), column=0, sticky="nw", pady=(0, 8), padx=(0, 10)
        )
        self.remarks_box = tk.Text(
            container, height=3, width=39, font=("Segoe UI", 9),
            relief="solid", bd=1, wrap="word", highlightthickness=1, highlightbackground=BORDER
        )
        self.remarks_box.insert("1.0", row["remarks"] or "")
        self.remarks_box.grid(row=len(rows), column=1, sticky="ew", pady=(0, 8))
        btns = ttk.Frame(container)
        btns.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="e", pady=(6, 0))
        ttk.Button(btns, text="Save Changes", style="Primary.TButton", command=self._on_save).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left")
        self.wait_window(self)

    def _on_save(self):
        purpose_name = self.vars["purpose"].get()
        purpose_id = self.purpose_map.get(purpose_name)
        data = {
            "name": self.vars["name"].get().strip(),
            "contact": self.vars["contact"].get().strip(),
            "address": self.vars["address"].get().strip(),
            "id_type": self.vars["id_type"].get().strip(),
            "purpose_id": purpose_id,
            "vehicle_plate": self.vars["vehicle_plate"].get().strip().upper(),
            "remarks": self.remarks_box.get("1.0", "end").strip(),
        }
        try:
            Database._validate_visitor_fields(data)
            if not data["purpose_id"]:
                raise ValueError("Please select a Purpose of Visit.")
            if len(data["vehicle_plate"]) > 25:
                raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
        except ValueError as exc:
            messagebox.showwarning("Validation Error", str(exc), parent=self)
            return
        self.result = data
        self.destroy()


class VisitorManagementApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.title(APP_TITLE)
        self.geometry("1200x740")
        self.minsize(1024, 660)
        self.configure(bg=PAPER)
        self.purpose_map = {}
        self.visits_by_id = {}
        self.visitors_by_id = {}
        self.purposes_by_id = {}
        self._configure_styles()
        self._build_header()
        self._build_notebook()
        self.refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        try:
            self.db.flush_to_disk()
        except sqlite3.Error:
            pass
        self.destroy()

    def _configure_styles(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=PAPER)
        s.configure("TLabel", background=PAPER, foreground=INK, font=("Segoe UI", 9))
        s.configure("Heading.TLabel", background=PAPER, foreground=MAROON, font=("Segoe UI", 15, "bold"))
        s.configure("Muted.TLabel", background=PAPER, foreground=MUTED, font=("Segoe UI", 8))
        s.configure("TButton", font=("Segoe UI", 9, "bold"), padding=(10, 5), background=WHITE, foreground=MAROON)
        s.map("TButton", background=[("active", PALE_GOLD), ("disabled", "#E8E4DD")], foreground=[("disabled", "#999999")])
        s.configure("Primary.TButton", background=MAROON, foreground=WHITE)
        s.map("Primary.TButton", background=[("active", DEEP_MAROON)])
        s.configure("Gold.TButton", background=GOLD, foreground=DEEP_MAROON)
        s.map("Gold.TButton", background=[("active", "#C29A26")])
        s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=26, font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background=MAROON, foreground=WHITE, font=("Segoe UI", 9, "bold"), padding=5)
        s.map("Treeview", background=[("selected", PALE_GOLD)], foreground=[("selected", DEEP_MAROON)])
        s.configure("TNotebook", background=PAPER, borderwidth=0)
        s.configure("TNotebook.Tab", background="#EEE8DE", foreground=MAROON, padding=(13, 7), font=("Segoe UI", 9, "bold"))
        s.map("TNotebook.Tab", background=[("selected", MAROON)], foreground=[("selected", WHITE)])
        s.configure("TEntry", padding=4)
        s.configure("TCombobox", padding=4)

    def _build_header(self):
        header = tk.Frame(self, bg=MAROON, height=78)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Frame(header, bg=GOLD, height=4).pack(side="bottom", fill="x")
        tk.Label(header, text="PUP", bg=MAROON, fg=GOLD, font=("Georgia", 24, "bold")).pack(side="left", padx=(20, 14))
        brand = tk.Frame(header, bg=MAROON)
        brand.pack(side="left", fill="y", pady=11)
        tk.Label(brand, text="VISITOR MANAGEMENT SYSTEM", bg=MAROON, fg=WHITE, font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(
            brand,
            text="POLYTECHNIC UNIVERSITY OF THE PHILIPPINES  |  CAMPUS ENTRANCE MONITORING",
            bg=MAROON,
            fg="#F4E7C5",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            header,
            text="GUARDHOUSE\nVISITOR CONTROL DESK",
            bg=MAROON,
            fg=WHITE,
            justify="right",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=20)

    def _build_notebook(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=10)
        self.tabs = {}
        tab_specs = [
            ("dashboard", "Dashboard"),
            ("register", "Visitor Registration"),
            ("visits", "Visit Records"),
            ("visitors", "Visitor Directory"),
            ("purposes", "Purpose Lookup"),
        ]
        for key, title in tab_specs:
            frame = ttk.Frame(self.nb, padding=12)
            self.tabs[key] = frame
            self.nb.add(frame, text=title)
        self._build_dashboard()
        self._build_registration()
        self._build_visits()
        self._build_visitors()
        self._build_purposes()

    def _section(self, parent, title, subtitle):
        ttk.Label(parent, text=title, style="Heading.TLabel").pack(anchor="w")
        ttk.Label(parent, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(1, 8))

    def _tree(self, parent, columns, specs, height=8):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse", height=height)
        for key, heading, width in specs:
            tree.heading(key, text=heading)
            tree.column(key, width=width, minwidth=60, anchor="w")
        y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def _build_dashboard(self):
        p = self.tabs["dashboard"]
        self._section(p, "Guardhouse Overview", f"Database stored safely at: {DB_PATH}")
        cards = tk.Frame(p, bg=PAPER)
        cards.pack(fill="x", pady=(2, 10))
        self.stat_vars = []
        for i, label in enumerate(["VISITS TODAY", "CURRENTLY INSIDE", "COMPLETED TODAY", "REGISTERED VISITORS"]):
            card = tk.Frame(cards, bg=WHITE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=9)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            cards.grid_columnconfigure(i, weight=1)
            tk.Frame(card, bg=GOLD, height=3).pack(fill="x", pady=(0, 5))
            tk.Label(card, text=label, bg=WHITE, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            v = tk.StringVar(value="0")
            self.stat_vars.append(v)
            tk.Label(card, textvariable=v, bg=WHITE, fg=MAROON, font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(2, 0))
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="＋ Register Visitor", style="Primary.TButton", command=lambda: self.nb.select(self.tabs["register"])).pack(side="left")
        ttk.Button(bar, text="Refresh Dashboard", command=self.refresh_all).pack(side="left", padx=6)
        ttk.Label(p, text="VISITORS CURRENTLY INSIDE", foreground=MAROON, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.dashboard_tree = self._tree(
            p,
            ("id", "name", "address", "purpose", "plate", "timein"),
            [
                ("id", "Visit ID", 70),
                ("name", "Visitor Name", 190),
                ("address", "Address", 220),
                ("purpose", "Purpose of Visit", 270),
                ("plate", "Vehicle Plate", 120),
                ("timein", "Time-In", 165),
            ],
            height=8,
        )

    def _build_registration(self):
        p = self.tabs["register"]
        self._section(p, "Visitor Registration & Time-In", "Enter visitor details. Time-in is recorded automatically upon confirmation.")
        body = ttk.Frame(p)
        body.pack(fill="both", expand=True)
        self.reg_vars = {
            k: tk.StringVar()
            for k in ["name", "contact", "address", "id_type", "purpose", "vehicle_plate"]
        }
        self.reg_vars["id_type"].set(ID_TYPES[0])
        fields = [
            ("Visitor Full Name *", "name", 0, 0),
            ("Contact Number *", "contact", 0, 1),
            ("Address *", "address", 1, 0),
            ("Identification Type", "id_type", 1, 1),
            ("Purpose of Visit *", "purpose", 2, 0),
            ("Vehicle Plate Number", "vehicle_plate", 2, 1),
        ]
        self.reg_widgets = {}
        for label, key, r, c in fields:
            cell = ttk.Frame(body)
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 14 if c == 0 else 0), pady=5)
            ttk.Label(cell, text=label, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
            if key == "id_type":
                w = ttk.Combobox(cell, textvariable=self.reg_vars[key], state="readonly", values=ID_TYPES)
            elif key == "purpose":
                w = ttk.Combobox(cell, textvariable=self.reg_vars[key], state="readonly")
            else:
                w = ttk.Entry(cell, textvariable=self.reg_vars[key])
            w.pack(fill="x")
            self.reg_widgets[key] = w
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        rm = ttk.Frame(body)
        rm.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        ttk.Label(rm, text="Remarks (optional)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        self.reg_remarks = tk.Text(
            rm, height=2, font=("Segoe UI", 9),
            relief="solid", bd=1, wrap="word", highlightthickness=1, highlightbackground=BORDER
        )
        self.reg_remarks.pack(fill="x")
        note = tk.Label(
            body,
            text="  REQUIRED FIELDS ARE MARKED WITH *     •     TIME-IN IS AUTOMATIC     •     VEHICLE PLATE IS OPTIONAL",
            bg=PALE_GOLD,
            fg=DEEP_MAROON,
            anchor="w",
            padx=8,
            pady=7,
            font=("Segoe UI", 8, "bold"),
        )
        note.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Button(buttons, text="Confirm Registration / Time-In", style="Primary.TButton", command=self.register_visit).pack(side="left")
        ttk.Button(buttons, text="Clear Form", command=self.clear_registration).pack(side="left", padx=8)

    def _build_visits(self):
        p = self.tabs["visits"]
        self._section(p, "Visit Records", "Search visit transactions, update visit details, record time-out, or delete a transaction.")
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.visit_search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.visit_search, width=28)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Search", command=self.refresh_visits).pack(side="left")
        ttk.Button(bar, text="Clear", command=self.clear_visit_search).pack(side="left", padx=4)
        ttk.Label(bar, text="Status:").pack(side="left", padx=(12, 4))
        self.visit_filter = tk.StringVar(value="All")
        status = ttk.Combobox(bar, textvariable=self.visit_filter, state="readonly", width=12, values=["All", "INSIDE", "COMPLETED"])
        status.pack(side="left")
        status.bind("<<ComboboxSelected>>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Export CSV", style="Gold.TButton", command=self.export_visits).pack(side="right")
        self.visit_tree = self._tree(
            p,
            ("id", "name", "contact", "address", "purpose", "plate", "in", "out", "status"),
            [
                ("id", "ID", 50),
                ("name", "Visitor Name", 150),
                ("contact", "Contact", 105),
                ("address", "Address", 170),
                ("purpose", "Purpose of Visit", 220),
                ("plate", "Plate No.", 95),
                ("in", "Time-In", 145),
                ("out", "Time-Out", 145),
                ("status", "Status", 85),
            ],
            height=9,
        )
        actions = ttk.Frame(p)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Record Time-Out", style="Primary.TButton", command=self.record_timeout).pack(side="left")
        ttk.Button(actions, text="Update Selected", command=self.edit_visit).pack(side="left", padx=6)
        ttk.Button(actions, text="Delete Selected", command=self.delete_visit).pack(side="left")

    def _build_visitors(self):
        p = self.tabs["visitors"]
        self._section(p, "Visitor Directory", "Manage the visitor master table. Existing visit history is retained when a visitor is updated.")
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        self.visitor_search = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.visitor_search, width=34)
        e.pack(side="left", padx=(0, 6))
        e.bind("<Return>", lambda _e: self.refresh_visitors())
        ttk.Button(bar, text="Search", command=self.refresh_visitors).pack(side="left")
        ttk.Button(bar, text="Clear", command=lambda: (self.visitor_search.set(""), self.refresh_visitors())).pack(side="left", padx=4)
        self.visitor_tree = self._tree(
            p,
            ("id", "name", "contact", "address", "idtype", "created"),
            [
                ("id", "Visitor ID", 70),
                ("name", "Full Name", 180),
                ("contact", "Contact", 120),
                ("address", "Address", 240),
                ("idtype", "ID Type", 130),
                ("created", "Registered", 160),
            ],
            height=9,
        )
        actions = ttk.Frame(p)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Add Visitor", style="Primary.TButton", command=self.add_visitor).pack(side="left")
        ttk.Button(actions, text="Update Selected", command=self.edit_visitor).pack(side="left", padx=6)
        ttk.Button(actions, text="Delete Selected", command=self.delete_visitor).pack(side="left")
        ttk.Label(actions, text="Visitors with visit history cannot be deleted.", style="Muted.TLabel").pack(side="right")

    def _build_purposes(self):
        p = self.tabs["purposes"]
        self._section(p, "Purpose of Visit Lookup Table", "The registration dropdown reads active purpose options directly from SQLite.")
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        self.purpose_name = tk.StringVar()
        ttk.Label(bar, text="Purpose name:").pack(side="left")
        pe = ttk.Entry(bar, textvariable=self.purpose_name, width=48)
        pe.pack(side="left", padx=6)
        pe.bind("<Return>", lambda _e: self.add_purpose())
        ttk.Button(bar, text="Add Purpose", style="Primary.TButton", command=self.add_purpose).pack(side="left")
        self.purpose_tree = self._tree(
            p,
            ("id", "name", "status"),
            [
                ("id", "Purpose ID", 90),
                ("name", "Purpose Name", 620),
                ("status", "Availability", 120),
            ],
            height=9,
        )
        actions = ttk.Frame(p)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Update Selected", command=self.edit_purpose).pack(side="left")
        ttk.Button(actions, text="Deactivate", command=lambda: self.set_purpose_active(False)).pack(side="left", padx=6)
        ttk.Button(actions, text="Reactivate", command=lambda: self.set_purpose_active(True)).pack(side="left")
        ttk.Button(actions, text="Delete Unused", command=self.delete_purpose).pack(side="left", padx=6)
        ttk.Label(actions, text="A purpose linked to visit history cannot be deleted.", style="Muted.TLabel").pack(side="right")

    def _get_selected_id(self, tree):
        sel = tree.selection()
        if not sel:
            return None
        vals = tree.item(sel[0], "values")
        return int(vals[0]) if vals else None

    def clear_registration(self):
        self.reg_vars["name"].set("")
        self.reg_vars["contact"].set("")
        self.reg_vars["address"].set("")
        self.reg_vars["id_type"].set(ID_TYPES[0])
        if self.reg_widgets["purpose"]["values"]:
            self.reg_vars["purpose"].set(self.reg_widgets["purpose"]["values"][0])
        else:
            self.reg_vars["purpose"].set("")
        self.reg_vars["vehicle_plate"].set("")
        self.reg_remarks.delete("1.0", "end")

    def register_visit(self):
        purpose_label = self.reg_vars["purpose"].get()
        data = {
            "name": self.reg_vars["name"].get().strip(),
            "contact": self.reg_vars["contact"].get().strip(),
            "address": self.reg_vars["address"].get().strip(),
            "id_type": self.reg_vars["id_type"].get().strip(),
            "purpose_id": self.purpose_map.get(purpose_label),
            "vehicle_plate": self.reg_vars["vehicle_plate"].get().strip().upper(),
            "remarks": self.reg_remarks.get("1.0", "end").strip(),
        }
        try:
            Database._validate_visitor_fields(data)
            if not data["purpose_id"]:
                raise ValueError("Please select a Purpose of Visit.")
            if len(data["vehicle_plate"]) > 25:
                raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
            visit_id = self.db.register_visit(data)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Registration Failed", str(exc))
            return
        messagebox.showinfo("Visit Recorded", f"Visitor checked in successfully (Visit ID #{visit_id}).")
        self.clear_registration()
        self.refresh_all()

    def clear_visit_search(self):
        self.visit_search.set("")
        self.visit_filter.set("All")
        self.refresh_visits()

    def record_timeout(self):
        visit_id = self._get_selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record first.")
            return
        row = self.visits_by_id.get(visit_id)
        if row and row["visit_status"] != "INSIDE":
            messagebox.showinfo("Already Completed", "This visit already has a recorded time-out.")
            return
        try:
            self.db.time_out(visit_id)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Time-Out Failed", str(exc))
            return
        messagebox.showinfo("Time-Out Recorded", f"Time-out recorded for Visit #{visit_id}.")
        self.refresh_all()

    def edit_visit(self):
        visit_id = self._get_selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record to update.")
            return
        row = self.visits_by_id.get(visit_id)
        if not row:
            return
        purposes = self.db.list_purposes(active_only=False)
        dlg = VisitEditDialog(self, row, purposes)
        if dlg.result:
            try:
                self.db.update_visit(visit_id, dlg.result)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Update Failed", str(exc))
                return
            self.refresh_all()

    def delete_visit(self):
        visit_id = self._get_selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record to delete.")
            return
        if not messagebox.askyesno("Confirm Delete", f"Delete Visit #{visit_id}? This cannot be undone."):
            return
        try:
            self.db.delete_visit(visit_id)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Delete Failed", str(exc))
            return
        self.refresh_all()

    def export_visits(self):
        rows = self.db.list_visits(self.visit_search.get(), self.visit_filter.get())
        if not rows:
            messagebox.showinfo("Nothing to Export", "No visit records match the current filter.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"pup_visits_{today_string().replace('/', '-')}.csv",
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Visit ID", "Visitor Name", "Contact Number", "Address",
                "Identification Type", "Purpose of Visit", "Vehicle Plate Number",
                "Time-In", "Time-Out", "Status", "Remarks"
            ])
            for r in rows:
                writer.writerow([
                    r["visit_id"], r["full_name"], r["contact_number"], r["address"],
                    r["identification_type"], r["purpose_name"], r["vehicle_plate"],
                    r["time_in"], r["time_out"] or "", r["visit_status"], r["remarks"]
                ])
        messagebox.showinfo("Export Complete", f"Exported {len(rows)} visit records.")

    def add_visitor(self):
        dlg = VisitorEditorDialog(self, "Add Visitor")
        if dlg.result:
            try:
                self.db.create_visitor(dlg.result)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Add Visitor Failed", str(exc))
                return
            self.refresh_all()

    def edit_visitor(self):
        vid = self._get_selected_id(self.visitor_tree)
        if not vid:
            messagebox.showwarning("No Selection", "Select a visitor to update.")
            return
        row = self.visitors_by_id.get(vid)
        if not row:
            return
        dlg = VisitorEditorDialog(self, f"Update Visitor #{vid}", dict(row))
        if dlg.result:
            try:
                self.db.update_visitor(vid, dlg.result)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Update Failed", str(exc))
                return
            self.refresh_all()

    def delete_visitor(self):
        vid = self._get_selected_id(self.visitor_tree)
        if not vid:
            messagebox.showwarning("No Selection", "Select a visitor to delete.")
            return
        if not messagebox.askyesno("Confirm Delete", f"Delete Visitor #{vid}?"):
            return
        try:
            self.db.delete_visitor(vid)
        except sqlite3.IntegrityError:
            messagebox.showerror("Cannot Delete", "This visitor has existing visit records and cannot be deleted.")
            return
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Delete Failed", str(exc))
            return
        self.refresh_all()

    def add_purpose(self):
        name = self.purpose_name.get().strip()
        try:
            self.db.add_purpose(name)
        except (ValueError, sqlite3.IntegrityError) as exc:
            messagebox.showerror("Add Purpose Failed", str(exc) or "Purpose already exists.")
            return
        self.purpose_name.set("")
        self.refresh_all()

    def edit_purpose(self):
        pid = self._get_selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose to update.")
            return
        row = self.purposes_by_id.get(pid)
        if not row:
            return
        dlg = tk.Toplevel(self)
        dlg.title("Update Purpose")
        dlg.configure(bg=PAPER)
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        var = tk.StringVar(value=row["purpose_name"])
        frm = ttk.Frame(dlg, padding=14)
        frm.pack()
        ttk.Label(frm, text="Purpose Name:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        ent = ttk.Entry(frm, textvariable=var, width=44)
        ent.pack(pady=(0, 10))
        ent.focus_set()

        def save():
            try:
                self.db.update_purpose(pid, var.get())
            except (ValueError, sqlite3.IntegrityError) as exc:
                messagebox.showerror("Update Failed", str(exc) or "Purpose name already exists.", parent=dlg)
                return
            dlg.destroy()
            self.refresh_all()

        ttk.Button(frm, text="Save", style="Primary.TButton", command=save).pack(side="left")
        ttk.Button(frm, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        self.wait_window(dlg)

    def set_purpose_active(self, active: bool):
        pid = self._get_selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose first.")
            return
        try:
            self.db.set_purpose_active(pid, active)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Update Failed", str(exc))
            return
        self.refresh_all()

    def delete_purpose(self):
        pid = self._get_selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose to delete.")
            return
        if not messagebox.askyesno("Confirm Delete", "Delete the selected purpose?"):
            return
        try:
            self.db.delete_purpose(pid)
        except sqlite3.IntegrityError:
            messagebox.showerror("Cannot Delete", "This purpose is linked to visit records and cannot be deleted.")
            return
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Delete Failed", str(exc))
            return
        self.refresh_all()

    def refresh_purposes_dropdown(self):
        active = self.db.list_purposes(active_only=True)
        self.purpose_map = {r["purpose_name"]: r["purpose_id"] for r in active}
        values = list(self.purpose_map.keys())
        cb = self.reg_widgets["purpose"]
        current = self.reg_vars["purpose"].get()
        cb["values"] = values
        if current in values:
            self.reg_vars["purpose"].set(current)
        elif values:
            self.reg_vars["purpose"].set(values[0])
        else:
            self.reg_vars["purpose"].set("")

    def refresh_dashboard(self):
        stats = self.db.dashboard_stats()
        for var, val in zip(self.stat_vars, stats):
            var.set(str(val))
        for item in self.dashboard_tree.get_children():
            self.dashboard_tree.delete(item)
        inside_rows = self.db.list_visits(search="", status="INSIDE")
        for r in inside_rows:
            self.dashboard_tree.insert(
                "",
                "end",
                values=(
                    r["visit_id"],
                    r["full_name"],
                    r["address"],
                    r["purpose_name"],
                    r["vehicle_plate"] or "-",
                    r["time_in"],
                ),
            )

    def refresh_visits(self):
        for item in self.visit_tree.get_children():
            self.visit_tree.delete(item)
        self.visits_by_id.clear()
        rows = self.db.list_visits(self.visit_search.get(), self.visit_filter.get())
        for r in rows:
            self.visits_by_id[r["visit_id"]] = r
            self.visit_tree.insert(
                "",
                "end",
                values=(
                    r["visit_id"],
                    r["full_name"],
                    r["contact_number"],
                    r["address"],
                    r["purpose_name"],
                    r["vehicle_plate"] or "-",
                    r["time_in"],
                    r["time_out"] or "-",
                    r["visit_status"],
                ),
            )

    def refresh_visitors(self):
        for item in self.visitor_tree.get_children():
            self.visitor_tree.delete(item)
        self.visitors_by_id.clear()
        rows = self.db.list_visitors(self.visitor_search.get())
        for r in rows:
            self.visitors_by_id[r["visitor_id"]] = r
            self.visitor_tree.insert(
                "",
                "end",
                values=(
                    r["visitor_id"],
                    r["full_name"],
                    r["contact_number"],
                    r["address"],
                    r["identification_type"] or "-",
                    r["created_at"],
                ),
            )

    def refresh_purposes_tab(self):
        for item in self.purpose_tree.get_children():
            self.purpose_tree.delete(item)
        self.purposes_by_id.clear()
        rows = self.db.list_purposes(active_only=False)
        for r in rows:
            self.purposes_by_id[r["purpose_id"]] = r
            self.purpose_tree.insert(
                "",
                "end",
                values=(
                    r["purpose_id"],
                    r["purpose_name"],
                    "Active" if r["is_active"] else "Inactive",
                ),
            )

    def refresh_all(self):
        self.refresh_purposes_dropdown()
        self.refresh_dashboard()
        self.refresh_visits()
        self.refresh_visitors()
        self.refresh_purposes_tab()


if __name__ == "__main__":
    app = VisitorManagementApp()
    app.mainloop()

