from .quantization import filename_quantization
"""Evidence-based additions; no synthetic production measurements."""
import re, math, statistics, csv, io
from .core import *
from .gguf import architecture, read_remote
GIB=2**30
PRECISION={'f32':4,'f16':2,'bf16':2,'q8_0':34/32,'q4_0':18/32}
TASK_CATEGORIES={'conversation':{'reading','instruction'},'assistant':{'instruction','context','tool_execution'},'coding':{'coding','debugging','coding_execution','coding_synthesis'},'math':{'math'},'science':{'math','logic','factual'},'creative':{'creative'},'tools':{'tool_execution','tools','json'},'agent':{'agent_text','tool_execution','multi-step','instruction'},'context':{'context'},'speed':set(),'intelligence':set()}
def kv_bytes(model, context, precision='f16'):
    a=model.get('architecture_config') or {}
    if not isinstance(a,dict): return None
    a=a.get('text_config',a)
    if not isinstance(a,dict): return None
    layers=a.get('num_hidden_layers'); heads=a.get('num_attention_heads'); hidden=a.get('hidden_size')
    kv=a.get('num_key_value_heads'); kv=heads if kv is None else kv
    dim=a.get('head_dim')
    if dim is None and type(hidden) is int and type(heads) is int and heads>0 and hidden%heads==0: dim=hidden//heads
    # MLA, recurrent and hybrid architectures need different formulas.
    typ=str(a.get('model_type',model.get('architecture',''))).lower()
    if any(x in typ for x in ('deepseek_v2','deepseek_v3','deepseek2','deepseek3','mamba','rwkv','jamba','qwen3_next','qwen3_5')) or a.get('kv_lora_rank') or a.get('layer_types') or a.get('sliding_window') and a.get('use_sliding_window',True): return None
    if not all(type(x) is int and 0<x<=2_000_000 for x in (layers,heads,kv,dim,context)) or precision not in PRECISION: return None
    if kv>heads or heads%kv: return None
    vdim=a.get('value_head_dim'); vdim=dim if vdim is None else vdim
    if type(vdim) is not int or not 0<vdim<=2_000_000: return None
    return math.ceil(layers*kv*(dim+vdim)*context*PRECISION[precision])
def hardware_key(h):
    return fingerprint({'cpu':h.get('cpu'),'architecture':h.get('architecture'),'cores':h.get('cores'),'threads':h.get('threads'),'ram':h.get('ram_total'),'gpus':sorted([(g.get('id'),g.get('total_mib'),g.get('name'),g.get('memory_scope'),g.get('shared_memory')) for g in h.get('gpus',[])],key=lambda x:str(x[0]))})
