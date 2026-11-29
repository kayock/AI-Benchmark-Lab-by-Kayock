"""Runtime-specific readback. Unsupported controls fail closed."""
from .core import *
from .gguf import architecture
from urllib.parse import quote

def kind(ep):
    return ep.get('backend') or ({'lmstudio':'lmstudio','llamacpp':'llamacpp'}.get(ep.get('id'),ep['type']))
def root(ep):
    return {**ep,'url':ep['url'].rstrip('/').removesuffix('/v1')}
def post(ep,path,payload):
    from .network import backend_request,bounded_json
    deadline=time.monotonic()+180
    with backend_request(ep,'POST',endpoint_url(ep['url'],path),headers=headers(ep),json=payload,timeout=180,stream=True) as r: return bounded_json(r,deadline=deadline)
CONTROLS={'context','num_gpu','num_thread','num_batch','flash_attention','kv_placement','kv_precision','tensor_split','gpu_offload','eval_batch_size','offload_kv_cache_to_gpu'}
def unload_owned_lm_instance(ep, instance, owned, model_key=None):
    """Only unload instances explicitly loaded by this benchmark worker."""
    if instance not in owned: raise ValueError('Refusing to unload an instance not owned by the benchmark')
    base=root(ep)
    if model_key is not None:
        inventory=fetch(base,'/api/v1/models')
        owners=[m.get('key') for m in inventory.get('models',[]) for i in m.get('loaded_instances',[]) if i.get('id')==instance]
        if not owners:
            owned.discard(instance)
            return
        if owners!=[model_key]: raise ValueError('Refusing to unload instance with changed or ambiguous model ownership')
    post(base,'/api/v1/models/unload',{'instance_id':instance})
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        inventory=fetch(base,'/api/v1/models')
        if not any(i.get('id')==instance for m in inventory.get('models',[]) for i in m.get('loaded_instances',[])):
            owned.discard(instance)
            return
        time.sleep(.25)
    raise ValueError('LM Studio unload could not be verified')

