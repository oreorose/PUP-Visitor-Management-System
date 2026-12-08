import importlib.util, tempfile, sqlite3
from pathlib import Path
spec=importlib.util.spec_from_file_location('pup',Path(__file__).with_name('pup_visitor_management.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as td:
    db=m.Database(Path(td)/'test.db')
    assert len(db.list_purposes(True)) == 11
    assert [r['purpose_name'] for r in db.list_purposes(True)] == m.PURPOSES
    data={'name':'Juan Dela Cruz','contact':'09171234567','organization':'PUP Guest','id_type':'National ID','id_number':'TEST-0001','purpose_id':db.list_purposes(True)[0]['purpose_id'],'person':'Office Staff','office':'Registrar','remarks':'Test visit'}
    vid=db.register_visit(data)
    assert db.dashboard_stats()[1] == 1
    try: db.register_visit(data); raise AssertionError('duplicate active visit accepted')
    except ValueError: pass
    row=db.list_visits()[0]
    db.time_out(vid)
    assert db.list_visits()[0]['visit_status']=='COMPLETED' and db.list_visits()[0]['time_out']
    vid2=db.register_visit(data)
    assert vid2 != vid
    # Update visit fields
    data2=dict(data, name='Juan Dela Cruz Updated', office='Admissions')
    db.update_visit(vid2,data2)
    assert db.list_visits()[0]['office_to_visit']=='Admissions'
    # CRUD visitor master
    v=db.create_visitor({'name':'Maria Santos','contact':'09181234567','organization':'Visitor Org','id_type':'Passport','id_number':'P-001'})
    db.update_visitor(v, {'name':'Maria Santos Updated','contact':'09181234567','organization':'Visitor Org','id_type':'Passport','id_number':'P-001'})
    assert any(x['full_name']=='Maria Santos Updated' for x in db.list_visitors())
    try: db.delete_visitor(db.list_visits()[0]['visitor_id']); raise AssertionError('deleted referenced visitor')
    except sqlite3.IntegrityError: pass
    db.delete_visitor(v)
    # Purpose CRUD
    db.add_purpose('Temporary Testing Purpose')
    p=[x for x in db.list_purposes() if x['purpose_name']=='Temporary Testing Purpose'][0]
    db.update_purpose(p['purpose_id'],'Temporary Testing Purpose Updated')
    db.set_purpose_active(p['purpose_id'],False)
    assert not any(x['purpose_id']==p['purpose_id'] for x in db.list_purposes(True))
    db.delete_purpose(p['purpose_id'])
    db.delete_visit(vid2)
    assert len(db.list_visits())==1
# Legacy schema migration test
with tempfile.TemporaryDirectory() as td:
    path=Path(td)/'legacy.db'
    c=sqlite3.connect(path)
    c.executescript('''CREATE TABLE purposes(purpose_id INTEGER PRIMARY KEY AUTOINCREMENT,purpose_name TEXT NOT NULL UNIQUE COLLATE NOCASE,is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))); CREATE TABLE visitors(visitor_id INTEGER PRIMARY KEY AUTOINCREMENT,full_name TEXT NOT NULL,contact_number TEXT NOT NULL,organization TEXT NOT NULL DEFAULT '',identification_type TEXT NOT NULL,identification_number TEXT NOT NULL,created_at TEXT NOT NULL); CREATE TABLE visits(visit_id INTEGER PRIMARY KEY AUTOINCREMENT,visitor_id INTEGER NOT NULL,purpose_id INTEGER NOT NULL,person_to_visit TEXT NOT NULL,office_to_visit TEXT NOT NULL,time_in TEXT NOT NULL,time_out TEXT,visit_status TEXT NOT NULL DEFAULT 'INSIDE',remarks TEXT NOT NULL DEFAULT '',FOREIGN KEY(visitor_id) REFERENCES visitors(visitor_id),FOREIGN KEY(purpose_id) REFERENCES purposes(purpose_id)); INSERT INTO visitors(full_name,contact_number,organization,identification_type,identification_number,created_at) VALUES('Legacy User','09123456789','','Other','LEG-1','2026-01-01 10:00:00');''')
    c.commit(); c.close()
    migrated=m.Database(path)
    assert 'updated_at' in {r[1] for r in migrated.connect().execute('PRAGMA table_info(visitors)')}
print('ALL DATABASE TESTS PASSED')
