from .core import *
from .upgrade import hardware_key
from .adapters import CONTROLS
import statistics, collections, csv, io, math

def cache_class(run):
    """Treat absent or malformed optional telemetry as unknown, not zero."""
    stats = mapping(run.get('backend_stats'))
    details = mapping(mapping(run.get('usage')).get('prompt_tokens_details'))
    value = stats.get('cache_n')
    if value is None:
        value = details.get('cached_tokens')
    if not finite_number(value):
        return 'unknown'
    return 'reused' if value > 0 else 'no-reuse'

def cache_fraction(run):
    """Return backend-reported cached prompt fraction only with a valid denominator."""
    stats=mapping(run.get('backend_stats'))
    usage=mapping(run.get('usage'))
    cached=stats.get('cache_n')
    if cached is not None:
        processed=stats.get('prompt_n')
        if not finite_number(processed) or not finite_number(cached): return None
        total=processed+cached
    else:
        cached=mapping(usage.get('prompt_tokens_details')).get('cached_tokens')
        total=usage.get('prompt_tokens')
    if not finite_number(cached) or not finite_number(total,True) or cached>total: return None
    return cached/total

def interaction_cache_fractions(run):
    turns=run.get('turn_metrics')
    if turns is None: return [cache_fraction(run)]
    if not isinstance(turns,list) or not turns or any(not isinstance(t,dict) for t in turns) or len(turns)!=run.get('interaction_turns'): return [None]
    return [cache_fraction(t) for t in turns]

def interaction_cache_classes(run):
    turns=run.get('turn_metrics')
    if turns is None: return [cache_class(run)]
    if not isinstance(turns,list) or not turns or any(not isinstance(t,dict) for t in turns) or len(turns)!=run.get('interaction_turns'): return ['unknown']
    return [cache_class(t) for t in turns]

def finite_number(value, positive=False):
    try: return type(value) in (int,float) and math.isfinite(value) and (value>0 if positive else value>=0)
    except OverflowError: return False

def mapping(value): return value if isinstance(value,dict) else {}

from .validation import valid_sha256_digest as strong_digest

def identity_complete(run):
    # A path, display name, or mutable variant is not content identity.
    return strong_digest(mapping(run.get('model_revision_evidence')).get('digest'))

def task_binding(job,index,task,run):
    """Distinguish missing legacy evidence from contradictory stored evidence."""
    case=list(task['case'])
    expected={'id':job['id']+':'+str(index),'job':job['id'],'endpoint':task['endpoint'],
              'model':task['model'],'category':case[0],'prompt':case[1],'expected':case[2],
              'settings':task['settings'],'trial':task.get('trial',0),
              'case_id':fingerprint(case),'fingerprint':fingerprint(task)}
    if any(key in run and fingerprint(run[key])!=fingerprint(value) for key,value in expected.items()):
        return 'mismatch'
    return 'verified' if all(key in run for key in expected) else 'legacy-missing'

def builtin_coverage(tasks,mode,trials=None,order_seed=None):
    from .suite import CASES_V2
    if mode not in ('quick','standard','extended'): return False
    expected=[next(c for c in CASES_V2 if c[0]==cat) for cat in ('math','coding','debugging','logic','instruction','context','tool_execution')] if mode=='quick' else CASES_V2
    by_trial=collections.defaultdict(list)
    for _,t in tasks:
        trial=t.get('trial',0)
        if type(trial) is not int or trial<0: return False
        by_trial[trial].append(list(t['case']))
    expected_trials=len(by_trial)
    if trials is not None and (type(trials) is not int or trials<1 or expected_trials!=trials*(3 if mode=='extended' else 1)): return False
    if any(trial!=i for i,trial in enumerate(sorted(by_trial))): return False
    if order_seed is not None and (type(order_seed) is not int or not 0<=order_seed<=2**32-1): return False
    return bool(by_trial) and all(cases==[list(c) for _,c in (sorted(enumerate(expected),key=lambda pair:fingerprint(['case-order-v1',order_seed,trial,pair[0],list(pair[1])])) if order_seed is not None else enumerate(expected))] for trial,cases in by_trial.items())


