"""Shared strict JSON and content-identity validation."""
import json
import math
import re

def strict_json(data):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    def constant(value): raise ValueError('Nonfinite JSON value')
    def number(value):
        result=float(value)
        if not math.isfinite(result): raise ValueError('Nonfinite JSON value')
        return result
    try:
        return json.loads(data,object_pairs_hook=pairs,parse_constant=constant,parse_float=number)
    except RecursionError as exc:
        raise ValueError('JSON nesting exceeds limit') from exc

def valid_sha256_digest(value):
    return isinstance(value,str) and bool(re.fullmatch(r'(?:sha256:)?[a-fA-F0-9]{64}',value))
