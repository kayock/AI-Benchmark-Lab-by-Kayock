import hashlib
import os
import pytest
from lab import managed

def fixture(tmp_path,contents):
    files=[]
    for i,data in enumerate(contents):
        path=tmp_path/f'part-{i}.gguf'
        path.write_bytes(data)
        st=path.stat()
        files.append({'path':str(path),'size':st.st_size,'mtime_ns':st.st_mtime_ns})
    return {'source':'local-gguf','local_directory':str(tmp_path),'files':files}

def test_single_model_content_digest(tmp_path):
    model=fixture(tmp_path,[b'weights'])
    evidence=managed.content_identity(model)
    assert evidence['digest']==hashlib.sha256(b'weights').hexdigest()
    assert managed.verify_content_identity(evidence)==evidence['digest']

def test_shard_order_and_content_identity(tmp_path):
    model=fixture(tmp_path,[b'one',b'two'])
    evidence=managed.content_identity(model)
    assert evidence['scheme']=='gguf-shards-v1'
    assert evidence['digest']==hashlib.sha256(b'gguf-shards-v1\0'+hashlib.sha256(b'one').digest()+hashlib.sha256(b'two').digest()).hexdigest()
    assert managed.content_identity({**model,'files':list(reversed(model['files']))})['digest']!=evidence['digest']

def test_changed_file_invalidates_identity(tmp_path):
    model=fixture(tmp_path,[b'one'])
    evidence=managed.content_identity(model)
    path=tmp_path/'part-0.gguf'
    path.write_bytes(b'new content')
    with pytest.raises(ValueError,match='changed'): managed.verify_content_identity(evidence)

def test_hash_cancellation(tmp_path):
    model=fixture(tmp_path,[b'one'])
    with pytest.raises(InterruptedError): managed.content_identity(model,lambda:True)
