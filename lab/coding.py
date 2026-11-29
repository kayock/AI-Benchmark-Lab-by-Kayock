"""Bounded interpreter for a deliberately small Python function subset.

No eval, exec, imports, attribute access, arbitrary calls or host objects.
All statements and expressions are interpreted with explicit resource limits.
"""
import ast
import operator

LIMIT=10**12
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge}
ALLOWED=(ast.Module,ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.Assign,ast.For,ast.If,ast.Name,ast.Load,ast.Store,ast.Constant,ast.List,ast.Subscript,ast.BinOp,ast.UnaryOp,ast.Compare,ast.IfExp,ast.Call,ast.Add,ast.Sub,ast.Mult,ast.FloorDiv,ast.Mod,ast.USub,ast.UAdd,ast.Eq,ast.NotEq,ast.Lt,ast.LtE,ast.Gt,ast.GtE)

def bounded(v):
    if type(v) is bool: return v
    if type(v) is int and abs(v)<=LIMIT: return v
    if type(v) is list and len(v)<=128 and all(type(x) is int and abs(x)<=LIMIT for x in v): return list(v)
    raise ValueError('Unsupported or oversized value')

def compile_function(source):
    if not isinstance(source,str) or len(source)>4096: raise ValueError('Source too large')
    tree=ast.parse(source.strip(),mode='exec')
    nodes=list(ast.walk(tree))
    if len(nodes)>256 or any(type(n) not in ALLOWED for n in nodes): raise ValueError('Unsupported syntax')
    if len(tree.body)!=1 or type(tree.body[0]) is not ast.FunctionDef: raise ValueError('One function required')
    fn=tree.body[0]; args=fn.args
    if fn.name!='solve' or fn.decorator_list or fn.returns or args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults or args.kw_defaults: raise ValueError('Use a plain solve function')
    if any(type(n) is ast.FunctionDef and n is not fn for n in nodes): raise ValueError('Nested functions forbidden')
    if any(type(n) is ast.arg and n.annotation for n in nodes): raise ValueError('Annotations forbidden')
    if any((type(n) is ast.arg and n.arg in ('len','range')) or
           (type(n) is ast.Name and type(n.ctx) is ast.Store and n.id in ('len','range'))
           for n in nodes): raise ValueError('Built-in names cannot be rebound')
    for n in nodes:
        if type(n) is ast.Constant: bounded(n.value)
        if type(n) is ast.Compare and len(n.ops)!=1: raise ValueError('Chained comparisons unsupported')
        if type(n) is ast.Assign and (len(n.targets)!=1 or type(n.targets[0]) is not ast.Name): raise ValueError('Only simple assignment supported')
        if type(n) is ast.For and (type(n.target) is not ast.Name or n.orelse): raise ValueError('Unsupported for loop')
    if any(type(n) is ast.Call and (type(n.func) is not ast.Name or n.func.id not in ('len','range') or n.keywords) for n in nodes): raise ValueError('Only len and range calls are supported')
    return fn

