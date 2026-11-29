import re, statistics, math
from .core import *
from .version import VERSION
MEASUREMENT_REVISION='seventh-dynamic-sampling-v2'
SCORING_REVISION='restricted-syntax-v3'
from .adapters import kind, prepare, after, telemetry, lm_native_infer, unload_owned_lm_instance
from .suite import CASES_V2, DIFFICULTY
from .upgrade import hardware_key
from urllib.parse import urlparse
CASES=[('math','What is 17 * 23? Return only the integer.','391'),('logic','All A are B. No B are C. Can any A be C? Answer yes or no.','no'),('coding','What does Python len([1,2,3]) return? Return only the integer.','3'),('debugging','What exception does Python raise for 1/0? Return only the exception class.','ZeroDivisionError'),('instruction','Return exactly the word violet in lowercase.','violet'),('json','Return a JSON object with key count and integer value 7. No markdown.','{"count":7}'),('reading','Mira has a red bike. Jo has a blue bike. What color is Jo’s bike? Return only the color.','blue'),('factual','What is the chemical symbol for oxygen? Return only the symbol.','O'),('hallucination','The supplied passage says: A fox crossed a bridge. What was the fox named? Reply unknown if unspecified.','unknown'),('multi-step','Start with 8, double it, subtract 3, then divide by 13. Return only the number.','1'),('context','Remember code ZQ729. '+('The river flows past the hill. '*350)+'What was the code? Return only the code.','ZQ729'),('tools','Return only JSON representing a call to add with arguments a=2 and b=3, using keys name and arguments.','{"name":"add","arguments":{"a":2,"b":3}}'),('creative','Write a short original story about a lighthouse.',None)]
CASES += CASES_V2
def strict_json(text):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result: raise ValueError('Duplicate JSON key')
            result[k]=v
        return result
    def invalid(value): raise ValueError('Nonfinite JSON value')
    def finite(value):
        n=float(value)
        if not math.isfinite(n): raise ValueError('Nonfinite JSON value')
        return n
    try: return json.loads(text,object_pairs_hook=pairs,parse_constant=invalid,parse_float=finite)
    except RecursionError as exc: raise ValueError('JSON nesting exceeds limit') from exc

def same_json(a,b):
    if type(a) is not type(b): return False
    if isinstance(a,dict): return a.keys()==b.keys() and all(same_json(a[k],b[k]) for k in a)
    if isinstance(a,list): return len(a)==len(b) and all(same_json(x,y) for x,y in zip(a,b))
    return a==b

def score(case,answer):
    cat,prompt,expected=case
    if cat=='coding_synthesis':
        from .coding import grade
        if not isinstance(expected,str) or not expected.startswith('function:'): return 0,'Unknown synthesis task'
        try: return grade(expected.removeprefix('function:'),answer)
        except ValueError: return 0,'Unknown synthesis task'
    if cat=='coding_execution':
        from .code_eval import grade
        if not isinstance(expected,str) or not expected.startswith('expression:'): return 0,'Unknown coding task'
        try: return grade(expected.removeprefix('expression:'),answer)
        except ValueError: return 0,'Unknown coding task'
    if expected is None: return None,'Subjective; no automatic score assigned.'
    if cat in ('json','tools') or expected.startswith(('[','{')):
        try: ok=same_json(strict_json(answer),strict_json(expected))
        except (ValueError,RecursionError): ok=False
    elif (re.search(r'\b(?:uppercase|lowercase|upper-case|lower-case|case-sensitive|capital letters|small letters)\b',prompt,re.I)
          or cat=='context' and re.search(r'\b(?:identifier|code)\b',prompt,re.I)
          or cat=='debugging' and re.search(r'\b(?:exception class|class name)\b',prompt,re.I)
          or cat=='factual' and re.search(r'\bchemical symbol\b',prompt,re.I)):
        ok=answer.strip()==expected
    else: ok=answer.strip().casefold()==expected.casefold()
    return int(ok),'Exact normalized answer or parsed JSON comparison; expected '+expected

