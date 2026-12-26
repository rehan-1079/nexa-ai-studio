import json
import sqlite3
from contextlib import contextmanager
from uuid import uuid4

class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT,attachment TEXT DEFAULT '');
                CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY,chat TEXT REFERENCES chats(id),question TEXT,answer TEXT,mode TEXT,sources TEXT);
                CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat,id);
                CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,title TEXT,done INTEGER DEFAULT 0);
            ''')
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=20)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:yield db
        finally:db.close()
    def new(self):
        key=uuid4().hex
        with self.connect() as db:db.execute('INSERT INTO chats(id,title) VALUES (?,?)',(key,'Untitled chat'))
        return key
    def chats(self):
        with self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM chats ORDER BY rowid DESC')]
    def chat(self,key,recent=False):
        with self.connect() as db:
            chat=db.execute('SELECT * FROM chats WHERE id=?',(key,)).fetchone()
            if not chat:raise ValueError('Choose an existing conversation.')
            if recent:
                rows=db.execute('SELECT question,answer FROM turns WHERE chat=? ORDER BY id DESC LIMIT 5',(key,))
                return dict(chat),list(reversed([dict(r) for r in rows]))
            rows=db.execute('SELECT question,answer,mode,sources FROM turns WHERE chat=? ORDER BY id',(key,))
            return dict(chat),[dict(r)|{'sources':json.loads(r['sources'])} for r in rows]
    def attach(self,key,name):
        with self.connect() as db:
            if db.execute('UPDATE chats SET attachment=? WHERE id=?',(name,key)).rowcount!=1:raise ValueError('Unknown conversation.')
    def relocate(self,old,new):
        with self.connect() as db:db.execute('UPDATE chats SET attachment=? WHERE attachment=?',(new,old))
    def save(self,key,q,a,mode,src):
        with self.connect() as db:
            db.execute('UPDATE chats SET title=? WHERE id=? AND NOT EXISTS(SELECT 1 FROM turns WHERE chat=?)',(q[:48],key,key))
            db.execute('INSERT INTO turns(chat,question,answer,mode,sources) VALUES(?,?,?,?,?)',(key,q,a,mode,json.dumps(src)))
    def task(self,action,value=''):
        with self.connect() as db:
            if action=='add':
                n=db.execute('INSERT INTO tasks(title) VALUES(?)',(value,)).lastrowid
                return f'Added task #{n} — {value}'
            if action=='complete':
                if not db.execute('UPDATE tasks SET done=1 WHERE id=?',(value,)).rowcount:raise ValueError('Task number was not found.')
                return f'Task #{value} is complete.'
            return '\n'.join(f"{'✓' if r['done'] else '○'} #{r['id']}  {r['title']}" for r in db.execute('SELECT * FROM tasks ORDER BY id')) or 'Your task list is empty.'
