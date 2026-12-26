import base64
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import fitz
from PIL import Image
from launch import ROOT,Studio,Handler
from nexa.model import Ollama,ModelUnavailable
from nexa.intent import classify
from nexa.reader import evidence,pdf_image,units,office_binary

class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200);self.end_headers();self.wfile.write(b'{"models":[{"name":"gemma3:4b"}]}')
    def do_POST(self):
        p=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append(p)
        self.send_response(200);self.end_headers();self.wfile.write(b'{"message":{"content":"Fixture answer"}}')
    def log_message(self,*args):pass

class Workflows(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.fixture=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
        self.fixture.calls=[]
        self.thread=threading.Thread(target=self.fixture.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        self.app=Studio(self.tmp.name,Ollama(f'http://127.0.0.1:{self.fixture.server_port}'))
        self.fs=self.app.fs;self.key=self.app.db.chats()[0]['id']
    def tearDown(self):
        self.fixture.shutdown();self.fixture.server_close();self.thread.join();self.tmp.cleanup()
    def ask(self,q,page=''):
        return self.app.post('/api/ask',dict(id=self.key,q=q,page=page,model='gemma3:4b'))
    def attach(self,name):
        self.app.post('/api/attach',dict(id=self.key,name='Examples/'+name))
    def test_model_chat_and_history(self):
        self.assertEqual(self.app.llm.status()['models'],['gemma3:4b'])
        self.ask('Explain momentum');self.ask('Give an example')
        self.assertEqual([m['role'] for m in self.fixture.calls[-1]['messages']],['system','user','assistant','user'])
    def test_threads_are_isolated(self):
        self.ask('private phrase');self.key=self.app.db.new();self.ask('fresh')
        self.assertNotIn('private phrase',str(self.fixture.calls[-1]))
    def test_documents(self):
        self.attach('Seminar_brief.pdf')
        r=self.ask('When is rehearsal?');self.assertIn('page 2',r['sources'][0]['label'])
        self.assertIn('11:30 AM',self.fixture.calls[-1]['messages'][-1]['content'])
        self.attach('Review_agenda.docx');self.assertIn('Cedar 204',self.ask('Which room?')['sources'][0]['text'])
    def test_image_and_visual_page(self):
        self.attach('Shape_study.png');self.assertEqual(self.ask('What is it?')['mode'],'Vision')
        data=self.fixture.calls[-1]['messages'][-1]['images'][0]
        with Image.open(io.BytesIO(base64.b64decode(data))) as img:self.assertEqual(img.size,(760,450))
        self.attach('Seminar_brief.pdf');r=self.ask('Read this page',2);self.assertIn('page 2',r['sources'][0]['label'])
        with self.assertRaises(ValueError):self.ask('Read page',500)
    def test_image_only_pdf(self):
        p=self.fs.path('scan.pdf')
        with fitz.open() as d:
            pg=d.new_page();pg.insert_image(pg.rect,filename=str(self.fs.path('Examples/Shape_study.png')));d.save(p)
        self.assertEqual(evidence(p,'shape'),[])
        self.assertTrue(pdf_image(p,1))
    def test_file_workflow(self):
        self.fs.act('folder','Reports');self.fs.act('file','draft.txt',content='Draft')
        self.fs.act('copy','draft.txt','Reports');self.assertTrue(self.fs.path('draft.txt').exists())
        self.fs.act('move','Reports/draft.txt','final.txt');self.assertFalse(self.fs.path('Reports/draft.txt').exists())
        self.assertEqual(self.fs.path('final.txt').read_text(),'Draft')
        with self.assertRaises(FileExistsError):self.fs.act('move','draft.txt','final.txt')
        self.assertTrue(self.fs.path('draft.txt').exists())
    def test_proposal_and_relocation(self):
        r=self.ask('make folder My Notes');self.assertEqual(r['proposal']['name'],'My Notes')
        self.assertFalse(self.fs.path('My Notes').exists())
        self.attach('Shape_study.png')
        self.app.post('/api/act',dict(action='move',name='Examples/Shape_study.png',destination='demo.png'))
        self.assertEqual(self.app.db.chat(self.key)[0]['attachment'],'demo.png')
    def test_paths(self):
        for s in ['../outside','/tmp/out','C:\\Users\\x','COM1','nested/../../x','folder/..','foo:bar']:
            with self.subTest(s=s),self.assertRaises(ValueError):self.fs.path(s)
    def test_missing_model_fallback(self):
        def offline(*_):raise ModelUnavailable('offline')
        self.app.llm.answer=offline
        with self.assertRaises(ModelUnavailable):self.ask('General question')
        self.attach('Seminar_brief.pdf');self.assertEqual(self.ask('rehearsal')['mode'],'Extracts only')
        self.attach('Shape_study.png')
        with self.assertRaises(ModelUnavailable):self.ask('Describe image')
    def test_tasks_summary_and_intent(self):
        self.ask('add task: prepare slides');self.ask('complete task 1')
        self.assertIn('✓',self.ask('show my tasks')['answer'])
        self.assertEqual(self.ask('Summarize: Apples grow. Apples ripen. Trees grow.')['mode'],'Extractive summary')
        self.assertIn('list',self.ask('/intent show my tasks')['answer'])
    def test_classifier_parity(self):
        r=json.loads((ROOT/'research/results.json').read_text())
        for row in r['predictions']+r['challenge_predictions']:
            y,p=classify(row['text']);self.assertEqual(y,row['transformer']);self.assertAlmostEqual(p,row['score'],places=5)
    def test_real_http_upload(self):
        s=ThreadingHTTPServer(('127.0.0.1',0),Handler);s.app=self.app
        threading.Thread(target=s.serve_forever,kwargs={'poll_interval':.01},daemon=True).start()
        try:
            url=f'http://127.0.0.1:{s.server_port}'
            self.assertIn(b'Nexa Studio',urlopen(url).read())
            with self.assertRaises(HTTPError):urlopen(Request(url+'/api/new',data=b'{}'))
            req=Request(url+'/api/upload?name=abc.txt',data=b'example',headers={'X-Nexa-Request':'workspace'})
            self.assertEqual(json.load(urlopen(req))['path'],'abc.txt')
        finally:s.shutdown();s.server_close()
    @unittest.skipUnless(office_binary(),'LibreOffice is optional')
    def test_legacy_doc(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            profile=(Path(tmp)/'profile').as_uri()
            subprocess.run([office_binary(),'-env:UserInstallation='+profile,'--headless','--convert-to','doc','--outdir',tmp,str(self.fs.path('Examples/Review_agenda.docx'))],check=True,capture_output=True)
            self.assertIn('Cedar 204',str(list(units(Path(tmp)/'Review_agenda.doc'))))

if __name__=='__main__':unittest.main()