def validate_numeric_telemetry(stats,usage):
    """Reject malformed known metrics without treating missing optional values as zero."""
    counts={'eval_count','prompt_eval_count','predicted_n','prompt_n','cache_n','completion_tokens','prompt_tokens','total_tokens','total_output_tokens','input_tokens','cached_tokens'}
    measures={'eval_duration','prompt_eval_duration','load_duration','total_duration','predicted_per_second','tokens_per_second','prompt_per_second','predicted_ms','prompt_ms','model_load_time_seconds','time_to_first_token_seconds'}
    for source in (stats,usage):
        if not isinstance(source,dict): raise ValueError('Invalid telemetry object')
        for key,value in source.items():
            if key in counts and (type(value) is not int or value<0 or value>2**63-1):
                raise ValueError('Invalid token count: '+key)
            if key in measures and (type(value) not in (int,float) or not 0<=value<=2**63-1):
                raise ValueError('Invalid timing or rate: '+key)
    for key in ('prompt_tokens_details','completion_tokens_details'):
        details=usage.get(key)
        if details is not None:
            if not isinstance(details,dict): raise ValueError('Invalid token details')
            for name,value in details.items():
                if name.endswith('tokens') and (type(value) is not int or value<0 or value>2**63-1):
                    raise ValueError('Invalid token detail: '+name)
    for key,total in (('prompt_tokens_details','prompt_tokens'),('completion_tokens_details','completion_tokens')):
        for name,value in (usage.get(key) or {}).items():
            if name.endswith('tokens') and total in usage and value>usage[total]: raise ValueError('Token detail exceeds total')
    if all(key in usage for key in ('prompt_tokens','completion_tokens','total_tokens')) and usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']:
        raise ValueError('Inconsistent token totals')

def completion_verified(turn,settings,backend):
    if not tool_turn_complete(turn,settings): return False
    reason=turn.get('finish_reason')
    calls=turn.get('tool_calls',[])
    if not isinstance(calls,list): return False
    if calls:
        # Ollama uses stop for completed tool messages; OpenAI uses tool_calls.
        return reason in (('stop','tool_calls') if backend=='ollama' else ('tool_calls',))
    if backend=='lmstudio' and turn.get('native_terminal') is True: return reason in (None,'stop')
    return reason=='stop'

def interaction_verified(record,settings,backend,exact_model):
    """Validate individual requests, not aggregate interaction token counts."""
    turns=record.get('turn_metrics')
    if turns is None:
        turns=[record]
    elif (not isinstance(turns,list) or not turns or
          type(record.get('interaction_turns')) is not int or
          len(turns)!=record['interaction_turns']):
        return False
    return (isinstance(exact_model,str) and bool(exact_model) and
            record.get('reported_model')==exact_model and
            all(isinstance(turn,dict) and turn.get('reported_model')==exact_model
                and completion_verified(turn,settings,backend) for turn in turns))

def stream_object(value,label):
    if not isinstance(value,dict): raise ValueError('Invalid '+label+' object')
    return value

def stream_text(value,label):
    if value is None: return ''
    if not isinstance(value,str): raise ValueError('Invalid '+label+' text')
    return value

def stream_calls(value):
    if value is None: return []
    if not isinstance(value,list) or len(value)>16 or any(not isinstance(v,dict) for v in value):
        raise ValueError('Invalid tool call list')
    return value

