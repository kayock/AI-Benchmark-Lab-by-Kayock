"""Explicit fresh-process versus resident-process experiment, never OS cache eviction."""
from . import core, managed
from .bench import infer, tool_turn_complete, completion_verified
from .adapters import prepare, after, valid_context
from .version import VERSION

def cold_warm(model,settings,gpu_layers,port,prompt,cancel=lambda:False):
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>100000:
        raise ValueError('Invalid experiment prompt')
    if managed.status()['running']: raise ValueError('Existing owned server must be stopped first')
    result={'id':str(core.uuid.uuid4()),'version':VERSION,'timestamp':core.now(),
            'scope':'Fresh server process versus resident server process; OS file cache is uncontrolled. Prompt cache is requested disabled, not assumed verified.',
            'settings':settings,'gpu_layers_requested':gpu_layers,'prompt':prompt,'status':'error','measurements':[]}
    generation=None
    try:
        if cancel(): raise InterruptedError('Experiment cancelled')
        launch=managed.start(model,settings['context'],gpu_layers,port,cancel=cancel)
        result['startup']=launch
        generation=launch.get('generation')
        if not isinstance(generation,str) or not generation: raise ValueError('Managed launch generation unavailable')
        ep=core.get('endpoint',managed.ENDPOINT)
        if not ep or ep.get('generation')!=generation: raise ValueError('Managed endpoint generation changed')
        for phase in ('fresh-process-first-request','resident-process-repeat'):
            if cancel(): raise InterruptedError('Experiment cancelled')
            managed.require_owned(ep)
            exact=launch['exact_model_id']
            evidence=prepare(ep,exact,settings)
            measured=infer(ep,exact,prompt,settings,cancel)
            if cancel(): raise InterruptedError('Experiment cancelled')
            readback=after(ep,exact,settings,evidence)
            result['measurements'].append({'phase':phase,'runtime':readback,'result':measured,
                'verified':bool(readback.get('verified')) and measured.get('reported_model')==exact and completion_verified(measured,settings,'llamacpp')})
        result['status']='completed' if all(m['verified'] for m in result['measurements']) else 'incomplete'
    except InterruptedError as exc:
        result.update(status='cancelled',error=str(exc))
    except Exception as exc:
        result['error']=str(exc)
    finally:
        try:
            if generation: managed.stop(expected_generation=generation)
        except Exception as exc: result.update(status='error',cleanup_error=str(exc))
        core.put('experiment',result['id'],result)
    return result

