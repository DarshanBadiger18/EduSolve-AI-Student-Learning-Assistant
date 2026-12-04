import sqlite3
from contextlib import contextmanager
from config.settings import DATABASE_PATH

@contextmanager
def connection():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash BLOB NOT NULL, language TEXT NOT NULL DEFAULT 'en', theme TEXT NOT NULL DEFAULT 'dark', model TEXT NOT NULL DEFAULT 'gemini-3.5-flash-lite', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS conversations(conversation_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE, title TEXT NOT NULL DEFAULT 'New conversation', subject TEXT DEFAULT 'General', language TEXT DEFAULT 'English', created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS messages(message_id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE, role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL, timestamp TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS uploaded_documents(document_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE, filename TEXT NOT NULL, file_path TEXT NOT NULL, document_hash TEXT NOT NULL, uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id, document_hash));
        CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id,updated_at DESC);
        CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id,timestamp);
        CREATE INDEX IF NOT EXISTS idx_documents_user ON uploaded_documents(user_id,uploaded_at DESC);
        """)
        columns={row[1] for row in db.execute("PRAGMA table_info(users)")}
        for name,definition in (("language","TEXT NOT NULL DEFAULT 'en'"),("theme","TEXT NOT NULL DEFAULT 'dark'"),("model","TEXT NOT NULL DEFAULT 'gemini-3.5-flash-lite'")):
            if name not in columns: db.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")

def create_user(name, email, password_hash):
    with connection() as db:
        cur=db.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",(name,email,password_hash))
        return cur.lastrowid

def update_preferences(user_id, language=None, theme=None, model=None):
    fields=[]; values=[]
    for field,value in (("language",language),("theme",theme),("model",model)):
        if value is not None:
            fields.append(f"{field}=?"); values.append(value)
    if not fields: return
    values.append(user_id)
    with connection() as db: db.execute(f"UPDATE users SET {', '.join(fields)} WHERE user_id=?",values)

def get_user_by_email(email):
    with connection() as db: return db.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",(email,)).fetchone()

def get_user_by_id(user_id):
    with connection() as db: return db.execute("SELECT * FROM users WHERE user_id=?",(user_id,)).fetchone()

def new_conversation(user_id, subject="General", language="English"):
    with connection() as db:
        cur=db.execute("INSERT INTO conversations(user_id,subject,language) VALUES(?,?,?)",(user_id,subject,language))
        return cur.lastrowid

def get_conversation(cid, uid):
    with connection() as db: return db.execute("SELECT * FROM conversations WHERE conversation_id=? AND user_id=?",(cid,uid)).fetchone()

def list_conversations(uid, limit=None):
    with connection() as db:
        sql="SELECT c.*, (SELECT content FROM messages WHERE conversation_id=c.conversation_id ORDER BY message_id DESC LIMIT 1) last_message FROM conversations c WHERE user_id=? ORDER BY updated_at DESC"
        return db.execute(sql+ (" LIMIT ?" if limit else ""),(uid,limit) if limit else (uid,)).fetchall()

def list_messages(cid, uid):
    with connection() as db:
        if not get_conversation(cid,uid): return []
        return db.execute("SELECT message_id,role,content,timestamp FROM messages WHERE conversation_id=? ORDER BY message_id",(cid,)).fetchall()

def add_message(cid, uid, role, content):
    with connection() as db:
        cur=db.execute("INSERT INTO messages(conversation_id,role,content) SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM conversations WHERE conversation_id=? AND user_id=?)",(cid,role,content,cid,uid))
        if cur.rowcount:
            db.execute("UPDATE conversations SET updated_at=CURRENT_TIMESTAMP, title=CASE WHEN title='New conversation' AND ?='user' THEN substr(?,1,60) ELSE title END WHERE conversation_id=? AND user_id=?",(role,content,cid,uid))

def delete_conversation(cid, uid):
    with connection() as db: db.execute("DELETE FROM conversations WHERE conversation_id=? AND user_id=?",(cid,uid))

def stats(uid):
    with connection() as db:
        return {"questions":db.execute("SELECT count(*) FROM messages m JOIN conversations c USING(conversation_id) WHERE c.user_id=? AND m.role='user'",(uid,)).fetchone()[0],"subjects":db.execute("SELECT count(DISTINCT subject) FROM conversations WHERE user_id=? AND subject!='General'",(uid,)).fetchone()[0],"documents":db.execute("SELECT count(*) FROM uploaded_documents WHERE user_id=?",(uid,)).fetchone()[0],"conversations":db.execute("SELECT count(*) FROM conversations WHERE user_id=?",(uid,)).fetchone()[0]}

def learning_activity(uid):
    from datetime import date, timedelta
    with connection() as db:
        today=db.execute("SELECT count(*) FROM messages m JOIN conversations c USING(conversation_id) WHERE c.user_id=? AND m.role='user' AND date(m.timestamp,'localtime')=date('now','localtime')",(uid,)).fetchone()[0]
        days=[row[0] for row in db.execute("SELECT DISTINCT date(m.timestamp,'localtime') day FROM messages m JOIN conversations c USING(conversation_id) WHERE c.user_id=? AND m.role='user' ORDER BY day DESC",(uid,)).fetchall()]
    active={date.fromisoformat(day) for day in days if day}
    streak=0
    cursor=date.today() if date.today() in active else date.today()-timedelta(days=1)
    while cursor in active:
        streak+=1; cursor-=timedelta(days=1)
    return {"today":today,"streak":streak,"goal":5}

def subject_counts(uid):
    with connection() as db:
        rows=db.execute("SELECT c.subject,count(m.message_id) questions FROM conversations c LEFT JOIN messages m ON m.conversation_id=c.conversation_id AND m.role='user' WHERE c.user_id=? AND c.subject!='General' GROUP BY c.subject ORDER BY max(c.updated_at) DESC",(uid,)).fetchall()
    return {row["subject"]:row["questions"] for row in rows}

def list_documents(uid):
    with connection() as db: return db.execute("SELECT * FROM uploaded_documents WHERE user_id=? ORDER BY uploaded_at DESC",(uid,)).fetchall()

def add_document(uid, filename, path, digest):
    with connection() as db:
        cur=db.execute("INSERT OR IGNORE INTO uploaded_documents(user_id,filename,file_path,document_hash) VALUES(?,?,?,?)",(uid,filename,path,digest))
        return cur.rowcount > 0

def delete_document(did, uid):
    with connection() as db: return db.execute("DELETE FROM uploaded_documents WHERE document_id=? AND user_id=?",(did,uid)).rowcount > 0
