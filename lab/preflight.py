"""Read-only model inventory and context inspection; does not load models."""
from urllib.parse import quote
from .adapters import kind, root
from . import core

def inspect(ep):
    backend=kind(ep)
    models=[]; notes=[]
    if backend=='lmstudio':
        try:
            raw=core.fetch(root(ep),'/api/v1/models')
        except core.requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code not in (404,405): raise
            raw=None
        if raw is not None:
            for m in raw.get('models',[]):
                if m.get('type')!='llm' or not m.get('key'): continue
                instances=m.get('loaded_instances') or []
                if instances:
                    for i in instances:
                        if i.get('id'): models.append({'id':i['id'],'model_key':m['key'],'context':(i.get('config') or {}).get('context_length'),'state':'loaded'})
                else: models.append({'id':m['key'],'context':None,'state':'not loaded'})
            return {'backend':backend,'models':models,'note':'Loaded instance IDs are exact; unloaded models may require loading during a benchmark.'}
    if backend=='ollama':
        raw=core.fetch(ep,'/api/tags')
        resident=None
        try: resident=core.fetch(ep,'/api/ps').get('models',[])
        except core.requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code not in (404,405): raise
            notes.append('Resident context readback unavailable; model inventory is still usable.')
        for m in raw.get('models',[]):
            name=m.get('name') or m.get('model')
            if not name: continue
            match=next((r for r in (resident or []) if name in (r.get('name'),r.get('model'))),None)
            models.append({'id':name,'context':match.get('context_length') if match else None,'state':'loaded' if match else 'unknown' if resident is None else 'not loaded'})
    else:
        raw=core.fetch(ep,'/models')
        entries=raw.get('data',[])
        for m in entries:
            if not m.get('id'): continue
            status=m.get('status'); status=status.get('value') if isinstance(status,dict) else status
            context=None
            # Router entries marked unloaded or sleeping are never probed.
            if backend=='llamacpp' and (status=='loaded' or (not status and len(entries)==1)):
                try:
                    props=core.fetch(root(ep),'/props'+('?model='+quote(m['id'],safe='') if status else ''))
                    context=(props.get('default_generation_settings') or {}).get('n_ctx',props.get('n_ctx'))
                except (core.requests.RequestException,ValueError): notes.append('Context readback unavailable for '+m['id'])
            models.append({'id':m['id'],'context':context,'state':status or 'listed'})
    return {'backend':backend,'models':models,'note':'; '.join(notes) or 'Inventory only; no inference or configuration changes performed.'}
