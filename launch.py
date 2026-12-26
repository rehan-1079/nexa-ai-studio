"""Nexa Studio entry point. Python serves the UI and performs all model and file work."""
import argparse
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import shutil
import sqlite3
import threading
from urllib.parse import urlsplit,parse_qs
import webbrowser
from nexa.files import Workspace
from nexa.store import Store
from nexa.model import Ollama, ModelUnavailable
from nexa.assistant import run
from nexa.reader import DOC_TYPES,IMAGE_TYPES
from zipfile import BadZipFile

ROOT=Path(__file__).resolve().parent
MAX_UPLOAD=20*1024*1024
class Studio:
    def __init__(self,home,model=None):
        home=Path(home)
        self.fs=Workspace(home/'Workspace')
        self.db=Store(home/'conversations.sqlite3')
        self.llm=model or Ollama()
        self.turn_lock=threading.Lock()
        if not self.db.chats():
            self.db.new()
            example=self.fs.path('Examples')
            if not example.exists():shutil.copytree(ROOT/'samples',example)
    def post(self,route,d,on_text=None):
        db,fs=self.db,self.fs
        if route=='/api/warm':
            model=d['model']
            if model not in self.llm.status()['models']:raise ValueError('Choose an installed local model.')
            self.llm.warm(model)
            return {'ok':True}
        if route=='/api/new':return dict(id=db.new())
        if route=='/api/attach':
            name=d['name']
            if name and (not fs.path(name).is_file() or fs.path(name).suffix.lower() not in DOC_TYPES|IMAGE_TYPES):
                raise ValueError('Attach a supported document or image.')
            db.attach(d['id'],name);return {'ok':True}
        if route=='/api/act':
            with fs.lock:
                result=fs.act(d['action'],d['name'],d.get('destination',''),d.get('content',''))
                if d['action']=='move':db.relocate(d['name'].replace('\\','/'),result)
            return {'path':result}
        if route=='/api/ask':
            if not self.turn_lock.acquire(blocking=False):raise ValueError('An answer is already running. Wait for it to finish.')
            try:return run(d['q'],d['id'],d.get('model') or 'gemma3:4b',d.get('page'),fs,db,self.llm,on_text)
            finally:self.turn_lock.release()
        raise ValueError('Unknown action.')

class Handler(BaseHTTPRequestHandler):
    server_version='NexaStudio/2'
    def send_body(self,body,kind='application/json',code=200):
        if kind=='application/json':body=json.dumps(body).encode()
        self.send_response(code);self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(body)));self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
    def stream_answer(self,app,data):
        self.send_response(200)
        self.send_header('Content-Type','application/x-ndjson; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        def emit(event):
            self.wfile.write((json.dumps(event)+'\n').encode())
            self.wfile.flush()
        try:
            result=app.post('/api/ask',data,lambda piece:emit({'text':piece}))
        except (BrokenPipeError,ConnectionResetError):
            return
        except Exception as exc:
            emit({'error':str(exc)})
        else:
            emit({'result':result})

    def dispatch(self,post):
        srv=self.server
        if self.headers.get('Host')!=f'127.0.0.1:{srv.server_port}':
            return self.send_body({'error':'Use the loopback URL printed by the launcher.'},code=403)
        if post and self.headers.get('X-Nexa-Request')!='workspace':
            return self.send_body({'error':'Open this action in Nexa Studio.'},code=403)
        url=urlsplit(self.path);route=url.path;params=parse_qs(url.query);app=srv.app
        def param(k):return params.get(k,[''])[0]
        if post:
            n=int(self.headers.get('Content-Length',0))
            if n<0 or n>(MAX_UPLOAD if route=='/api/upload' else 600000):raise ValueError('File or request exceeds the size limit.')
            data=self.rfile.read(n)
            if len(data)!=n:raise ValueError('Incomplete upload.')
            if route=='/api/upload':
                name=param('name')
                if '/' in name or '\\' in name:raise ValueError('Upload one filename at a time.')
                folder=param('folder')
                return self.send_body({'path':app.fs.write((folder+'/' if folder else '')+name,data)})
            d=json.loads(data or '{}')
            if not isinstance(d,dict):raise ValueError('Expected a JSON object.')
            if route=='/api/ask/stream':return self.stream_answer(app,d)
            return self.send_body(app.post(route,d))
        if route=='/api/status':return self.send_body(app.llm.status())
        if route=='/api/chats':return self.send_body(app.db.chats())
        if route=='/api/chat':
            chat,turns=app.db.chat(param('id'));return self.send_body(dict(chat=chat,turns=turns))
        if route=='/api/files':return self.send_body(app.fs.listing(param('folder')))
        if route in ('/','/style.css','/ui.js'):
            path=ROOT/'web'/({'/':'index.html'}.get(route,route[1:]))
            return self.send_body(path.read_bytes(),mimetypes.guess_type(path)[0]+'; charset=utf-8')
        return self.send_body({'error':'Page unavailable.'},code=404)
    def handle_request(self,post):
        try:self.dispatch(post)
        except (BrokenPipeError,ConnectionResetError):pass
        except FileExistsError:self.send_body({'error':'That name already exists. Choose a different destination.'},code=409)
        except FileNotFoundError:self.send_body({'error':'File or parent folder is missing. Refresh the workspace and retry.'},code=404)
        except ModelUnavailable as e:self.send_body({'error':str(e)},code=503)
        except (ValueError,KeyError,OSError,RuntimeError,BadZipFile) as e:self.send_body({'error':str(e)},code=400)
        except Exception:
            import traceback
            traceback.print_exc()
            self.send_body({'error':'The operation failed. Check the terminal for diagnostic details.'},code=500)
    def do_GET(self):self.handle_request(False)
    def do_POST(self):self.handle_request(True)
    def log_message(self,*_):pass

def main():
    p=argparse.ArgumentParser();p.add_argument('--home',type=Path,default=Path.home()/'NexaStudioData')
    p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true')
    args=p.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        server.app=Studio(args.home)
        url=f'http://127.0.0.1:{server.server_port}/'
        print(f'Nexa Studio: {url}\nWorkspace: {server.app.fs.root}\nPress Ctrl+C to stop.',flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':
    main()