def efficiency_metrics(items):
    """Compare whole-host peaks, not model-only memory or summed GPU peaks."""
    ram=[]; gpu_by_id=collections.defaultdict(list); gpu_sets=[]
    parameter_counts=[]
    for r in items:
        t=mapping(r.get('telemetry'))
        peak=t.get('peak_system_ram_used')
        if t.get('scope')=='whole local system, not remote backend or isolated model process' and finite_number(peak,True):
            ram.append(peak)
            g=t.get('per_gpu') or {}
            if isinstance(g,dict):
                gpu_sets.append(set(g))
                for identifier,values in g.items():
                    if isinstance(values,dict) and finite_number(values.get('peak_used_mib')):
                        gpu_by_id[identifier].append(values['peak_used_mib'])
        identity=mapping(r.get('model_identity'))
        evidence=mapping(r.get('model_revision_evidence'))
        # Strong digest required; a cached name alone does not prove parameter identity.
        if identity.get('digest') and identity['digest']==evidence.get('digest') and type(identity.get('parameters')) is int and identity['parameters']>0:
            parameter_counts.append(identity['parameters'])
    complete_ram=len(ram)==len(items) and bool(items)
    peak_ram=max(ram) if complete_ram else None
    gpu_peaks={k:max(v) for k,v in gpu_by_id.items() if len(v)==len(items) and all(k in g for g in gpu_sets)}
    params=parameter_counts[0] if len(parameter_counts)==len(items) and len(set(parameter_counts))==1 and items else None
    scores=[r['score'] for r in items if finite_number(r.get('score')) and r['score']<=1]
    accuracy=statistics.mean(scores) if scores else None
    return {'peak_system_ram_used':peak_ram,'per_gpu_peak_used_mib':gpu_peaks,
            'memory_samples':len(ram),'parameters_verified':params,
            'accuracy_per_gib_system_ram':accuracy/(peak_ram/2**30) if accuracy is not None and peak_ram else None,
            'accuracy_per_billion_parameters':accuracy/(params/1e9) if accuracy is not None and params else None,
            'memory_scope':'Whole host sampled peak; not model-only memory. Independent GPU peaks are not summed.'}

