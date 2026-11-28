"""Filename hints only; never infer a verified tensor format from a filename."""
import re

PATTERN=re.compile(r'(?<![A-Za-z0-9])(?:IQ[1-4]_(?:XXS|XS|S|M|NL)|Q[2-8]_(?:K(?:_[SMLX]+)?|[01](?:_[0-9]+)?|[SML])|TQ[12]_0|MXFP4|NVFP4|BF16|F16|F32|FP16|FP32)(?=\.gguf$|[-.])',re.I)

def filename_quantization(name):
    basename=name.replace('\\','/').rsplit('/',1)[-1]
    matches=list(PATTERN.finditer(basename))
    return matches[-1].group(0).upper() if matches else None
