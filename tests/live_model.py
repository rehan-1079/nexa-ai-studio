"""Run with python -m tests.live_model after installing the default Ollama model."""
from tempfile import TemporaryDirectory
from launch import Studio
import sys

def main():
    model=sys.argv[1] if len(sys.argv)>1 else 'gemma3:4b'
    with TemporaryDirectory() as tmp:
        app=Studio(tmp);status=app.llm.status()
        if model not in status['models']:raise SystemExit(f'Start Ollama and run: ollama pull {model}')
        key=app.db.chats()[0]['id']
        checks=[('','What is 6 times 7? Give just the number.','42'),
                ('Seminar_brief.pdf','When does rehearsal begin?','11:30'),
                ('Shape_study.png','What shape is labelled B? Answer in one word.','circle')]
        for name,q,expected in checks:
            app.db.attach(key,'Examples/'+name if name else '')
            r=app.post('/api/ask',dict(id=key,q=q,model=model,page=''))
            print(f"{r['mode']}: {r['answer']}")
            if expected not in r['answer'].lower() or r['mode']=='Extracts only':
                raise SystemExit(f'Review the answer above. Expected a generated reply containing {expected!r}.')
        print('Local chat, document and vision model checks passed.')
if __name__=='__main__':main()