def leaderboard_data(jobs,runs):
    byid={r['id']:r for r in runs if isinstance(r,dict) and isinstance(r.get('id'),str)}; output=[]
    for job in jobs:
        if not isinstance(job,dict) or job.get('status')!='completed' or not isinstance(job.get('id'),str) or not isinstance(job.get('tasks'),list): continue
        if any(not isinstance(t,dict) or not isinstance(t.get('endpoint'),str) or not isinstance(t.get('model'),str) or not isinstance(t.get('settings'),dict) or not isinstance(t.get('case'),(list,tuple)) or len(t['case'])!=3 or not isinstance(t['case'][0],str) or not isinstance(t['case'][1],str) for t in job['tasks']): continue
        groups=collections.defaultdict(list)
        for i,t in enumerate(job['tasks']): groups[(t['endpoint'],t['model'],fingerprint(t['settings']))].append((i,t))
        for (ep,model,config),tasks in groups.items():
            rs=[byid.get(job['id']+':'+str(i)) for i,t in tasks]
            if not all(r and r.get('verification')=='verified' and r.get('status')=='success' for r in rs): continue
            if any(not isinstance(r.get('hardware'),dict) or not isinstance(r['hardware'].get('gpus',[]),list) or any(not isinstance(g,dict) for g in r['hardware'].get('gpus',[])) or not isinstance(r.get('runtime'),dict) or not isinstance(r['runtime'].get('applied'),dict) or not isinstance(r['runtime'].get('backend'),str) or not isinstance(r.get('category'),str) or (r.get('score') is not None and (not finite_number(r['score']) or r['score']>1)) or (r.get('endpoint_url') is not None and not isinstance(r['endpoint_url'],str)) or (r.get('version') is not None and not isinstance(r['version'],str)) for r in rs): continue
            bindings=[task_binding(job,i,t,r) for (i,t),r in zip(tasks,rs)]
            if 'mismatch' in bindings: continue
            binding_ok=all(x=='verified' for x in bindings)
            hw={hardware_key(r['hardware']) for r in rs}; runtime={fingerprint(r['runtime']['applied']) for r in rs}
            if len(hw)!=1 or len(runtime)!=1: continue
            settings=tasks[0][1]['settings']; cases=[(fingerprint(list(t['case'])),t.get('trial',0)) for _,t in tasks]
            identities={fingerprint(r.get('model_revision_evidence',{})) for r in rs}; urls={r.get('endpoint_url') for r in rs}; backends={r['runtime']['backend'] for r in rs}
            if len(identities)!=1 or len(urls)!=1 or len(backends)!=1 or len({r.get('version','0.2.0') for r in rs})!=1: continue
            revisions=[(r.get('measurement_revision'),r.get('scoring_revision')) for r in rs]
            if any(any(v is not None and (not isinstance(v,str) or not v) for v in pair) for pair in revisions) or len(set(revisions))!=1: continue
            measurement_revision,scoring_revision=revisions[0]
            builds=[r.get('runtime_build_identity') for r in rs]
            if len({fingerprint(v) for v in builds})!=1: continue
            cache_classes=[cache_class(r) for r in rs]
            identity_ok=all(identity_complete(r) for r in rs)
            cache_turns=[interaction_cache_classes(r) for r in rs]
            cache_fractions=[interaction_cache_fractions(r) for r in rs]
            cache_ok=all(c!='unknown' for turns in cache_turns for c in turns) and all(v is not None for turns in cache_fractions for v in turns)
            suite_ok=builtin_coverage(tasks,job.get('mode'),job.get('trials'),job.get('order_seed'))
            qualified=identity_ok and cache_ok and suite_ok and binding_ok
            qualification={'identity_digest':identity_ok,'cache_observed':cache_ok,'builtin_suite_coverage':suite_ok,'task_binding':binding_ok}
            # Strict comparison cohort: actual identical full test coverage, requested settings, effective config, runtime family, hardware and protocol version.
            cohort=fingerprint({'cases':cases,'settings':settings,'hardware':next(iter(hw)),'runtime':next(iter(runtime)),'backend':rs[0]['runtime']['backend'],'runtime_build_identity':builds[0],'version':rs[0].get('version','0.2.0'),'measurement_revision':measurement_revision,'scoring_revision':scoring_revision,'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'qualification':qualification,'cache_classes':cache_classes,'cache_turns':cache_turns,'cache_fractions':cache_fractions,'protocols':[r.get('protocol') for r in rs]})
            def metrics(items):
                scores=[r['score'] for r in items if r.get('score') is not None]
                eligible=[r for r in items if r.get('category') not in ('tool_execution','agent_text')]; speeds=[r['generation_tps'] for r in eligible if finite_number(r.get('generation_tps'),True)]; latencies=[r['ttft_s'] for r in eligible if finite_number(r.get('ttft_s'))]
                # Repeated trials are correlated; report empirical dispersion, not a misleading binomial confidence interval.
                by_case=collections.defaultdict(list)
                for r in items:
                    if r.get('score') is not None: by_case[(r.get('case_id') if isinstance(r.get('case_id'),str) else None) or fingerprint([r.get('category'),r.get('prompt'),r.get('expected')])].append(r['score'])
                case_means=[statistics.mean(v) for v in by_case.values()]
                repeat_ranges=[max(v)-min(v) for v in by_case.values() if len(v)>1]
                tool_times=[r.get('total_s') for r in items if r.get('category')=='tool_execution' and r.get('score')==1 and finite_number(r.get('interaction_turns')) and r['interaction_turns']>=2]
                agent_times=[r.get('total_s') for r in items if r.get('category')=='agent_text' and r.get('score')==1 and finite_number(r.get('interaction_turns')) and r['interaction_turns']>=2]
                quartiles=statistics.quantiles(speeds,n=4,method='inclusive') if len(speeds)>=4 and len(speeds)==len(eligible) else None
                return {**efficiency_metrics(items),'unique_scored_cases':len(case_means),'case_macro_accuracy':statistics.mean(case_means) if case_means else None,'repeated_cases':len(repeat_ranges),'mean_repeat_score_range':statistics.mean(repeat_ranges) if repeat_ranges else None,'generation_tps_iqr':quartiles[2]-quartiles[0] if quartiles is not None else None,'agent_interaction_median_s':statistics.median(agent_times) if agent_times and all(finite_number(t) for t in agent_times) else None,'tool_interaction_median_s':statistics.median(tool_times) if tool_times and all(finite_number(t) for t in tool_times) else None,'accuracy':sum(scores)/len(scores) if scores else None,'scored':len(scores),'generation_tps':statistics.median(speeds) if eligible and len(speeds)==len(eligible) else None,'speed_samples':len(speeds),'speed_eligible':len(eligible),'ttft_s':statistics.median(latencies) if eligible and len(latencies)==len(eligible) else None,'observed_visible_chars_per_wall_s':statistics.median([r['observed_visible_chars_per_wall_s'] for r in eligible]) if eligible and all(finite_number(r.get('observed_visible_chars_per_wall_s')) for r in eligible) else None,'runs':len(items)}
            by_category=collections.defaultdict(list)
            for run in rs: by_category[run['category']].append(run)
            categories={category:metrics(by_category[category]) for category in sorted(by_category)}
            optimization_cohort=fingerprint({'cases':cases,'sampling':{k:v for k,v in settings.items() if k not in CONTROLS},'hardware':next(iter(hw)),'backend':rs[0]['runtime']['backend'],'runtime_build_identity':builds[0],'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'model':model,'version':rs[0].get('version','0.2.0'),'measurement_revision':measurement_revision,'scoring_revision':scoring_revision,'identity':next(iter(identities)),'cache_classes':cache_classes,'cache_turns':cache_turns,'cache_fractions':cache_fractions,'qualification':qualification,'protocols':[r.get('protocol') for r in rs]})
            output.append(dict(measurement_revision=measurement_revision,scoring_revision=scoring_revision,qualification=qualification,ranking_eligible=qualified,suite_mode=job.get('mode','legacy'),order_seed=job.get('order_seed'),order_policy=job.get('order_policy','legacy'),optimization_cohort=optimization_cohort,model=model,endpoint=ep,config=config,hardware=next(iter(hw)),cohort=cohort,job=job['id'],settings=settings,**metrics(rs),categories=categories,verification='verified' if qualified else 'observational',runtime=rs[0]['runtime']['applied'],cache_classes=cache_classes,cache_turns=cache_turns,cache_fractions=cache_fractions,model_revision_evidence=rs[0].get('model_revision_evidence',{})))
    return sorted(output,key=lambda r:(r['cohort'],-(r['accuracy'] if r['accuracy'] is not None else -1)))
def stored_leaderboard():
    """Aggregate one completed job at a time; preserve global cohort ordering."""
    output=[]
    for job,runs in ranking_inputs():
        output.extend(leaderboard_data([job],runs))
    return sorted(output,key=lambda r:(r['cohort'],-(r['accuracy'] if r['accuracy'] is not None else -1)))

def csv_chunks(runs):
    fields=['id','job','model','endpoint','category','difficulty','verification','status','score','ttft_s','generation_tps','prompt_tps','completion_tokens','prompt_tokens','total_s','load_s','prompt','response','expected','scoring','error','settings','runtime','telemetry','case_id','trial','fingerprint','queue_index','order_seed','order_policy','model_identity','model_revision_evidence','runtime_build_identity','backend_stats','usage','turn_metrics','interaction_turns','observed_visible_chars_per_wall_s','hardware','protocol','version','measurement_revision','scoring_revision','endpoint_url']; buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=fields,extrasaction='ignore'); w.writeheader()
    yield buf.getvalue()
    buf.seek(0); buf.truncate(0)
    for r in runs:
        row={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items() if k in fields}
        # Guard spreadsheet formula interpretation in untrusted text.
        for k,v in row.items():
            if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')): row[k]="'"+v
        w.writerow(row)
        yield buf.getvalue()
        buf.seek(0); buf.truncate(0)

def csv_runs(runs):
    return ''.join(csv_chunks(runs))

def json_chunks(runs):
    yield '['
    first=True
    for run in runs:
        if not first: yield ', '
        yield json.dumps(run,ensure_ascii=False)
        first=False
    yield ']'