def evaluate(fn,inputs):
    names=[a.arg for a in fn.args.args]
    if names!=list(inputs): raise ValueError('Incorrect function parameters')
    env={k:bounded(v) for k,v in inputs.items()}
    budget=3000
    def tick():
        nonlocal budget
        budget-=1
        if budget<0: raise ValueError('Operation budget exceeded')
    def integer(v):
        if type(v) is not int: raise ValueError('Integer required')
        return v
    def expr(n):
        tick()
        if type(n) is ast.Constant: return bounded(n.value)
        if type(n) is ast.Name and n.id in env: return env[n.id]
        if type(n) is ast.List: return bounded([expr(x) for x in n.elts])
        if type(n) is ast.Subscript:
            seq=expr(n.value); idx=integer(expr(n.slice))
            if type(seq) is not list: raise ValueError('List required')
            return seq[idx]
        if type(n) is ast.BinOp and type(n.op) in BIN: return bounded(BIN[type(n.op)](integer(expr(n.left)),integer(expr(n.right))))
        if type(n) is ast.UnaryOp: return bounded((-1 if type(n.op) is ast.USub else 1)*integer(expr(n.operand)))
        if type(n) is ast.Compare and len(n.ops)==1: return CMP[type(n.ops[0])](expr(n.left),expr(n.comparators[0]))
        if type(n) is ast.IfExp: return expr(n.body if expr(n.test) else n.orelse)
        if type(n) is ast.Call and n.func.id=='len' and len(n.args)==1:
            v=expr(n.args[0])
            if type(v) is list: return len(v)
        raise ValueError('Unsupported expression')
    def iterable(n):
        if type(n) is ast.Call and n.func.id=='range' and 1<=len(n.args)<=3:
            r=range(*(integer(expr(x)) for x in n.args))
            if len(r)>128: raise ValueError('Iteration limit exceeded')
            return r
        v=expr(n)
        if type(v) is not list: raise ValueError('List or range required')
        return list(v)
    def block(stmts):
        for n in stmts:
            tick()
            if type(n) is ast.Return and n.value is not None: return True,bounded(expr(n.value))
            if type(n) is ast.Assign and len(n.targets)==1 and type(n.targets[0]) is ast.Name:
                env[n.targets[0].id]=bounded(expr(n.value)); continue
            if type(n) is ast.If:
                done,value=block(n.body if expr(n.test) else n.orelse)
                if done: return done,value
                continue
            if type(n) is ast.For and type(n.target) is ast.Name and not n.orelse:
                for v in iterable(n.iter):
                    tick(); env[n.target.id]=bounded(v)
                    done,value=block(n.body)
                    if done: return done,value
                continue
            raise ValueError('Unsupported statement')
        return False,None
    done,value=block(fn.body)
    if not done: raise ValueError('Function did not return')
    return value

TASKS={
 'sum_even':('Return the sum of the even integers in xs.', 'def solve(xs):\n    total=0\n    for x in xs:\n        if x%2==0:\n            total=total+x\n    return total', [{'xs':v} for v in ([],[1,3],[2,4],[-4,7,-2],[0],[9,8,6,5])], lambda xs:sum(x for x in xs if x%2==0)),
 'count_above':('Return the number of elements in xs strictly greater than threshold.', 'def solve(xs, threshold):\n    count=0\n    for x in xs:\n        if x>threshold:\n            count=count+1\n    return count', [dict(xs=x,threshold=t) for x,t in (([],0),([1,2,3],2),([-8,-1,0],-2),([5,5],5),([9,1,9],0))], lambda xs,threshold:sum(x>threshold for x in xs)),
 'weighted_sum':('Return the sum of xs[i] multiplied by its one-based index i+1.', 'def solve(xs):\n    total=0\n    for i in range(len(xs)):\n        total=total+xs[i]*(i+1)\n    return total', [{'xs':v} for v in ([],[5],[2,4,6],[-2,3,-4],[0,0,1],list(range(10)))], lambda xs:sum((i+1)*x for i,x in enumerate(xs))),
 'max_or_zero':('Return the largest integer in xs, or zero if xs is empty.', 'def solve(xs):\n    if len(xs)==0:\n        return 0\n    best=xs[0]\n    for x in xs:\n        if x>best:\n            best=x\n    return best', [{'xs':v} for v in ([],[-9,-3,-8],[1],[1,9,4],[0,0],[-5,0])], lambda xs:max(xs) if xs else 0),
}
def coding_cases():
    for key,(description,reference,inputs,expected) in TASKS.items():
        names=', '.join(inputs[0])
        yield ('coding_synthesis',f'Write only Python source for def solve({names}): {description} Allowed: local assignments, if/else, for over lists or bounded range, len, indexing, integer arithmetic + - * // %, comparisons, return. No imports, markdown, attributes or other calls.','function:'+key,'hard')

def grade(key,source):
    if key not in TASKS: raise ValueError('Unknown synthesis task')
    _,_,inputs,expected=TASKS[key]
    passed=0
    try: fn=compile_function(source)
    except (ValueError,SyntaxError,RecursionError): return 0,'Restricted function interpreter: invalid source'
    for values in inputs:
        try:
            actual=evaluate(fn,values); target=expected(**values)
            passed+=int(type(actual) is type(target) and actual==target)
        except (ValueError,ArithmeticError,IndexError,TypeError,RecursionError): pass
    return int(passed==len(inputs)),f'Restricted function interpreter: {passed}/{len(inputs)} hidden inputs passed'