def ollama_residency(ep,model,settings,prompt,allow_unload=False,cancel=lambda:False):
    """Measure nonresident versus resident requests; never unload unrelated tags."""
    import time
    from .adapters import kind, valid_ollama_digest
    if kind(ep)!='ollama' or ep.get('type')!='ollama': raise ValueError('Ollama endpoint required')
    if not isinstance(model,str) or not model or len(model)>512: raise ValueError('Exact model tag required')
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>100000: raise ValueError('Invalid experiment prompt')
    if set(settings)-{'context','max_tokens','temperature','timeout','seed'}: raise ValueError('Unsupported experiment settings')
    def checkpoint():
        if cancel(): raise InterruptedError('Experiment cancelled')
    def inventory(path):
        checkpoint()
        data=core.fetch(ep,path)
        if not isinstance(data,dict) or not isinstance(data.get('models'),list) or any(not isinstance(m,dict) for m in data['models']): raise ValueError('Invalid Ollama inventory')
        return data['models']
    def exact(items):
        matches=[m for m in items if model in (m.get('name'),m.get('model'))]
        if len(matches)>1: raise ValueError('Ambiguous exact model identity')
        return matches[0] if matches else None
    result={'id':str(core.uuid.uuid4()),'version':VERSION,'timestamp':core.now(),'backend':'ollama','endpoint':ep['id'],'model':model,
        'scope':'Model nonresident versus resident; prompt cache and OS file cache uncontrolled; external concurrent clients cannot be excluded.',
        'settings':settings,'prompt':prompt,'status':'error','measurements':[]}
    try:
        entry=exact(inventory('/api/tags'))
        digest=entry.get('digest') if entry else None
        if not valid_ollama_digest(digest): raise ValueError('Exact installed model with digest required')
        result['digest']=digest
        def resident():
            entries=inventory('/api/ps')
            match=exact(entries)
            aliases=[m for m in entries if m is not match and m.get('digest')==digest]
            if aliases: raise ValueError('Model digest also resident under another tag; cannot isolate residency')
            if match and match.get('digest')!=digest: raise ValueError('Resident digest mismatch')
            return match
        before=resident()
        result['initial_residency']=before
        if before:
            if not allow_unload: raise ValueError('Selected model already resident; explicit unload confirmation required')
            checkpoint()
            from .adapters import post
            start=time.perf_counter()
            reply=post(ep,'/api/generate',{'model':model,'prompt':'','stream':False,'keep_alive':0})
            result['unload']={'reply':reply,'request_s':time.perf_counter()-start}
            deadline=time.monotonic()+30
            while resident() is not None:
                if time.monotonic()>=deadline: raise ValueError('Selected model unload not verified')
                checkpoint(); time.sleep(.25)
        for phase in ('nonresident-first-request','resident-repeat'):
            checkpoint()
            pre=resident()
            if phase=='nonresident-first-request' and pre is not None: raise ValueError('Model became resident before cold request')
            if phase=='resident-repeat' and (pre is None or not valid_context(pre.get('context_length')) or pre.get('context_length')!=settings.get('context',4096)): raise ValueError('Warm residency/context not verified')
            measured=infer(ep,model,prompt,{**settings,'_keep_alive':'5m'},cancel)
            checkpoint()
            post_state=resident()
            current=exact(inventory('/api/tags'))
            verified=bool(post_state and current and current.get('digest')==digest and valid_context(post_state.get('context_length')) and post_state.get('context_length')==settings.get('context',4096) and measured.get('reported_model')==model and completion_verified(measured,settings,'ollama'))
            result['measurements'].append({'phase':phase,'before':pre,'after':post_state,'result':measured,'verified':verified})
            if not verified: break
        result['status']='completed' if len(result['measurements'])==2 and all(m['verified'] for m in result['measurements']) else 'incomplete'
    except InterruptedError as exc: result.update(status='cancelled',error=str(exc))
    except Exception as exc: result['error']=str(exc)
    finally:
        result['residency_policy']='Selected model may remain loaded after inference (five-minute keep_alive requested). No automatic cleanup unload.'
        core.put('experiment',result['id'],result)
    return result