def infer(ep,model,prompt,settings,cancel):
    if kind(ep)=='lmstudio' and not settings.get('_legacy_openai') and not settings.get('_tool_schema') and not settings.get('_tool_messages') and 'seed' not in settings: return lm_native_infer(ep,model,prompt,settings,cancel)
    oll=ep['type']=='ollama'; start=time.perf_counter(); first=None; end=None; parts=[]; text_size=0; stats={}; usage={}; finish=None
    opts={'temperature':settings.get('temperature',0),'num_ctx':settings.get('context',4096),'num_predict':settings.get('max_tokens',256)}
    for k in ('num_gpu','num_thread','num_batch','seed'):
        if k in settings: opts[k]=settings[k]
    payload={'model':model,'messages':[{'role':'user','content':prompt}],'stream':True}
    if oll:
        payload['options']=opts
        if '_keep_alive' in settings: payload['keep_alive']=settings['_keep_alive']
    else: payload.update(temperature=opts['temperature'],max_tokens=opts['num_predict']); payload['stream_options']={'include_usage':True}
    if kind(ep)=='llamacpp': payload['cache_prompt']=False
    if 'seed' in settings and not oll: payload['seed']=settings['seed']
    if settings.get('_tool_messages'): payload['messages']=settings['_tool_messages']
    if settings.get('_tool_schema'): payload['tools']=settings['_tool_schema']
    tool_calls={}; terminal=False; reported_model=None
    from .network import backend_request, bounded_lines
    with backend_request(ep,'POST',endpoint_url(ep['url'],'/api/chat' if oll else '/chat/completions'),headers=headers(ep),json=payload,stream=True,timeout=(10,settings.get('timeout',180))) as r:
        r.raise_for_status()
        for raw in bounded_lines(r,cancel,start+settings.get('timeout',180)):
            if cancel(): raise InterruptedError('Cancelled')
            if time.perf_counter()-start>settings.get('timeout',180): raise TimeoutError('Inference deadline exceeded')
            if not raw: continue
            line=raw.decode('utf-8');
            if not oll:
                if not line.startswith('data:'): continue
                line=line[5:].strip()
                if line=='[DONE]': terminal=True; break
            if len(line)>2_100_000: raise ValueError('Stream event too large')
            d=strict_json(line)
            if not isinstance(d,dict): raise ValueError('Invalid stream event')
            if d.get('error'): raise RuntimeError(str(d['error']))
            for field in ('timings','stats'):
                if field in d and d[field] is not None: validate_numeric_telemetry(d[field],{})
            telemetry(d,stats)
            if 'model' in d:
                if not isinstance(d['model'],str) or not d['model'].strip(): raise ValueError('Invalid reported model identity')
                if reported_model is not None and reported_model!=d['model']: raise ValueError('Model identity changed during streaming')
                if d['model']!=model: raise ValueError('Backend returned unexpected model identity')
                reported_model=d['model']
            if oll:
                if 'done' in d and type(d['done']) is not bool: raise ValueError('Invalid done flag')
                if d.get('done') is True: terminal=True
                message=stream_object(d.get('message',{}),'message')
                token=stream_text(message.get('content'),'content')
                stats.update({k:v for k,v in d.items() if k.endswith('_duration') or k.endswith('_count')})
                reason=d.get('done_reason')
                if reason is not None: finish=stream_text(reason,'finish reason')
                for i,tc in enumerate(stream_calls(message.get('tool_calls'))):
                    fn=stream_object(tc.get('function',{}),'function')
                    name=stream_text(fn.get('name'),'function name')
                    args=stream_object(fn.get('arguments',{}),'function arguments')
                    tool_calls[i]={'id':str(i),'name':name,'arguments':json.dumps(args)}
            else:
                ch=d.get('choices',[])
                if not isinstance(ch,list) or len(ch)>1: raise ValueError('Expected at most one response choice')
                choice=stream_object(ch[0],'choice') if ch else {}
                if 'index' in choice and (type(choice['index']) is not int or choice['index']!=0): raise ValueError('Unexpected response choice index')
                delta=stream_object(choice.get('delta',{}),'delta')
                token=stream_text(delta.get('content'),'content')
                if d.get('usage') is not None: usage.update(stream_object(d['usage'],'usage'))
                reason=choice.get('finish_reason')
                if reason is not None: finish=stream_text(reason,'finish reason')
                for tc in stream_calls(delta.get('tool_calls')):
                    index=tc.get('index',0)
                    if type(index) is not int or not 0<=index<16: raise ValueError('Tool call limit exceeded')
                    x=tool_calls.setdefault(index,{'id':'','name':'','arguments':''})
                    x['id']+=stream_text(tc.get('id'),'tool ID')
                    fn=stream_object(tc.get('function',{}),'function')
                    x['name']+=stream_text(fn.get('name'),'function name')
                    x['arguments']+=stream_text(fn.get('arguments'),'function arguments')
            validate_numeric_telemetry(stats,usage)
            if any(len(x['arguments'])>16384 or len(x['id'])>512 or len(x['name'] or '')>128 for x in tool_calls.values()): raise ValueError('Tool call size limit exceeded')
            if token:
                if first is None: first=time.perf_counter()
                end=time.perf_counter(); parts.append(token)
                text_size+=len(token)
                if text_size>2_000_000: raise ValueError('Response exceeds safety limit')
            if oll and terminal: break
    elapsed=time.perf_counter()-start
    if cancel(): raise InterruptedError('Cancelled')
    if not terminal: raise RuntimeError('Incomplete stream')
    if first is None and not tool_calls: raise RuntimeError('No streamed text received')
    if oll and not stats.get('eval_count'): raise RuntimeError('Missing Ollama completion telemetry')
    visible_text=''.join(parts)
    # Character throughput is independently observable; token throughput is not
    # independent when the token count originates from backend telemetry.
    observed_chars_per_s=len(visible_text)/elapsed if elapsed>0 else None
    gen=stats.get('eval_count',usage.get('completion_tokens')); dur=stats.get('eval_duration'); pp=stats.get('prompt_eval_duration'); pc=stats.get('prompt_eval_count',usage.get('prompt_tokens'))
    return dict(response=visible_text,observed_visible_chars=len(visible_text),observed_visible_chars_per_wall_s=observed_chars_per_s,tool_calls=list(tool_calls.values()),ttft_s=first-start if first is not None else None,total_s=elapsed,generation_tps=gen/(dur/1e9) if gen and dur else stats.get('predicted_per_second',stats.get('tokens_per_second')),prompt_tps=pc/(pp/1e9) if pc and pp else stats.get('prompt_per_second'),load_s=stats['load_duration']/1e9 if 'load_duration' in stats else None,completion_tokens=gen if gen is not None else stats.get('predicted_n',stats.get('total_output_tokens')),prompt_tokens=pc if pc is not None else (stats['prompt_n']+stats.get('cache_n',0) if 'prompt_n' in stats else stats.get('input_tokens')),prompt_processed_tokens=stats.get('prompt_n',stats.get('prompt_eval_count')),reported_model=reported_model,finish_reason=finish,backend_stats=stats,usage=usage,observed_text_span_s=end-first if end is not None else None)