def prepare(ep,model,settings):
    backend=kind(ep); requested={k:v for k,v in settings.items() if k in CONTROLS}; evidence={'backend':backend,'requested':requested,'verified':False,'applied':{},'load_s':None,'model':model}
    # Context is a requested hardware setting, not a generic OpenAI parameter.
    if backend=='lmstudio':
        base=root(ep); supported={'context':'context_length','flash_attention':'flash_attention','eval_batch_size':'eval_batch_size','offload_kv_cache_to_gpu':'offload_kv_cache_to_gpu'}
        if set(requested)-set(supported): raise ValueError('Unsupported LM Studio controls: '+str(set(requested)-set(supported)))
        config={supported[k]:v for k,v in requested.items()}; start=time.perf_counter()
        try: inventory=fetch(base,'/api/v1/models')
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code in (404,405) and not (set(requested)-{'context'}):
                evidence['legacy_openai']=True; return evidence
            raise
        matches=[m for m in inventory.get('models',[]) if m.get('key')==model or any(i.get('id')==model for i in m.get('loaded_instances',[]))]
        if len(matches)!=1: raise ValueError('Model key/instance not uniquely found in LM Studio inventory')
        m=matches[0]; instances=m.get('loaded_instances',[]); matching=[i for i in instances if all(i.get('config',{}).get(k)==v for k,v in config.items()) and (model==m.get('key') or i.get('id')==model)]
        if not matching:
            prior_ids={i.get('id') for entry in inventory.get('models',[]) for i in entry.get('loaded_instances',[])}
            data=post(base,'/api/v1/models/load',{'model':m['key'],**config,'echo_load_config':True}); instance=data.get('instance_id') or data.get('model_instance_id'); evidence['load_s']=data.get('load_time_seconds'); evidence['load_request_s']=time.perf_counter()-start
            try:
                if not isinstance(instance,str) or not instance: raise ValueError('LM Studio load did not return an instance ID')
                if instance in prior_ids: raise ValueError('LM Studio returned a pre-existing instance; refusing ownership')
                inventory=fetch(base,'/api/v1/models')
                owners=[entry.get('key') for entry in inventory.get('models',[]) for i in entry.get('loaded_instances',[]) if i.get('id')==instance]
                if owners!=[m['key']]: raise ValueError('LM Studio new instance ownership not verified')
                evidence['created_instance']=instance
                matching=[i for entry in inventory.get('models',[]) if entry.get('key')==m['key'] for i in entry.get('loaded_instances',[]) if i.get('id')==instance and all(i.get('config',{}).get(k)==v for k,v in config.items())]
                if not matching: raise ValueError('LM Studio did not verify requested runtime configuration')
            except Exception:
                if evidence.get('created_instance') and instance not in prior_ids:
                    unload_owned_lm_instance(ep,instance,{instance},m['key'])
                raise
        if not matching: raise ValueError('LM Studio did not verify requested runtime configuration')
        evidence.update(verified=True,applied=matching[0].get('config',{}),model=matching[0]['id'],model_key=m['key'],variant=m.get('selected_variant'),model_size=m.get('size_bytes'))
    elif backend=='llamacpp':
        if set(requested)-{'context'}: raise ValueError('llama.cpp hardware controls must be configured externally')
        base=root(ep); inventory=fetch(ep,'/models'); entries=[m for m in inventory.get('data',[]) if m.get('id')==model]
        if len(entries)!=1: raise ValueError('llama.cpp model not uniquely present in /models')
        item=entries[0]; status=item.get('status') or {}; status=status.get('value') if isinstance(status,dict) else status
        if status and status not in ('loaded','sleeping','unloaded'): raise ValueError('Model not ready or cached: '+str(status))
        if status=='unloaded':
            started=time.perf_counter(); result=post(base,'/models/load',{'model':model})
            if result.get('success') is not True: raise ValueError('llama.cpp load failed')
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                current=next((m for m in fetch(ep,'/models').get('data',[]) if m.get('id')==model),{})
                status=current.get('status') or {}; status=status.get('value') if isinstance(status,dict) else status
                if status=='loaded': break
                if status=='unloaded': raise ValueError('llama.cpp failed to load model')
                time.sleep(.5)
            if status!='loaded': raise ValueError('llama.cpp load not verified')
            evidence['load_request_s']=time.perf_counter()-started
        props_path='/props?model='+quote(model,safe='') if status else '/props'; props=fetch(base,props_path); defaults=props.get('default_generation_settings',{}); effective={'context':defaults.get('n_ctx',props.get('n_ctx'))}
        if not valid_context(effective['context']) or set(requested)-{'context'} or any(effective.get(k)!=v for k,v in requested.items()): raise ValueError('llama.cpp runtime controls require externally configured server and matching /props readback')
        evidence.update(verified=effective['context'] is not None,applied=effective,props=props,model_path=props.get('model_path'),build_info=props.get('build_info'),props_path=props_path)
        if ep.get('managed'):
            from .managed import identity_for
            evidence['content_identity']=identity_for(ep,model)
    elif backend=='ollama':
        # Options are sent in requests but only context can be checked via /api/ps on current supported versions.
        if set(requested)-{'context','num_gpu','num_thread','num_batch'}: raise ValueError('Unsupported Ollama controls')
        try: matches=[m for m in fetch(ep,'/api/ps').get('models',[]) if model in (m.get('name'),m.get('model'))]
        except requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code not in (404,405) or settings.get('require_verified'): raise
            evidence['legacy_residency']=True
            return evidence
        context=settings.get('context',4096)
        if len(matches)!=1 or (matches[0].get('context_length') is not None and matches[0].get('context_length')!=context):
            started=time.perf_counter(); opts={'num_ctx':context,**{k:v for k,v in settings.items() if k in ('num_gpu','num_thread','num_batch')}}
            loaded=post(ep,'/api/generate',{'model':model,'prompt':'','stream':False,'options':opts}); evidence['load_request_s']=time.perf_counter()-started
            if loaded.get('load_duration') is not None: evidence['load_s']=loaded['load_duration']/1e9
            matches=[m for m in fetch(ep,'/api/ps').get('models',[]) if model in (m.get('name'),m.get('model'))]
        if len(matches)==1:
            m=matches[0]; evidence['pre_readback']=m; evidence['applied']={'context':m.get('context_length')}; evidence['verified']=valid_context(m.get('context_length')) and m.get('context_length')==context and not (set(requested)-{'context'}) and valid_ollama_digest(m.get('digest'))
        if settings.get('require_verified') and not evidence['verified']: raise ValueError('Ollama did not verify requested runtime settings before inference')
    elif set(requested)-{'context'}: raise ValueError('Generic endpoint cannot apply requested hardware settings')
    return evidence

