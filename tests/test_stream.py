"""Verify incremental delivery using a model that waits for the client to read."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,urlopen
from launch import Handler,Studio
from nexa.model import Ollama

class Streaming(unittest.TestCase):
    def test_text_arrives_before_generation_finishes(self):
        acknowledged=threading.Event()
        class Model(BaseHTTPRequestHandler):
            def do_POST(self):
                request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.send_response(200);self.end_headers()
                if not request['stream']:return
                self.wfile.write(b'{"message":{"content":"First "},"done":false}\n')
                self.wfile.flush()
                if acknowledged.wait(3):
                    self.wfile.write(b'{"message":{"content":"second."},"done":true}\n')
            def log_message(self,*_):pass
        def start(handler):
            server=ThreadingHTTPServer(('127.0.0.1',0),handler)
            threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True).start()
            self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
            return server
        with tempfile.TemporaryDirectory() as tmp:
            model=start(Model);web=start(Handler)
            web.app=Studio(tmp,Ollama(f'http://127.0.0.1:{model.server_port}'))
            key=web.app.db.chats()[0]['id']
            req=Request(f'http://127.0.0.1:{web.server_port}/api/ask/stream',data=json.dumps(dict(id=key,q='Example')).encode(),headers={'X-Nexa-Request':'workspace'})
            with urlopen(req,timeout=5) as resp:
                self.assertEqual(json.loads(resp.readline()),{'text':'First '})
                acknowledged.set()
                self.assertEqual(json.loads(resp.readline()),{'text':'second.'})
                self.assertEqual(json.loads(resp.readline())['result']['answer'],'First second.')
            self.assertEqual(len(web.app.db.chat(key)[1]),1)
