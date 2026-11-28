"""Deterministic text-only agent tasks, with isolated in-memory tools."""
import json
import re
import time

def agent_cases():
    for i in range(1,13):
        left=f'record_{i:02d}_a'; right=f'record_{i:02d}_b'
        yield ('agent_text',f'Retrieve the two records {left} and {right}, add their values with the add tool, and report the result.',str(i*13+i*7+3),'medium' if i<=6 else 'hard')

def run_agent(ep,model,case,settings,cancel,infer,strict_json,aggregate,complete):
    match=re.fullmatch(r'Retrieve the two records record_(\d{2})_a and record_(\d{2})_b, add their values with the add tool, and report the result\.',case[1])
    if not match or match[1]!=match[2] or not 1<=int(match[1])<=12:
        raise ValueError('Unknown text agent task')
    i=int(match[1]); records={f'record_{i:02d}_a':i*13,f'record_{i:02d}_b':i*7+3}
    if case[2]!=str(sum(records.values())): raise ValueError('Invalid agent answer key')
    instruction=case[1]+'\nRespond with exactly one JSON object per turn. Tools: {"tool":"lookup","key":"record name"}, {"tool":"add","a":integer,"b":integer}, or {"final":integer}. Use both lookups and add before final. Tool results are supplied by the benchmark.'
    messages=[{'role':'user','content':instruction}]
    seen=set(); steps=[]; turns=[]; added=None; start=time.perf_counter()
    def finish(ok,reason):
        return {**turns[-1],**aggregate(turns,time.perf_counter()-start),
                'tool_evidence':{'executed':bool(steps),'protocol':'text-json','steps':steps},
                'score':int(ok),'scoring':reason}
    for _ in range(4):
        if cancel(): raise InterruptedError('Cancelled')
        turn=infer(ep,model,instruction,{**settings,'_tool_messages':messages},cancel); turns.append(turn)
        if not complete(turn,settings) or turn.get('tool_calls'): return finish(False,'Truncated or unexpected native tool response')
        raw=turn.get('response','')
        if not isinstance(raw,str) or len(raw)>4096: return finish(False,'Invalid agent response size')
        try: action=strict_json(raw)
        except (ValueError,TypeError): return finish(False,'Invalid JSON agent response')
        if not isinstance(action,dict): return finish(False,'Expected action object')
        if set(action)=={'final'}:
            ok=type(action['final']) is int and seen==set(records) and added is not None and action['final']==added==sum(records.values())
            return finish(ok,'Both lookups, dependent addition and final answer checked')
        if set(action)=={'tool','key'} and action['tool']=='lookup' and isinstance(action['key'],str) and action['key'] in records and action['key'] not in seen:
            key=action['key']; seen.add(key); result=records[key]
        elif set(action)=={'tool','a','b'} and action['tool']=='add' and all(type(action[k]) is int for k in ('a','b')) and seen==set(records) and added is None and sorted([action['a'],action['b']])==sorted(records.values()):
            added=action['a']+action['b']; result=added
        else: return finish(False,'Unknown, repeated or invalid dependent action rejected')
        steps.append({'action':action,'result':result})
        messages.extend([{'role':'assistant','content':raw},{'role':'user','content':'Tool result: '+json.dumps(result)+'. Respond with the next JSON action.'}])
    return finish(False,'Agent exhausted its four-turn budget')