def ollama_runtime_version(ep):
    try:
        data=fetch(ep,'/api/version')
        value=data.get('version') if isinstance(data,dict) else None
        return value if isinstance(value,str) and 0<len(value)<=128 and value.strip()==value else None
    except (requests.RequestException,ValueError,OSError):
        return None

def valid_context(value):
    return type(value) is int and value>0

def valid_ollama_digest(value):
    import re
    return isinstance(value,str) and bool(re.fullmatch(r'(?:sha256:)?[a-fA-F0-9]{64}',value))

def after(ep,model,settings,evidence):
    if kind(ep)=='lmstudio' and not evidence.get('legacy_openai'):
        inventory=fetch(root(ep),'/api/v1/models'); instances=[i for m in inventory.get('models',[]) if m.get('key')==evidence.get('model_key') for i in m.get('loaded_instances',[]) if i.get('id')==model]
        evidence['verified']=len(instances)==1 and instances[0].get('config',{})==evidence['applied']
    if kind(ep)=='ollama':
        try:
            matches=[m for m in fetch(ep,'/api/ps').get('models',[]) if model in (m.get('name'),m.get('model'))]
            if len(matches)==1:
                m=matches[0]; evidence['readback']=m; evidence['verified']=bool(evidence['verified'] and valid_context(m.get('context_length')) and m.get('context_length')==settings.get('context',4096) and not (set(evidence['requested'])-{'context'}) and valid_ollama_digest(m.get('digest')) and evidence.get('pre_readback',{}).get('digest')==m.get('digest'))
            else: evidence['verified']=False
        except (requests.RequestException,ValueError): evidence['verified']=False
    if kind(ep)=='llamacpp':
        try:
            props=fetch(root(ep),evidence.get('props_path','/props')); cfg=props.get('default_generation_settings',{}); evidence['verified']=bool(evidence['verified'] and valid_context(cfg.get('n_ctx',props.get('n_ctx'))) and cfg.get('n_ctx',props.get('n_ctx'))==evidence['applied'].get('context') and props.get('model_path')==evidence.get('model_path') and props.get('build_info')==evidence.get('build_info'))
            if ep.get('managed'):
                from .managed import identity_for
                current=identity_for(ep,model)
                evidence['verified']=bool(evidence['verified'] and current==evidence.get('content_identity'))
        except (requests.RequestException,ValueError,OSError): evidence['verified']=False
    return evidence

def telemetry(d,stats):
    import math
    for key in ('timings','stats'):
        values=d.get(key)
        if values is None: continue
        if not isinstance(values,dict): raise ValueError('Invalid telemetry object')
        stats.update({k:v for k,v in values.items() if type(v) is int or (type(v) is float and math.isfinite(v))})

