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
