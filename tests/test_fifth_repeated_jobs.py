from lab.upgrade import repeated_job_evidence

def job(id,accuracy,speed):
    return {'job':id,'categories':{'math':{'unique_scored_cases':5,'case_macro_accuracy':accuracy}},'speed_samples':5,'generation_tps':speed}

def test_repeat_jobs_are_equal_weight_and_order_independent():
    a=job('a',1,10); b=job('b',0,30)
    assert repeated_job_evidence([a,b],{'math'})==(5,.5,20,2)
    assert repeated_job_evidence([b,a,a],{'math'})==(5,.5,20,2)

def test_incomplete_speed_is_not_silently_omitted():
    a=job('a',1,10); b=job('b',0,None)
    assert repeated_job_evidence([a,b],{'math'})==(5,.5,None,2)
