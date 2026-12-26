import json
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import URLError,HTTPError
import socket
from contextlib import contextmanager

class ModelUnavailable(RuntimeError):
    pass

class Ollama:
    def __init__(self, endpoint='http://127.0.0.1:11434'):
        self.endpoint=endpoint
        self.client=build_opener(ProxyHandler({}))

    @contextmanager
    def response(self,route,data=None,timeout=4):
        request=Request(self.endpoint+route,data=json.dumps(data).encode() if data is not None else None,
                        headers={'Content-Type':'application/json'})
        try:
            with self.client.open(request,timeout=timeout) as response:
                yield response
        except HTTPError as error:
            try:detail=json.load(error).get('error',str(error))
            except ValueError:detail=str(error)
            raise ModelUnavailable(f'Ollama: {detail}') from error
        except (URLError,TimeoutError,socket.timeout,ConnectionError) as error:
            raise ModelUnavailable('Ollama did not respond. Start Ollama locally, check the selected model, then retry.') from error

    def request(self,route,data=None,timeout=4):
        with self.response(route,data,timeout) as response:
            return json.load(response)

    def warm(self,model):
        return self.request('/api/chat',dict(model=model,messages=[],stream=False,
                            keep_alive='20m',options={'num_ctx':8192}),timeout=240)

    def status(self):
        try:
            installed=self.request('/api/tags')['models']
            return dict(online=True,models=[m['name'] for m in installed if not m.get('remote_model') and not m.get('remote_host') and not m['name'].lower().endswith('-cloud')])
        except ModelUnavailable:return dict(online=False,models=[])

    def answer(self,model,messages,on_text=None):
        if model.lower().endswith('-cloud'):
            raise ModelUnavailable('Choose a locally installed model for this workspace.')
        payload=dict(model=model,messages=messages,stream=on_text is not None,keep_alive='20m',
                     options={'temperature':0.25,'num_ctx':8192,'num_predict':900})
        if on_text is None:
            content=self.request('/api/chat',payload,timeout=240).get('message',{}).get('content','').strip()
        else:
            parts=[]
            with self.response('/api/chat',payload,timeout=240) as response:
                for line in response:
                    if not line.strip():continue
                    event=json.loads(line)
                    if event.get('error'):raise ModelUnavailable(str(event['error']))
                    piece=event.get('message',{}).get('content','')
                    if piece:
                        parts.append(piece)
                        on_text(piece)
                    if event.get('done'):break
                else:raise ModelUnavailable('The model stream ended early. Please retry.')
            content=''.join(parts).strip()
        if not content:raise ModelUnavailable('The model returned an empty answer. Retry or choose a different local model.')
        return content
