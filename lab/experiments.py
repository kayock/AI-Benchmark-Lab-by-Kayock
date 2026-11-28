"""Explicit fresh-process versus resident-process experiment, never OS cache eviction."""
from . import core, managed
from .bench import infer, tool_turn_complete
from .adapters import prepare, after
from .version import VERSION

def cold_warm(model,settings,gpu_layers,port,prompt,cancel=lambda:False):
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>100000:
        raise ValueError('Invalid experiment prompt')
    if managed.status()['running']: raise ValueError('Existing owned server must be stopped first')
    result={'id':str(core.uuid.uuid4()),'version':VERSION,'timestamp':core.now(),
            'scope':'Fresh server process versus resident server process; OS file cache is uncontrolled. Prompt cache is requested disabled, not assumed verified.',
            'settings':settings,'gpu_layers_requested':gpu_layers,'prompt':prompt,'status':'error','measurements':[]}
    try:
        if cancel(): raise InterruptedError('Experiment cancelled')
        launch=managed.start(model,settings['context'],gpu_layers,port,cancel=cancel)
        result['startup']=launch
        ep=core.get('endpoint',managed.ENDPOINT)
        for phase in ('fresh-process-first-request','resident-process-repeat'):
            if cancel(): raise InterruptedError('Experiment cancelled')
            managed.require_owned(ep)
            exact=launch['exact_model_id']
            evidence=prepare(ep,exact,settings)
            measured=infer(ep,exact,prompt,settings,cancel)
            if cancel(): raise InterruptedError('Experiment cancelled')
            readback=after(ep,exact,settings,evidence)
            result['measurements'].append({'phase':phase,'runtime':readback,'result':measured,
                'verified':bool(readback.get('verified')) and measured.get('reported_model')==exact and tool_turn_complete(measured,settings)})
        result['status']='completed' if all(m['verified'] for m in result['measurements']) else 'incomplete'
    except InterruptedError as exc:
        result.update(status='cancelled',error=str(exc))
    except Exception as exc:
        result['error']=str(exc)
    finally:
        try: managed.stop()
        except Exception as exc: result.update(status='error',cleanup_error=str(exc))
        core.put('experiment',result['id'],result)
    return result

def ollama_residency(ep,model,settings,prompt,allow_unload=False,cancel=lambda:False):
    """Measure nonresident versus resident requests; never unload unrelated tags."""
    import time
    from .adapters import kind, CONTROLS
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
        if not isinstance(digest,str) or not digest: raise ValueError('Exact installed model with digest required')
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
            if phase=='resident-repeat' and (pre is None or pre.get('context_length')!=settings.get('context',4096)): raise ValueError('Warm residency/context not verified')
            measured=infer(ep,model,prompt,{**settings,'_keep_alive':'5m'},cancel)
            checkpoint()
            post_state=resident()
            current=exact(inventory('/api/tags'))
            verified=bool(post_state and current and current.get('digest')==digest and post_state.get('context_length')==settings.get('context',4096) and measured.get('reported_model')==model and tool_turn_complete(measured,settings))
            result['measurements'].append({'phase':phase,'before':pre,'after':post_state,'result':measured,'verified':verified})
            if not verified: break
        result['status']='completed' if len(result['measurements'])==2 and all(m['verified'] for m in result['measurements']) else 'incomplete'
    except InterruptedError as exc: result.update(status='cancelled',error=str(exc))
    except Exception as exc: result['error']=str(exc)
    finally:
        result['residency_policy']='Selected model may remain loaded after inference (five-minute keep_alive requested). No automatic cleanup unload.'
        core.put('experiment',result['id'],result)
    return result