def layer_split_plan(weights, gpu_kv, layers, capacities):
    """Conservative equal-layer approximation, not an observed tensor allocation."""
    if type(layers) is not int or layers<=0: return None
    per_layer=math.ceil(weights/layers)+math.ceil(gpu_kv/layers)
    remaining=layers
    allocation=[0]*len(capacities)
    for i in sorted(range(len(capacities)),key=lambda i:capacities[i],reverse=True):
        count=min(remaining,capacities[i]//per_layer)
        allocation[i]=count*per_layer
        remaining-=count
    return allocation if remaining==0 else None

def hybrid_layer_plan(weights, kv, layers, capacities, ram, reserve, placement):
    """Estimate whole-layer CPU/GPU placement without pooling device memory.

    GPU KV placement uses a conservative single-device plan with all KV on that
    device; CPU KV placement permits multiple weight devices. Runtime layout
    and scratch requirements remain unverified.
    """
    if type(layers) is not int or layers<=0 or weights<=0: return None
    per_layer=math.ceil(weights/layers)
    candidates=[]
    if placement=='cpu':
        candidates.append((list(capacities),[0]*len(capacities),kv))
    elif placement=='gpu':
        for i,cap in enumerate(capacities):
            if cap>=kv:
                candidates.append(([cap-kv if j==i else 0 for j in range(len(capacities))],
                                   [kv if j==i else 0 for j in range(len(capacities))],0))
    for available,allocation,cpu_kv in candidates:
        remaining=layers
        for i in sorted(range(len(available)),key=lambda i:available[i],reverse=True):
            count=min(remaining,available[i]//per_layer)
            allocation[i]+=count*per_layer
            remaining-=count
        cpu=remaining*per_layer+cpu_kv+reserve
        if 0<remaining<layers and cpu<=ram:
            return {'gpu':allocation,'cpu_bytes':cpu,'cpu_layers':remaining}
    return None

def valid_capacity(value,maximum=2**63-1):
    return type(value) in (int,float) and 0<=value<=maximum

def model_context_limit(model,config):
    for value in (model.get('max_context'),config.get('max_position_embeddings')):
        if type(value) is int and 0<value<=2**63-1: return value
    return None

def estimate(m,h,context=4096,precision='f16',placement='gpu',fallback=None):
    kv=kv_bytes(m,context,precision); source='architecture estimate' if kv is not None else 'manual assumption' if fallback is not None else 'unknown'; kv=kv if kv is not None else fallback
    size=m.get('size')
    def dedicated(g):
        return not g.get('shared_memory') and not g.get('integrated')
    def usable(g):
        free=g.get('free_mib'); total=g.get('total_mib')
        return valid_capacity(free,(2**63-1)/2**20) and (total is None or valid_capacity(total,(2**63-1)/2**20) and free<=total)
    devices=[g for g in h['gpus'] if dedicated(g) and usable(g)]
    free=[int(g['free_mib']*2**20) for g in devices]
    ram=h.get('ram_free')
    ram_known=valid_capacity(ram) and (h.get('ram_total') is None or valid_capacity(h['ram_total']) and ram<=h['ram_total'])
    ram=ram if ram_known else None
    reserve=512*2**20
    need=None; label='Compatibility unknown'; plan=[]; split=None; hybrid=None; cfg=m.get('architecture_config') or {}; cfg=cfg if isinstance(cfg,dict) else {}; cfg=cfg.get('text_config',cfg); cfg=cfg if isinstance(cfg,dict) else {}
    if ram_known and valid_capacity(size) and size>0 and valid_capacity(kv) and not m.get('incomplete_shards') and not (m.get('sharded') and not m.get('files')):
        weights=math.ceil(size*1.1); gpu_kv=kv if placement=='gpu' else 0; cpu_kv=kv-gpu_kv; need=weights+kv+reserve
        capacities=[max(0,x-reserve) for x in free]; required=weights+gpu_kv
        if ram>=cpu_kv+reserve and any(x>=required for x in capacities): label='Full GPU compatible'; plan=[required if i==next(j for j,x in enumerate(capacities) if x>=required) else 0 for i in range(len(free))]
        elif ram>=cpu_kv+reserve and len(capacities)>1:
            split=layer_split_plan(weights,gpu_kv,cfg.get('num_hidden_layers'),capacities)
            if split is not None: label='Multi-GPU compatible'; plan=split
        if label=='Compatibility unknown':
            if ram>=need and (not capacities or not sum(capacities)): label='CPU compatible'
            elif capacities and (hybrid:=hybrid_layer_plan(weights,kv,cfg.get('num_hidden_layers'),capacities,ram,reserve,placement)) is not None: label='Hybrid CPU/GPU compatible'; plan=hybrid['gpu']
            elif ram>=need: label='CPU compatible'
            elif not any(dedicated(g) and not usable(g) for g in h['gpus']): label='Insufficient resources'
    max_ctx=model_context_limit(m,cfg)
    if max_ctx is not None and context>max_ctx: label='Insufficient resources'; plan=[]; hybrid=None; split=None
    return dict(model=m,classification=label,estimated_bytes=need,context=context,evidence={'weight_bytes':size,'kv_bytes':kv,'kv_source':source,'precision':precision,'placement':placement,'per_gpu_free_bytes':free,'per_gpu_ids':[g.get('id') for g in devices],'allocation_method':'whole-layer hybrid approximation' if hybrid is not None else 'equal-layer approximation' if split is not None else 'single-device estimate or unavailable','per_gpu_estimated_allocation':plan,'estimated_cpu_bytes':hybrid['cpu_bytes'] if hybrid is not None else None,'estimated_cpu_layers':hybrid['cpu_layers'] if hybrid is not None else None,'ram_free_bytes':ram,'reserve_per_device':reserve,'model_max_context':max_ctx},note='Estimate only; equal-layer estimates do not establish exact tensor placement, runtime support, scratch buffers or remote hardware capacity; explicitly shared-memory devices are excluded from dedicated VRAM totals.')
def managed_recommendation_models(models):
    """Add verified active managed identity to its local catalog row without persisting stale hashes."""
    from . import managed
    try:
        state=managed.status()
        if not state.get('running') or state.get('status')!='ready': return models
        ep=get('endpoint',managed.ENDPOINT)
        if not ep or not ep.get('managed'): return models
        exact=state.get('exact_model_id')
        if not exact: return models
        identity=managed.identity_for(ep,exact)
        if managed.status().get('generation')!=state.get('generation'): return models
    except (OSError,ValueError,RuntimeError): return models
    return [{**m,'recommendation_identity':{'name':exact,'endpoint':ep['id'],**identity}} if m.get('id')==state.get('model_id') and m.get('source')=='local-gguf' else m for m in models]

def recommendation_matches(model,group):
    from .rankings import strong_digest
    identity=model.get('recommendation_identity') or model
    revision=group.get('model_revision_evidence') or {}
    return (group.get('model')==identity.get('name') and group.get('endpoint')==identity.get('endpoint')
            and strong_digest(identity.get('digest')) and identity['digest']==revision.get('digest')
            and identity.get('digest_scheme')==revision.get('digest_scheme'))

def repeated_job_evidence(groups,cats):
    import statistics
    # Cohorts already require identical coverage and runtime settings.
    # Do not sum repeated case counts as if they were independent tasks.
    unique={}; conflicting=set()
    for g in groups:
        key=g['job']
        if key in unique and unique[key]!=g: conflicting.add(key)
        else: unique[key]=g
    for key in conflicting: unique.pop(key,None)
    counts=[]; accuracies=[]; speeds=[]
    for key in sorted(unique):
        g=unique[key]
        selected=[v for k,v in g['categories'].items() if not cats or k in cats]
        count=sum(v['unique_scored_cases'] for v in selected)
        counts.append(count)
        if count>=5 and all(v['case_macro_accuracy'] is not None for v in selected if v['unique_scored_cases']):
            accuracies.append(sum(v['case_macro_accuracy']*v['unique_scored_cases'] for v in selected if v['unique_scored_cases'])/count)
        if g['speed_samples']>=5 and g['generation_tps'] is not None:
            speeds.append(g['generation_tps'])
    n=len(unique)
    return (min(counts,default=0),statistics.mean(accuracies) if n and len(accuracies)==n else None,
            statistics.median(speeds) if n and len(speeds)==n else None,n)

def ranked_recommendations(models,h,runs,task,context,precision,placement,fallback,jobs=None):
    from .rankings import leaderboard_data
    groups=leaderboard_data(jobs or [],runs) if jobs else []
    candidates=[g for g in groups if g.get('ranking_eligible') and g.get('hardware')==hardware_key(h) and g.get('scored',0)>=5 and g['settings'].get('context',4096)==context and g['settings'].get('kv_precision','f16')==precision and g['settings'].get('kv_placement','gpu' if g['settings'].get('offload_kv_cache_to_gpu',True) else 'cpu')==placement]
    # Select one common comparison cohort by coverage, not by winning score.
    from collections import defaultdict
    cohorts=defaultdict(list)
    for g in candidates: cohorts[g['cohort']].append(g)
    common=max(cohorts.values(),key=lambda gs:(len({(g['endpoint'],g['model']) for g in gs}),min(g['scored'] for g in gs),gs[0]['cohort']),default=[])

    cats=TASK_CATEGORIES[task]; out=[]
    for m in models:
        r=estimate(m,h,context,precision,placement,fallback)
        raw_tags=m.get('tags')
        tags={t.lower() for t in raw_tags if isinstance(t,str)} if isinstance(raw_tags,(list,tuple)) else set()
        evidence=[]
        # Only explicit catalog tags, not name-based guesses.
        aliases={'coding':{'code','code-generation','text-to-code'},'math':{'math','mathematics'},'tools':{'tool-calling','function-calling'},'agent':{'agent','agentic'},'conversation':{'conversational','chat'},'assistant':{'conversational','chat'},'context':{'long-context'},'science':{'science'},'creative':{'creative-writing'}}
        matched=sorted(tags & aliases.get(task,set())); evidence.extend('Source tag: '+t for t in matched)
        eligible=[g for g in common if recommendation_matches(m,g)]
        # One vote per comparable job, not per fastest or highest-scoring run.
        count,acc,speed,job_count=repeated_job_evidence(eligible,cats)
        evidence.append(f'{count} comparable scored cases per job; mean job accuracy {acc}; {job_count} qualifying jobs' if count else 'No comparable digest-verified local evidence')
        if speed is not None: evidence.append(f'Median of job median reported generation speeds: {speed:.2f} tok/s')
        fit={'Full GPU compatible':4,'Multi-GPU compatible':3,'Hybrid CPU/GPU compatible':2,'CPU compatible':1,'Compatibility unknown':0,'Insufficient resources':-1}[r['classification']]
        size=m.get('size')
        known_size=valid_capacity(size) and size>0
        rank=(fit>=1, speed is not None if task=='speed' else acc is not None, (speed or 0) if task=='speed' else (acc or 0),len(matched),fit,known_size,-size if known_size else 0)
        r.update(workload=task,capability_evidence=evidence,local_accuracy=acc,local_speed=speed,local_cases=count,local_jobs=job_count); out.append((rank,r))
    return [r for _,r in sorted(out,key=lambda x:x[0],reverse=True)]

def group_shards(repo,detail,config=None):
    from urllib.parse import quote
    revision=detail.get('sha'); groups={}
    siblings=detail.get('siblings',[])
    if not isinstance(siblings,list) or len(siblings)>20000:
        raise ValueError('Invalid or oversized repository file listing')
    if any(not isinstance(f,dict) or not isinstance(f.get('rfilename'),str) for f in siblings):
        raise ValueError('Malformed repository file listing')
    conf=config or detail.get('config') or {}; card=detail.get('cardData') or {}
    conf=conf if isinstance(conf,dict) else {}; card=card if isinstance(card,dict) else {}
    tensors=detail.get('safetensors') or {}; tensors=tensors if isinstance(tensors,dict) else {}
    tags=detail.get('tags',[])
    tags=[t for t in tags if isinstance(t,str)] if isinstance(tags,list) else []
    timestamp=now()
    for f in siblings:
        name=f['rfilename']; match=re.search(r'-(\d{5})-of-(\d{5})\.gguf$',name,re.I)
        if not name.lower().endswith('.gguf') or 'mmproj' in name.lower().split('/')[-1]: continue
        key=name[:match.start()]+'.gguf' if match else name
        groups.setdefault(key,[]).append((f,int(match[1]) if match else 1,int(match[2]) if match else 1))
    result=[]
    for key,parts in groups.items():
        parts.sort(key=lambda x:x[1])
        count=parts[0][2]
        complete=count>0 and len(parts)==count and all(p[2]==count and p[1]==i for i,p in enumerate(parts,1))
        files=[]
        for f,_,_ in parts:
            name=f['rfilename']; files.append({'name':name,'size':f.get('size'),'sha256':(f.get('lfs') if isinstance(f.get('lfs'),dict) else {}).get('sha256'),'download_url':f'https://huggingface.co/{repo}/resolve/{quote(revision,safe="")}/{quote(name,safe="/")}' if revision else None})
        q=filename_quantization(key)
        size=sum(f['size'] for f in files) if complete and all(type(f['size']) is int and 0<f['size']<=2**63-1 for f in files) else None
        if size is not None and size>2**63-1: size=None
        result.append(dict(id='hf:'+repo+'/'+key,name=repo+'/'+key,source='huggingface',size=size,parameters=tensors.get('total'),architecture=conf.get('model_type'),architecture_config=conf,quantization=q,license=card.get('license'),tags=tags,url='https://huggingface.co/'+repo,download_url=files[0]['download_url'] if len(files)==1 and complete else None,files=files,revision=revision,verified=timestamp,installed=False,sharded=any(p[2]!=1 or p[1]!=1 for p in parts),incomplete_shards=not complete))
    return result

def same_catalog_revision(a,b):
    return bool(a and b and a.get('source')==b.get('source')=='huggingface' and a.get('revision') and a.get('revision')==b.get('revision') and a.get('files')==b.get('files'))

def save_catalog(item):
    def merge(old):
        if not same_catalog_revision(old,item): return item
        result={**old,**item}
        if old.get('metadata_verified'):
            for key in ('gguf_metadata','metadata_prefix_complete','metadata_source','metadata_verified','architecture','architecture_config','parameters'):
                if key in old: result[key]=old[key]
        elif not item.get('architecture_config') and old.get('architecture_config'):
            result['architecture_config']=old['architecture_config']
            result['architecture']=old.get('architecture')
        return result
    return update_record('model',item['id'],merge)

def discover_v2(q):
    from .network import hf_json
    listing=hf_json('https://huggingface.co/api/models',{'search':q,'filter':'gguf','limit':20,'sort':'downloads','direction':-1},timeout=25)
    if not isinstance(listing,list): raise ValueError('Invalid Hugging Face model listing')
    result=[]
    for m in listing[:20]:
        repo=m.get('id') if isinstance(m,dict) else None
        if not isinstance(repo,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?',repo) or any(part in ('.','..') for part in repo.split('/')): continue
        conf=None
        try:
            d=hf_json('https://huggingface.co/api/models/'+repo,{'blobs':'true'},timeout=15)
        except (requests.RequestException,ValueError,TimeoutError): continue
        if not isinstance(d,dict) or not isinstance(d.get('siblings'),list) or len(d['siblings'])>20000 or any(not isinstance(x,dict) or not isinstance(x.get('rfilename'),str) for x in d['siblings']): continue
        revision=d.get('sha')
        if not isinstance(revision,str) or not re.fullmatch(r'[a-fA-F0-9]{40}',revision): continue
        if any(x.get('rfilename')=='config.json' for x in d['siblings']):
            try:
                c=hf_json(f'https://huggingface.co/{repo}/resolve/{revision}/config.json',timeout=15)
                if isinstance(c,dict): conf=c
            except (requests.RequestException,ValueError,TimeoutError): pass
        for item in group_shards(repo,d,conf): result.append(save_catalog(item))
    return result


def enrich_model(model):
    if model.get('source')!='huggingface' or not model.get('files') or model.get('incomplete_shards'): raise ValueError('A complete, discovered GGUF file set is required')
    url=model['files'][0].get('download_url')
    if not url: raise ValueError('No pinned download source')
    info,complete=read_remote(url); conf=architecture(info)
    if not info: raise ValueError('No usable metadata in bounded GGUF prefix')
    model={**model,'architecture':conf.get('model_type') or model.get('architecture'),'architecture_config':{**(model.get('architecture_config') or {}),**{k:v for k,v in conf.items() if v is not None}},'parameters':info.get('general.parameter_count',model.get('parameters')),'gguf_metadata':info,'metadata_prefix_complete':complete,'metadata_source':url,'metadata_verified':now()}
    def merge(current):
        if current is not None and not same_catalog_revision(current,model): raise ValueError('Catalog revision changed during metadata inspection; retry')
        updated={**(current or model)}
        for key in ('architecture','architecture_config','parameters','gguf_metadata','metadata_prefix_complete','metadata_source','metadata_verified'):
            updated[key]=model[key]
        return updated
    return update_record('model',model['id'],merge)
,name,re.I)
        if not name.lower().endswith('.gguf') or 'mmproj' in name.lower().split('/')[-1]: continue
        key=name[:match.start()]+'.gguf' if match else name
        groups.setdefault(key,[]).append((f,int(match[1]) if match else 1,int(match[2]) if match else 1))
    result=[]
    for key,parts in groups.items():
        parts.sort(key=lambda x:x[1]); complete=len({p[2] for p in parts})==1 and [p[1] for p in parts]==list(range(1,parts[0][2]+1)); files=[]
        for f,_,_ in parts:
            name=f['rfilename']; files.append({'name':name,'size':f.get('size'),'sha256':(f.get('lfs') if isinstance(f.get('lfs'),dict) else {}).get('sha256'),'download_url':f'https://huggingface.co/{repo}/resolve/{quote(revision,safe="")}/{quote(name,safe="/")}' if revision else None})
        q=filename_quantization(key)
        conf=config or detail.get('config') or {}; card=detail.get('cardData') or {}
        conf=conf if isinstance(conf,dict) else {}; card=card if isinstance(card,dict) else {}
        tensors=detail.get('safetensors') or {}; tensors=tensors if isinstance(tensors,dict) else {}
        result.append(dict(id='hf:'+repo+'/'+key,name=repo+'/'+key,source='huggingface',size=sum(f['size'] for f in files) if complete and all(type(f['size']) is int and 0<f['size']<=2**63-1 for f in files) else None,parameters=tensors.get('total'),architecture=conf.get('model_type'),architecture_config=conf,quantization=q,license=card.get('license'),tags=detail.get('tags',[]) if isinstance(detail.get('tags'),list) else [],url='https://huggingface.co/'+repo,download_url=files[0]['download_url'] if len(files)==1 else None,files=files,revision=revision,verified=now(),installed=False,sharded=parts[0][2]>1,incomplete_shards=not complete))
    return result

def same_catalog_revision(a,b):
    return bool(a and b and a.get('source')==b.get('source')=='huggingface' and a.get('revision') and a.get('revision')==b.get('revision') and a.get('files')==b.get('files'))

def save_catalog(item):
    def merge(old):
        if not same_catalog_revision(old,item): return item
        result={**old,**item}
        if old.get('metadata_verified'):
            for key in ('gguf_metadata','metadata_prefix_complete','metadata_source','metadata_verified','architecture','architecture_config','parameters'):
                if key in old: result[key]=old[key]
        elif not item.get('architecture_config') and old.get('architecture_config'):
            result['architecture_config']=old['architecture_config']
            result['architecture']=old.get('architecture')
        return result
    return update_record('model',item['id'],merge)

def discover_v2(q):
    from .network import hf_json
    listing=hf_json('https://huggingface.co/api/models',{'search':q,'filter':'gguf','limit':20,'sort':'downloads','direction':-1},timeout=25)
    if not isinstance(listing,list): raise ValueError('Invalid Hugging Face model listing')
    result=[]
    for m in listing[:20]:
        repo=m.get('id') if isinstance(m,dict) else None
        if not isinstance(repo,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?',repo) or any(part in ('.','..') for part in repo.split('/')): continue
        conf=None
        try:
            d=hf_json('https://huggingface.co/api/models/'+repo,{'blobs':'true'},timeout=15)
        except (requests.RequestException,ValueError,TimeoutError): continue
        if not isinstance(d,dict) or not isinstance(d.get('siblings'),list) or any(not isinstance(x,dict) or not isinstance(x.get('rfilename'),str) for x in d['siblings']): continue
        revision=d.get('sha')
        if not isinstance(revision,str) or not re.fullmatch(r'[a-fA-F0-9]{40}',revision): continue
        if any(x.get('rfilename')=='config.json' for x in d['siblings']):
            try:
                c=hf_json(f'https://huggingface.co/{repo}/resolve/{revision}/config.json',timeout=15)
                if isinstance(c,dict): conf=c
            except (requests.RequestException,ValueError,TimeoutError): pass
        for item in group_shards(repo,d,conf): result.append(save_catalog(item))
    return result


def enrich_model(model):
    if model.get('source')!='huggingface' or not model.get('files') or model.get('incomplete_shards'): raise ValueError('A complete, discovered GGUF file set is required')
    url=model['files'][0].get('download_url')
    if not url: raise ValueError('No pinned download source')
    info,complete=read_remote(url); conf=architecture(info)
    if not info: raise ValueError('No usable metadata in bounded GGUF prefix')
    model={**model,'architecture':conf.get('model_type') or model.get('architecture'),'architecture_config':{**(model.get('architecture_config') or {}),**{k:v for k,v in conf.items() if v is not None}},'parameters':info.get('general.parameter_count',model.get('parameters')),'gguf_metadata':info,'metadata_prefix_complete':complete,'metadata_source':url,'metadata_verified':now()}
    def merge(current):
        if current is not None and not same_catalog_revision(current,model): raise ValueError('Catalog revision changed during metadata inspection; retry')
        updated={**(current or model)}
        for key in ('architecture','architecture_config','parameters','gguf_metadata','metadata_prefix_complete','metadata_source','metadata_verified'):
            updated[key]=model[key]
        return updated
    return update_record('model',model['id'],merge)