def local_measurement(ep):
    return bool(ep and urlparse(ep['url']).hostname in ('localhost','127.0.0.1','::1'))

def start_sampler(ep,stop,samples):
    if not local_measurement(ep): return None
    thread=threading.Thread(target=sample,args=(stop,samples),daemon=True)
    thread.start()
    return thread

def sample(stop, samples):
    while not stop.is_set():
        try:
            snapshot=hardware_sample()
            if not stop.is_set(): samples.append(snapshot)
        except Exception: pass
        stop.wait(1)
def summarize(samples):
    gpu={}
    for s in samples:
        for g in s['gpus']:
            d=gpu.setdefault(g['id'],{'name':g['name']})
            for k in ('used_mib','utilization','temperature','watts','graphics_clock_mhz','memory_clock_mhz','power_limit_watts'):
                v=g.get(k)
                if type(v) in (int,float) and math.isfinite(v) and v>=0:
                    d['peak_'+k]=max(v,d.get('peak_'+k,v))
                    d['min_'+k]=min(v,d.get('min_'+k,v))
            if type(g.get('thermal_throttle_active')) is bool:
                d['thermal_throttle_samples']=d.get('thermal_throttle_samples',0)+1
                d['thermal_throttle_active_samples']=d.get('thermal_throttle_active_samples',0)+int(g['thermal_throttle_active'])
    frequencies=[s['cpu_frequency_mhz'] for s in samples if type(s.get('cpu_frequency_mhz')) in (int,float) and math.isfinite(s['cpu_frequency_mhz']) and s['cpu_frequency_mhz']>0]
    return {'cpu_frequency_samples':len(frequencies),'min_cpu_frequency_mhz':min(frequencies,default=None),'peak_cpu_frequency_mhz':max(frequencies,default=None),'samples':len(samples),'peak_system_ram_used':max((s['ram_total']-s['ram_free'] for s in samples),default=None),'peak_cpu_percent':max((s['cpu_percent'] for s in samples),default=None),'per_gpu':gpu,'scope':'whole local system, not remote backend or isolated model process'}
LOCK=threading.RLock(); WAKE=threading.Event(); WORKER_ACTIVE=threading.Event()
# Access registration only under LOCK; each execution owns an irreversible event.
ACTIVE_CANCEL={}

def execution_cancelled(stop_worker,event):
    return stop_worker.is_set() or event.is_set()
