"""Shared strict JSON and content-identity validation."""
import json
import math
import re

MAX_JSON_DEPTH=128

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
        result=json.loads(data,object_pairs_hook=pairs,parse_constant=constant,parse_float=number)
        # A depth-first iterator stack bounds auxiliary storage by depth,
        # not by the number of siblings in a wide JSON object.
        stack=[]
        current=result
        while True:
            if isinstance(current,(dict,list)):
                if len(stack)>=MAX_JSON_DEPTH: raise ValueError('JSON nesting exceeds limit')
                stack.append(iter(current.values() if isinstance(current,dict) else current))
            while stack:
                try:
                    current=next(stack[-1])
                    break
                except StopIteration:
                    stack.pop()
            else:
                return result
    except RecursionError as exc:
        raise ValueError('JSON nesting exceeds limit') from exc

def valid_sha256_digest(value):
    return isinstance(value,str) and bool(re.fullmatch(r'(?:sha256:)?[a-fA-F0-9]{64}',value))