def inventory_v2(ep):
    backend=kind(ep)
    if backend=='lmstudio':
        result=[]
        try: inventory=fetch(root(ep),'/api/v1/models')
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code in (404,405): return installed(ep)
            raise
        for m in inventory.get('models',[]):
            if m.get('type')!='llm' or not m.get('key'): continue
            key=m['key']; tags=['tool-calling'] if m.get('capabilities',{}).get('trained_for_tool_use') else []
            item=dict(id=ep['id']+':'+key,name=key,source='lmstudio',endpoint=ep['id'],size=m.get('size_bytes'),parameters=m.get('params_string'),architecture=m.get('architecture'),quantization=(m.get('quantization') or {}).get('name'),license=None,tags=tags,verified=now(),installed=True,max_context=m.get('max_context_length'),backend_metadata=m); put('model',item['id'],item); result.append(item)
        return result
    raw=fetch(ep,'/api/tags' if ep['type']=='ollama' else '/models')
    result=installed(ep,raw=raw,persist=False)
    if backend=='llamacpp':
        data={m['id']:m for m in inventory_entries(raw,'data')}
        for m in result:
            item=data[m['name']]; meta=item.get('meta') or {}
            if not isinstance(meta,dict): raise ValueError('Malformed llama.cpp model metadata')
            m.update(size=meta.get('size'),parameters=meta.get('n_params'),max_context=meta.get('n_ctx_train'),backend_metadata=item)
    if backend=='ollama':
        for m in result:
            try:
                raw=post(ep,'/api/show',{'model':m['name']})
                if not isinstance(raw,dict): continue
                info=raw.get('model_info',{})
                if not isinstance(info,dict): continue
                conf=architecture(info); arch=conf.get('model_type') or m['architecture']; p=arch+'.' if isinstance(arch,str) else ''; m.update(architecture=arch,architecture_config=conf,parameters=info.get('general.parameter_count',m['parameters']),license=raw.get('license'),tags=['tool-calling'] if isinstance(raw.get('capabilities'),list) and 'tools' in raw['capabilities'] else [],max_context=info.get(p+'context_length'),backend_metadata=info)
            except (requests.RequestException,ValueError): pass
    return result

def lm_native_infer(ep,model,prompt,settings,cancel):
    base=root(ep); start=time.perf_counter(); first=None; text=[]; text_size=0; stats=None; load=None; ended=False; instance=None
    payload={'model':model,'input':prompt,'stream':True,'store':False,'temperature':settings.get('temperature',0),'max_output_tokens':settings.get('max_tokens',256)}
    from .network import backend_request, bounded_lines
    with backend_request(ep,'POST',endpoint_url(base['url'],'/api/v1/chat'),headers=headers(ep),json=payload,stream=True,timeout=(10,settings.get('timeout',180))) as r:
        r.raise_for_status()
        for raw in bounded_lines(r,cancel,start+settings.get('timeout',180)):
            if cancel(): raise InterruptedError()
            if time.perf_counter()-start>settings.get('timeout',180): raise TimeoutError('Inference deadline exceeded')
            if not raw or not raw.startswith(b'data:'): continue
            from .bench import strict_json
            if len(raw)>2_100_000: raise ValueError('Stream event too large')
            d=strict_json(raw[5:]); t=d.get('type')
            if t=='error': raise RuntimeError(str(d))
            if t=='chat.start':
                instance=d.get('model_instance_id')
                if instance!=model: raise ValueError('LM Studio returned unexpected model instance')
            if t=='message.delta':
                v=d.get('content',''); text.append(v)
                text_size+=len(v)
                if text_size>2_000_000: raise ValueError('Response exceeds safety limit')
                if v and first is None: first=time.perf_counter()
            if t=='model_load.end': load=d.get('load_time_seconds')
            if t=='chat.end':
                stats=(d.get('result') or {}).get('stats',{}); ended=True
                break
    if cancel(): raise InterruptedError('Cancelled')
    if not ended or first is None: raise RuntimeError('Incomplete LM Studio stream')
    if instance!=model: raise RuntimeError('LM Studio returned unexpected model instance')
    return dict(response=''.join(text),ttft_s=first-start,total_s=time.perf_counter()-start,generation_tps=stats.get('tokens_per_second'),backend_ttft_s=stats.get('time_to_first_token_seconds'),prompt_tps=None,completion_tokens=stats.get('total_output_tokens'),prompt_tokens=stats.get('input_tokens'),load_s=load if load is not None else stats.get('model_load_time_seconds'),backend_stats=stats,finish_reason=None,native_terminal=True,usage={},tool_calls=[],reported_model=instance)
