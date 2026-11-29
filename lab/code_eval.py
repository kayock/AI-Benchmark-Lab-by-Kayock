"""Execute a deliberately small Python expression subset without eval or exec."""
import ast
import operator

BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge}

def bounded(value):
    if type(value) is bool: return value
    if type(value) is int and abs(value)<=10**12: return value
    raise ValueError('Only bounded integers and booleans are supported')

def evaluate(source, variables):
    if not isinstance(source,str) or len(source)>512: raise ValueError('Expression too large')
    tree=ast.parse(source.strip(),mode='eval')
    nodes=list(ast.walk(tree))
    if len(nodes)>100: raise ValueError('Expression too complex')
    allowed=(ast.Expression,ast.Constant,ast.Name,ast.Load,ast.BinOp,ast.UnaryOp,
             ast.Compare,ast.IfExp,ast.USub,ast.UAdd,*BIN,*CMP)
    if any(type(n) not in allowed for n in nodes): raise ValueError('Unsupported expression operation')
    for n in nodes:
        if type(n) is ast.Constant: bounded(n.value)
        if type(n) is ast.Name and n.id not in variables: raise ValueError('Unknown variable')
        if type(n) is ast.Compare and len(n.ops)!=1: raise ValueError('Chained comparisons unsupported')
    budget=100
    def visit(n):
        nonlocal budget
        budget-=1
        if budget<0: raise ValueError('Operation limit exceeded')
        if isinstance(n,ast.Constant): return bounded(n.value)
        if isinstance(n,ast.Name) and n.id in variables: return bounded(variables[n.id])
        if isinstance(n,ast.BinOp) and type(n.op) in BIN:
            a,b=visit(n.left),visit(n.right)
            if type(a) is not int or type(b) is not int: raise ValueError('Integer operands required')
            return bounded(BIN[type(n.op)](a,b))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            a=visit(n.operand)
            if type(a) is not int: raise ValueError('Integer operand required')
            return bounded(-a if isinstance(n.op,ast.USub) else a)
        if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in CMP:
            return CMP[type(n.ops[0])](visit(n.left),visit(n.comparators[0]))
        if isinstance(n,ast.IfExp): return visit(n.body if visit(n.test) else n.orelse)
        raise ValueError('Unsupported expression operation')
    return visit(tree.body)

# Inputs and reference outputs are never appended to the inference prompt.
TASKS={
    'absolute':('Return the absolute value of integer x.','x if x>=0 else -x',[{'x':x} for x in (-91,-7,-1,0,1,8,67)]),
    'maximum':('Return the larger of integers x and y.','x if x>=y else y',[{'x':x,'y':y} for x,y in ((-4,-8),(0,0),(9,2),(2,9),(-1,7),(8,-9))]),
    'ceil_div':('Return the mathematical ceiling of x divided by positive integer y. x may be negative.','-(-x//y)',[{'x':x,'y':y} for x,y in ((-11,3),(-9,3),(0,7),(1,8),(16,5),(16,4),(99,7))]),
    'clamp':('Clamp integer x to the inclusive interval lo through hi, where lo <= hi.','lo if x<lo else hi if x>hi else x',[dict(x=x,lo=lo,hi=hi) for x,lo,hi in ((-7,0,5),(9,0,5),(3,0,5),(-3,-8,-1),(1,2,2),(8,8,9))]),
    'parity':('Return integer 1 for odd x and 0 for even x, including negative x.','x%2',[{'x':x} for x in (-9,-8,-1,0,1,2,91,100)]),
}
def coding_cases():
    return [('coding_execution','Write a single Python expression. '+description+' Use only integer literals, the named input variables, arithmetic + - * // %, comparisons and conditional expressions. No calls, assignments or markdown.','expression:'+key,'hard') for key,(description,reference,inputs) in TASKS.items()]

def grade(key,source):
    if key not in TASKS: raise ValueError('Unknown coding task')
    _,reference,inputs=TASKS[key]
    passed=0
    for variables in inputs:
        try:
            actual=evaluate(source,variables)
            expected=evaluate(reference,variables)
            passed+=int(type(actual) is type(expected) and actual==expected)
        except (ValueError,SyntaxError,ArithmeticError,RecursionError):
            pass
    return int(passed==len(inputs)),f'Restricted expression interpreter: {passed}/{len(inputs)} hidden inputs passed'
