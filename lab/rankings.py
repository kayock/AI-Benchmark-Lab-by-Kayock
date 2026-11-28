from .core import *
from .upgrade import hardware_key
from .adapters import CONTROLS
import statistics, collections, csv, io, math

def cache_class(run):
    """Treat absent or malformed optional telemetry as unknown, not zero."""
    def mapping(value):
        return value if isinstance(value, dict) else {}
    stats = mapping(run.get('backend_stats'))
    details = mapping(mapping(run.get('usage')).get('prompt_tokens_details'))
    value = stats.get('cache_n')
    if value is None:
        value = details.get('cached_tokens')
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        return 'unknown'
    return 'reused' if value > 0 else 'no-reuse'

def finite_number(value, positive=False):
    return type(value) in (int,float) and math.isfinite(value) and (value>0 if positive else value>=0)

def efficiency_metrics(items):
    """Compare whole-host peaks, not model-only memory or summed GPU peaks."""
    ram=[]; gpu_by_id=collections.defaultdict(list); gpu_sets=[]
    parameter_counts=[]
    for r in items:
        t=r.get('telemetry') or {}
        peak=t.get('peak_system_ram_used')
        if t.get('scope')=='whole local system, not remote backend or isolated model process' and finite_number(peak,True):
            ram.append(peak)
            g=t.get('per_gpu') or {}
            if isinstance(g,dict):
                gpu_sets.append(set(g))
                for identifier,values in g.items():
                    if isinstance(values,dict) and finite_number(values.get('peak_used_mib')):
                        gpu_by_id[identifier].append(values['peak_used_mib'])
        identity=r.get('model_identity') or {}
        evidence=r.get('model_revision_evidence') or {}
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
    byid={r['id']:r for r in runs if 'id' in r}; output=[]
    for job in jobs:
        if job.get('status')!='completed': continue
        groups=collections.defaultdict(list)
        for i,t in enumerate(job['tasks']): groups[(t['endpoint'],t['model'],fingerprint(t['settings']))].append((i,t))
        for (ep,model,config),tasks in groups.items():
            rs=[byid.get(job['id']+':'+str(i)) for i,t in tasks]
            if not all(r and r.get('verification')=='verified' and r.get('status')=='success' for r in rs): continue
            hw={hardware_key(r['hardware']) for r in rs}; runtime={fingerprint(r['runtime']['applied']) for r in rs}
            if len(hw)!=1 or len(runtime)!=1: continue
            settings=tasks[0][1]['settings']; cases=[(fingerprint(list(t['case'])),t.get('trial',0)) for _,t in tasks]
            identities={fingerprint(r.get('model_revision_evidence',{})) for r in rs}; urls={r.get('endpoint_url') for r in rs}; backends={r['runtime']['backend'] for r in rs}
            if len(identities)!=1 or len(urls)!=1 or len(backends)!=1 or len({r.get('version','0.2.0') for r in rs})!=1: continue
            cache_classes=[cache_class(r) for r in rs]
            # Strict comparison cohort: actual identical full test coverage, requested settings, effective config, runtime family, hardware and protocol version.
            cohort=fingerprint({'cases':cases,'settings':settings,'hardware':next(iter(hw)),'runtime':next(iter(runtime)),'backend':rs[0]['runtime']['backend'],'version':rs[0].get('version','0.2.0'),'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'cache_classes':cache_classes,'protocols':[r.get('protocol') for r in rs]})
            def metrics(items):
                scores=[r['score'] for r in items if r.get('score') is not None]
                eligible=[r for r in items if r.get('category') not in ('tool_execution','agent_text')]; speeds=[r['generation_tps'] for r in eligible if finite_number(r.get('generation_tps'),True)]; latencies=[r['ttft_s'] for r in eligible if finite_number(r.get('ttft_s'))]
                # Repeated trials are correlated; report empirical dispersion, not a misleading binomial confidence interval.
                by_case=collections.defaultdict(list)
                for r in items:
                    if r.get('score') is not None: by_case[r.get('case_id') or fingerprint([r.get('category'),r.get('prompt'),r.get('expected')])].append(r['score'])
                case_means=[statistics.mean(v) for v in by_case.values()]
                repeat_ranges=[max(v)-min(v) for v in by_case.values() if len(v)>1]
                tool_times=[r.get('total_s') for r in items if r.get('category')=='tool_execution' and r.get('interaction_turns',0)>=2]
                return {**efficiency_metrics(items),'unique_scored_cases':len(case_means),'case_macro_accuracy':statistics.mean(case_means) if case_means else None,'repeated_cases':len(repeat_ranges),'mean_repeat_score_range':statistics.mean(repeat_ranges) if repeat_ranges else None,'generation_tps_iqr':statistics.quantiles(speeds,n=4,method='inclusive')[2]-statistics.quantiles(speeds,n=4,method='inclusive')[0] if len(speeds)>=4 and len(speeds)==len(eligible) else None,'tool_interaction_median_s':statistics.median(tool_times) if tool_times and all(type(t) in (int,float) and math.isfinite(t) and t>=0 for t in tool_times) else None,'accuracy':sum(scores)/len(scores) if scores else None,'scored':len(scores),'generation_tps':statistics.median(speeds) if eligible and len(speeds)==len(eligible) else None,'speed_samples':len(speeds),'speed_eligible':len(eligible),'ttft_s':statistics.median(latencies) if eligible and len(latencies)==len(eligible) else None,'runs':len(items)}
            categories={c:metrics([r for r in rs if r['category']==c]) for c in sorted({r['category'] for r in rs})}
            optimization_cohort=fingerprint({'cases':cases,'sampling':{k:v for k,v in settings.items() if k not in CONTROLS},'hardware':next(iter(hw)),'backend':rs[0]['runtime']['backend'],'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'model':model,'version':rs[0].get('version','0.2.0'),'identity':next(iter(identities)),'cache_classes':cache_classes,'protocols':[r.get('protocol') for r in rs]})
            output.append(dict(optimization_cohort=optimization_cohort,model=model,endpoint=ep,config=config,hardware=next(iter(hw)),cohort=cohort,job=job['id'],settings=settings,**metrics(rs),categories=categories,verification='verified',runtime=rs[0]['runtime']['applied'],cache_classes=cache_classes,model_revision_evidence=rs[0].get('model_revision_evidence',{})))
    return sorted(output,key=lambda r:(r['cohort'],-(r['accuracy'] if r['accuracy'] is not None else -1)))
def csv_runs(runs):
    fields=['id','job','model','endpoint','category','difficulty','verification','status','score','ttft_s','generation_tps','prompt_tps','completion_tokens','prompt_tokens','total_s','load_s','prompt','response','expected','scoring','error','settings','runtime','telemetry']; buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=fields,extrasaction='ignore'); w.writeheader()
    for r in runs:
        row={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items() if k in fields}
        # Guard spreadsheet formula interpretation in untrusted text.
        for k,v in row.items():
            if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')): row[k]="'"+v
        w.writerow(row)
    return buf.getvalue()