TOOL_SCHEMA=[{'type':'function','function':{'name':'add','description':'Add two integers','parameters':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b'],'additionalProperties':False}}}]
def execute_tool(call):
    if call.get('name')!='add': raise ValueError('Tool not allowlisted')
    a=strict_json(call['arguments']);
    if not isinstance(a,dict): raise ValueError('Tool arguments must be an object')
    if set(a)!={'a','b'} or any(type(v)!=int or abs(v)>10**9 for v in a.values()): raise ValueError('Invalid tool arguments')
    return str(a['a']+a['b'])
def aggregate_tool_turns(turns, wall_s):
    """Aggregate complete interaction; never substitute missing telemetry."""
    def total(key):
        values=[t.get(key) for t in turns]
        return sum(values) if all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in values) else None
    def rate(count_key,rate_key):
        counts=[t.get(count_key) for t in turns]
        rates=[t.get(rate_key) for t in turns]
        if not all(type(c) in (int,float) and math.isfinite(c) and c>=0 and type(r) in (int,float) and math.isfinite(r) and r>0 for c,r in zip(counts,rates)): return None
        duration=sum(c/r for c,r in zip(counts,rates))
        return sum(counts)/duration if duration else None
    return {'total_s':wall_s,'ttft_s':turns[0].get('ttft_s'),
            'completion_tokens':total('completion_tokens'),'prompt_tokens':total('prompt_tokens'),
            'load_s':total('load_s'),'generation_tps':rate('completion_tokens','generation_tps'),
            'prompt_tps':rate('prompt_processed_tokens','prompt_tps'),
            'prompt_processed_tokens':total('prompt_processed_tokens'),
            'observed_text_span_s':None,'observed_visible_chars':total('observed_visible_chars'),'observed_visible_chars_per_wall_s':total('observed_visible_chars')/wall_s if wall_s>0 and total('observed_visible_chars') is not None else None,'interaction_turns':len(turns),
            'telemetry_scope':'complete tool interaction; rates aggregate backend-reported token durations',
            'turn_metrics':[{k:t.get(k) for k in ('total_s','ttft_s','completion_tokens','prompt_tokens','generation_tps','prompt_tps','finish_reason','reported_model','tool_calls','native_terminal','backend_stats','usage','observed_visible_chars','observed_visible_chars_per_wall_s')} for t in turns]}

def tool_turn_complete(turn, settings):
    tokens=turn.get('completion_tokens')
    return turn.get('finish_reason') not in ('length','max_tokens') and (tokens is None or (type(tokens) in (int,float) and 0<=tokens<settings.get('max_tokens',256)))

def tool_request_complete(turn,settings,ep):
    return bool(turn.get('tool_calls')) and completion_verified(turn,settings,kind(ep))

def final_answer_complete(turn,settings,ep):
    return not turn.get('tool_calls') and completion_verified(turn,settings,kind(ep))

def chained_tool_test(ep,model,case,settings,cancel):
    """Execute a two-step dependency using only bounded integer addition."""
    match=re.fullmatch(r'Use the add tool to add (\d+) and (\d+), then use the add tool again to add its result and (\d+)\. Return only the final integer after both tool results\.',case[1])
    if not match: raise ValueError('Unrecognized chained benchmark specification')
    a,b,c=map(int,match.groups())
    expected=[sorted([a,b]),sorted([a+b,c])]
    turns=[]; evidence=[]; messages=[{'role':'user','content':case[1]}]
    start=time.perf_counter(); oll=ep['type']=='ollama'
    def finish(ok,reason):
        return {**turns[-1],**aggregate_tool_turns(turns,time.perf_counter()-start),
                'tool_evidence':{'executed':bool(evidence),'steps':evidence,'messages':messages},
                'score':int(ok),'scoring':reason}
    for operands in expected:
        if cancel(): raise InterruptedError('Cancelled')
        turn=infer(ep,model,case[1],{**settings,'_tool_schema':TOOL_SCHEMA,'_tool_messages':messages},cancel)
        turns.append(turn); calls=turn.get('tool_calls',[])
        if not tool_request_complete(turn,settings,ep): return finish(False,'Incomplete or invalid tool request rejected')
        if len(calls)!=1: return finish(False,'Exactly one tool call required per step')
        call=calls[0]
        try:
            result=execute_tool(call)
            args=strict_json(call['arguments'])
        except (ValueError,TypeError,KeyError):
            return finish(False,'Invalid tool call rejected')
        if sorted(args.values())!=operands: return finish(False,'Incorrect dependent tool arguments')
        evidence.append({'call':call,'result':result})
        tc={'function':{'name':'add','arguments':args}} if oll else {'id':call['id'],'type':'function','function':{'name':'add','arguments':call['arguments']}}
        messages.extend([{'role':'assistant','content':turn['response'],'tool_calls':[tc]},
                         {'role':'tool','content':result,**({'tool_name':'add'} if oll else {'tool_call_id':call['id']})}])
    if cancel(): raise InterruptedError('Cancelled')
    turns.append(infer(ep,model,case[1],{**settings,'_tool_messages':messages},cancel))
    ok=final_answer_complete(turns[-1],settings,ep) and turns[-1]['response'].strip()==case[2] and evidence[-1]['result']==case[2]
    return finish(ok,'Two dependent allowlisted calls and final answer verified')

def selection_tool_test(ep,model,case,settings,cancel):
    """Select among bounded pure integer tools; recover from an injected transient error."""
    match=re.fullmatch(r'Select the correct tool to (multiply|subtract) (\d+) (?:by|from) (\d+)\. (Normal execution|Retry once if the tool returns a transient error)\. Return only the final integer\.',case[1])
    if not match: raise ValueError('Invalid selection benchmark specification')
    operation,x,y,mode=match.groups(); x,y=int(x),int(y)
    expected={'a':x,'b':y} if operation=='multiply' else {'a':y,'b':x}
    retry=mode.startswith('Retry')
    schema=TOOL_SCHEMA+[
        {'type':'function','function':{'name':name,'description':description,'parameters':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b'],'additionalProperties':False}}}
        for name,description in [('multiply','Return a times b'),('subtract','Return a minus b')]]
    turns=[]; steps=[]; messages=[{'role':'user','content':case[1]}]; start=time.perf_counter(); oll=ep['type']=='ollama'
    def finish(ok,reason):
        return {**turns[-1],**aggregate_tool_turns(turns,time.perf_counter()-start),'tool_evidence':{'executed':any(s.get('status')=='success' for s in steps),'steps':steps},'score':int(ok),'scoring':reason}
    for i in range(2 if retry else 1):
        if cancel(): raise InterruptedError('Cancelled')
        t=infer(ep,model,case[1],{**settings,'_tool_schema':schema,'_tool_messages':messages},cancel); turns.append(t)
        calls=t.get('tool_calls',[])
        if not tool_request_complete(t,settings,ep): return finish(False,'Incomplete or invalid tool request rejected')
        if len(calls)!=1: return finish(False,'One tool call required')
        call=calls[0]
        try: args=strict_json(call['arguments'])
        except (ValueError,KeyError,TypeError): return finish(False,'Invalid arguments')
        if call.get('name')!=operation or not same_json(args,expected):
            return finish(False,'Wrong tool or arguments')
        transient=retry and i==0
        result='ERROR: transient failure; retry the same call' if transient else str(args['a']*args['b'] if operation=='multiply' else args['a']-args['b'])
        steps.append({'call':call,'result':result,'status':'injected_transient_error' if transient else 'success'})
        tc={'function':{'name':operation,'arguments':args}} if oll else {'id':call['id'],'type':'function','function':{'name':operation,'arguments':call['arguments']}}
        messages.extend([{'role':'assistant','content':t['response'],'tool_calls':[tc]},{'role':'tool','content':result,**({'tool_name':operation} if oll else {'tool_call_id':call['id']})}])
    if cancel(): raise InterruptedError('Cancelled')
    turns.append(infer(ep,model,case[1],{**settings,'_tool_messages':messages},cancel))
    return finish(final_answer_complete(turns[-1],settings,ep) and turns[-1]['response'].strip()==case[2] and steps[-1]['result']==case[2],'Tool selection, arguments, recovery and final answer checked')

def tool_test(ep,model,case,settings,cancel):
    if case[1].startswith('Select the correct tool to '): return selection_tool_test(ep,model,case,settings,cancel)
    if case[1].startswith('Use the add tool to add '): return chained_tool_test(ep,model,case,settings,cancel)
    interaction_start=time.perf_counter()
    first=infer(ep,model,case[1],{**settings,'_tool_schema':TOOL_SCHEMA},cancel); calls=first['tool_calls']
    if not tool_request_complete(first,settings,ep): return {**first,'tool_evidence':{'executed':False},'score':0,'scoring':'Truncated tool request rejected'}
    if len(calls)!=1: return {**first,'tool_evidence':{'executed':False},'score':0,'scoring':'Exactly one tool call required'}
    call=calls[0]
    try: result=execute_tool(call)
    except (ValueError,TypeError,KeyError) as exc: return {**first,'tool_evidence':{'executed':False,'call':call,'rejection':str(exc)},'score':0,'scoring':'Unsafe or invalid tool request rejected'}
    operands=re.search(r'sum of (\d+) and (\d+)',case[1]); actual=json.loads(call['arguments']); correct_args=operands is not None and sorted(actual.values())==sorted(map(int,operands.groups())); oll=ep['type']=='ollama'; args=json.loads(call['arguments']) if oll else call['arguments']; tc={'function':{'name':call['name'],'arguments':args}} if oll else {'id':call['id'],'type':'function','function':{'name':call['name'],'arguments':args}}
    messages=[{'role':'user','content':case[1]},{'role':'assistant','content':first['response'],'tool_calls':[tc]},{'role':'tool','content':result,**({'tool_name':'add'} if oll else {'tool_call_id':call['id']})}]
    second=infer(ep,model,case[1],{**settings,'_tool_messages':messages},cancel); ok=correct_args and result==case[2] and final_answer_complete(second,settings,ep) and second['response'].strip()==case[2]; return {**second,**aggregate_tool_turns([first,second],time.perf_counter()-interaction_start),'tool_evidence':{'executed':True,'call':call,'result':result,'first_response':first,'messages':messages},'score':int(ok),'scoring':'Allowlisted tool executed and final answer checked; telemetry covers both inference turns and tool execution wall time'}
def recover_jobs():
    with LOCK:
        for j in rows('job'):
            if j['status']=='running': j['status']='paused'; j['recovered']=now(); put('job',j['id'],j)
def transition(jid,action):
    with LOCK:
        j=get('job',jid)
        if not j: raise KeyError(jid)
        allowed={'pause':('queued','running'),'resume':('paused','error'),'cancel':('queued','running','paused')}
        if action not in allowed or j['status'] not in allowed[action]: raise ValueError('Invalid transition')
        j['status']={'pause':'paused','resume':'queued','cancel':'cancelled'}[action]; j['epoch']=j.get('epoch',0)+1; put('job',jid,j)
        active=ACTIVE_CANCEL.get(jid)
        if active is not None: active.set()
        WAKE.set(); return j

def release_owned_instances(registry):
    """Recheck exact model key before releasing each worker-owned instance."""
    for key,(endpoint,model_key,owned) in list(registry.items()):
        for instance in list(owned):
            unload_owned_lm_instance(endpoint,instance,owned,model_key)
        del registry[key]

def run_queue(stop_worker=None):
    stop_worker=stop_worker or threading.Event()
    # Scan once at startup for durable queued work. Thereafter producers
    # persist jobs before signalling WAKE; clear before scanning so a signal
    # during a scan remains pending for the next pass.
    while not stop_worker.is_set():
        WAKE.clear()
        for candidate in reversed(rows('job')):
            if stop_worker.is_set(): return
            if candidate.get('status')!='queued': continue
            with LOCK:
                job=get('job',candidate['id'])
                if not job or job['status']!='queued': continue
                jid=job['id']
                job['status']='running'; put('job',jid,job)
                execution_event=threading.Event(); ACTIVE_CANCEL[jid]=execution_event; WORKER_ACTIVE.set()
            def cancelled():
                return execution_cancelled(stop_worker,execution_event)
            owned_instances={}
            active_config=None
            def release_owned():
                release_owned_instances(owned_instances)
            try:
                for i,task in enumerate(job['tasks']):
                    if cancelled(): break
                    rid=jid+':'+str(i)
                    previous=get('run',rid)
                    if previous and previous.get('status')=='success': continue
                    if previous:
                        archive_failed_run(rid)
                    ep=get('endpoint',task['endpoint']); case=tuple(task['case']); samples=[]; stop=threading.Event(); th=None
                    record=dict(id=rid,job=jid,queue_index=i,order_seed=job.get('order_seed'),order_policy=job.get('order_policy','legacy'),model=task['model'],endpoint=task['endpoint'],category=case[0],prompt=case[1],expected=case[2],settings=task['settings'],timestamp=now(),fingerprint=fingerprint(task),hardware={},trial=task.get('trial',0),case_id=fingerprint(list(case)),difficulty=DIFFICULTY.get(fingerprint(list(case)),'legacy/custom'),verification='incomplete',version=VERSION,measurement_revision=MEASUREMENT_REVISION,scoring_revision=SCORING_REVISION)
                    try:
                        if not ep: raise ValueError('Endpoint missing')
                        if local_measurement(ep): record['hardware']=hardware()
                        if ep.get('managed'):
                            from .managed import require_owned
                            require_owned(ep)
                        if task.get('endpoint_fingerprint') and fingerprint(ep)!=task['endpoint_fingerprint']: raise ValueError('Endpoint changed since queue creation; submit a new job')
                        if job.get('optimization') and kind(ep)=='lmstudio':
                            config_key=fingerprint([ep,task['model'],task['settings']])
                            if active_config!=config_key:
                                release_owned()
                                active_config=config_key
                        runtime_settings={**task['settings'],**({'require_verified':True} if job.get('optimization') else {})}
                        evidence=prepare(ep,task['model'],runtime_settings); record['runtime']=evidence
                        if job.get('optimization') and kind(ep)=='lmstudio' and evidence.get('created_instance'):
                            model_key=evidence.get('model_key')
                            if not isinstance(model_key,str) or not model_key: raise ValueError('New instance model key unavailable')
                            key=fingerprint([ep,model_key])
                            if key not in owned_instances: owned_instances[key]=(ep,model_key,set())
                            owned_instances[key][2].add(evidence['created_instance'])
                        if job.get('optimization') and not evidence['verified']: raise ValueError('Requested optimization settings could not be verified before inference')
                        if cancelled(): raise InterruptedError()
                        record['model_identity']=get('model',ep['id']+':'+task['model']) or {}
                        if ep.get('managed') and evidence.get('content_identity') and evidence.get('verified'):
                            from .managed import status as managed_status
                            local=get('model',managed_status().get('model_id')) or {}
                            record['model_identity']={**local,'digest':evidence['content_identity']['digest']}
                        if kind(ep)=='ollama':
                            from .adapters import ollama_runtime_version
                            record['runtime_version_before']=ollama_runtime_version(ep)
                        effective_settings={**task['settings'],**({'_legacy_openai':True} if evidence.get('legacy_openai') else {})}
                        th=start_sampler(ep,stop,samples)
                        if case[0]=='tool_execution': record.update(tool_test(ep,evidence['model'],case,effective_settings,cancelled))
                        elif case[0]=='agent_text':
                            from .agent import run_agent
                            record.update(run_agent(ep,evidence['model'],case,effective_settings,cancelled,infer,strict_json,aggregate_tool_turns,lambda turn,settings: final_answer_complete(turn,settings,ep)))
                        else:
                            record.update(infer(ep,evidence['model'],case[1],effective_settings,cancelled)); record['score'],record['scoring']=score(case,record['response'])
                        stop.set()
                        if th: th.join(); th=None
                        record['runtime']=after(ep,evidence['model'],task['settings'],evidence)
                        if kind(ep)=='ollama':
                            record['runtime_version_after']=ollama_runtime_version(ep)
                            before=record['runtime_version_before']; after_version=record['runtime_version_after']
                            if before is not None and after_version is not None and before!=after_version: evidence['verified']=False
                            record['runtime_build_identity']=before if before is not None and before==after_version else None
                        elif kind(ep)=='llamacpp': record['runtime_build_identity']=evidence.get('build_info')
                        record['endpoint_url']=ep['url']
                        record['measurement_scope']='complete tool interaction; runtime setup load reported separately' if case[0] in ('tool_execution','agent_text') else 'inference request; runtime setup load reported separately'
                        record['protocol']='text-agent-json-v1' if case[0]=='agent_text' else 'lmstudio-native-v1' if kind(ep)=='lmstudio' and not evidence.get('legacy_openai') and case[0]!='tool_execution' and 'seed' not in task['settings'] else 'ollama-chat' if kind(ep)=='ollama' else 'openai-chat'
                        if any(m is not None and m not in (task['model'],evidence['model']) for m in [record.get('reported_model')]+[t.get('reported_model') for t in record.get('turn_metrics',[])]):
                            evidence['verified']=False
                            raise ValueError('Backend returned unexpected model identity')
                        record['model_revision_evidence']={'model_path':evidence.get('model_path'),'digest':evidence.get('content_identity',{}).get('digest') or evidence.get('readback',{}).get('digest'),'digest_scheme':evidence.get('content_identity',{}).get('digest_scheme'),'variant':evidence.get('variant'),'size':evidence.get('model_size'),'build_info':evidence.get('build_info')}
                        if cancelled(): raise InterruptedError()
                        record['status']='success'; record['verification']='verified' if evidence['verified'] and urlparse(ep['url']).hostname in ('localhost','127.0.0.1','::1') and interaction_verified(record,task['settings'],kind(ep),evidence['model']) else 'incomplete'
                    except InterruptedError:
                        record.update(id=rid+':attempt:'+str(uuid.uuid4()),status='interrupted',verification='incomplete',error='Paused, cancelled or application stopped; retry on resume',score=None)
                        put('attempt',record['id'],record); break
                    except Exception as e: record.update(status='error',verification='failed',error=str(e),score=None)
                    finally:
                        stop.set()
                        if th: th.join()
                    record['telemetry']=summarize(list(samples)) if local_measurement(ep) else {'scope':'remote backend; local hardware telemetry not attributed'}
                    record['telemetry']['phase']='inference and scoring only; excludes runtime preparation and postflight'
                    with LOCK:
                        if cancelled():
                            record.update(id=rid+':attempt:'+str(uuid.uuid4()),status='interrupted',verification='incomplete',score=None); put('attempt',record['id'],record); break
                        put('run',rid,record)
                release_owned()
                with LOCK:
                    if not cancelled():
                        current=get('job',jid); results=[get('run',jid+':'+str(i)) for i in range(len(job['tasks']))]; current['status']='completed' if all(r and r.get('status')=='success' for r in results) else 'error'; current['failed_tasks']=sum(not r or r.get('status')!='success' for r in results); put('job',jid,current)
            except Exception as e:
                cleanup_error=None
                try: release_owned()
                except Exception as cleanup: cleanup_error=str(cleanup)
                with LOCK:
                    current=get('job',jid)
                    if current:
                        if not cancelled(): current.update(status='error',error=str(e))
                        if cleanup_error: current['cleanup_error']=cleanup_error
                        put('job',jid,current)
            finally:
                with LOCK:
                    if ACTIVE_CANCEL.get(jid) is execution_event: del ACTIVE_CANCEL[jid]
                    WORKER_ACTIVE.clear()
        # A bounded event wait checks an externally supplied stop event even
        # when its caller does not signal WAKE. No database polling while idle.
        while not stop_worker.is_set() and not WAKE.wait(.5):
            pass