def backend_residency(ep,model,settings,prompt,cancel=lambda:False):
    """Explicit load then two requests, with verified pre-load nonresidency.
    Existing instances are not unloaded. Router models are left resident because
    router load responses do not establish exclusive ownership.
    """
    import time
    from .adapters import kind,root,post,unload_owned_lm_instance
    backend=kind(ep)
    if backend not in ('lmstudio','llamacpp'): raise ValueError('Unsupported residency backend')
    if not isinstance(model,str) or not model or len(model)>512: raise ValueError('Exact model key required')
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>100000: raise ValueError('Invalid experiment prompt')
    if set(settings)-{'context','max_tokens','temperature','timeout'}: raise ValueError('Unsupported residency settings')
    result={'id':str(core.uuid.uuid4()),'version':VERSION,'timestamp':core.now(),'backend':backend,'endpoint':ep['id'],'model':model,'settings':settings,'prompt':prompt,'status':'error','measurements':[],
        'scope':'Explicit nonresident model load, first inference after load, and resident repeat. Load request time is separate; prompt/OS caches and external clients uncontrolled.'}
    owned=set()
    def checkpoint():
        if cancel(): raise InterruptedError('Experiment cancelled')
    def inventory():
        checkpoint()
        if backend=='lmstudio':
            items=core.fetch(root(ep),'/api/v1/models').get('models')
            field='key'
        else:
            items=core.fetch(ep,'/models').get('data')
            field='id'
        if not isinstance(items,list) or any(not isinstance(m,dict) for m in items): raise ValueError('Invalid model inventory')
        matches=[m for m in items if m.get(field)==model]
        if len(matches)!=1: raise ValueError('Exact model key must be uniquely present')
        return matches[0],items
    def router_status(m):
        status=m.get('status')
        return status.get('value') if isinstance(status,dict) else status
    try:
        initial,items=inventory()
        result['initial']=initial
        checkpoint()
        started=time.perf_counter()
        if backend=='lmstudio':
            if initial.get('type')!='llm' or initial.get('loaded_instances')!=[]: raise ValueError('An initially unloaded LLM is required; existing instances are preserved')
            prior={i.get('id') for m in items for i in m.get('loaded_instances',[])}
            reply=post(root(ep),'/api/v1/models/load',{'model':model,'context_length':settings['context'],'echo_load_config':True})
            instance=reply.get('instance_id') or reply.get('model_instance_id')
            if not isinstance(instance,str) or not instance or instance in prior: raise ValueError('New instance identity not established')
            fresh=core.fetch(root(ep),'/api/v1/models')
            owners=[m.get('key') for m in fresh.get('models',[]) for i in m.get('loaded_instances',[]) if i.get('id')==instance]
            if owners!=[model]: raise ValueError('New instance ownership not verified')
            owned.add(instance)
            result['load']={'request_s':time.perf_counter()-started,'backend_load_s':reply.get('load_time_seconds'),'instance':instance}
            checkpoint()
            def readback():
                current,_=inventory()
                matches=[i for i in current.get('loaded_instances',[]) if i.get('id')==instance]
                if len(matches)!=1 or matches[0].get('config',{}).get('context_length')!=settings['context']: raise ValueError('Instance/context not verified')
                if any(current.get(k)!=initial.get(k) for k in ('selected_variant','size_bytes')): raise ValueError('Model variant changed')
                return matches[0]
            exact=instance
        else:
            if router_status(initial)!='unloaded': raise ValueError('Router must report exact model unloaded; no existing model is unloaded')
            reply=post(root(ep),'/models/load',{'model':model})
            if reply.get('success') is not True: raise ValueError('Router load not acknowledged')
            deadline=time.monotonic()+180
            while True:
                current,_=inventory()
                state=router_status(current)
                if state=='loaded': break
                if time.monotonic()>=deadline: raise ValueError('Router load not verified')
                checkpoint(); time.sleep(.25)
            result['load']={'request_s':time.perf_counter()-started}
            from urllib.parse import quote
            def readback():
                current,_=inventory()
                if router_status(current)!='loaded': raise ValueError('Router residency not verified')
                props=core.fetch(root(ep),'/props?model='+quote(model,safe=''))
                context=props.get('default_generation_settings',{}).get('n_ctx',props.get('n_ctx'))
                if not valid_context(context) or context!=settings['context'] or not isinstance(props.get('model_path'),str) or not props['model_path']: raise ValueError('Router context/path not verified')
                return {'context':context,'model_path':props['model_path'],'build_info':props.get('build_info')}
            exact=model
        baseline=readback()
        for phase in ('first-after-explicit-load','resident-repeat'):
            checkpoint()
            before=readback()
            if before!=baseline: raise ValueError('Runtime changed before inference')
            measured=infer(ep,exact,prompt,settings,cancel)
            checkpoint()
            after_state=readback()
            verified=after_state==baseline and measured.get('reported_model')==exact and (completion_verified(measured,settings,backend) if backend=='llamacpp' else tool_turn_complete(measured,settings))
            result['measurements'].append({'phase':phase,'before':before,'after':after_state,'result':measured,'verified':verified})
            if not verified: break
        result['status']='completed' if len(result['measurements'])==2 and all(m['verified'] for m in result['measurements']) else 'incomplete'
    except InterruptedError as exc: result.update(status='cancelled',error=str(exc))
    except Exception as exc: result['error']=str(exc)
    finally:
        if backend=='lmstudio':
            for instance in list(owned):
                try: unload_owned_lm_instance(ep,instance,owned,model)
                except Exception as exc: result.update(status='error',cleanup_error=str(exc))
            result['residency_policy']='Cleanup targets only newly returned LM Studio instance IDs.'
        else:
            result['residency_policy']='Router model may remain loaded; no automatic unload because exclusive ownership is not established.'
        core.put('experiment',result['id'],result)
    return result
