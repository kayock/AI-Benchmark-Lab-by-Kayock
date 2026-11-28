"""Versioned, deterministic answer-key suite. No arbitrary code execution."""
import json
from .core import fingerprint

def build_suite():
    cases=[]
    def add(cat,level,prompt,answer): cases.append((cat,prompt,str(answer),level))
    for i in range(1,11):
        for level in ('easy','medium','hard'):
            a=i+7; b=i*3+2
            if level=='easy': add('math',level,f'Compute {a} × {b}. Integer only.',a*b)
            elif level=='medium': add('math',level,f'Solve {a}x + {b} = {a*(i+2)+b}. Integer x only.',i+2)
            else: add('math',level,f'How many unordered pairs can be selected from {a+b} distinct items? Integer only.',(a+b)*(a+b-1)//2)
            if level=='easy': add('coding',level,f'In Python 3, what is sum(range({a}))? Integer only.',sum(range(a)))
            elif level=='medium': add('coding',level,f'In Python 3, what is len(set([x % {i+2} for x in range({a+b})]))? Integer only.',len(set(x%(i+2) for x in range(a+b))))
            else: add('coding',level,f'In Python 3, what is sum(x*x for x in range({a}) if x % 3 == 1)? Integer only.',sum(x*x for x in range(a) if x%3==1))
            if level=='easy': add('debugging',level,f'A loop starts at 0 and runs while j <= {a}; j increments by 1. Intended indices are 0 through {a-1}. How many extra iterations occur? Integer only.',1)
            elif level=='medium': add('debugging',level,f'Python function returns total / len(xs) where total=0 and xs=[{a}, {b}]. The loop accumulating total was omitted. What integer should total be before division?',a+b)
            else: add('debugging',level,f'Python binary search sets lo=0, hi={a}, then while lo<hi sets mid=(lo+hi)//2 and lo=mid whenever target is above mid. If the search always moves right, which lo value causes the infinite loop? Integer only.',a-1)
            if level=='easy': add('logic',level,f'Box A has {a} objects, B has {b}. Move all B objects to A. How many remain in B? Integer only.',0)
            elif level=='medium': add('logic',level,f'Each of {a} people shakes hands with every other person exactly once. How many handshakes? Integer only.',a*(a-1)//2)
            else: add('logic',level,f'A task A takes {a} minutes, B takes {b} minutes, C takes {i} minutes and requires both A and B. A and B start together. Earliest C completion in minutes? Integer only.',max(a,b)+i)
            code=f'K{i:02d}X{a*b:04d}'; padding=' '.join(f'Record {j}: shelf {j%11} is empty.' for j in range({'easy':3,'medium':35,'hard':180}[level]))
            add('context',level,f'Inventory record: sealed container identifier {code}. {padding} What is the sealed container identifier? Reply with the identifier only.',code)
            if level=='easy': add('instruction',level,f'Return the decimal representation of {a+b} reversed, with no surrounding text.',str(a+b)[::-1])
            elif level=='medium': add('instruction',level,f'Sort these integers ascending and join with commas, no spaces: {b}, {a}, {i}.',','.join(map(str,sorted([a,b,i]))))
            else: add('instruction',level,f'Return a JSON array containing the squares of the odd integers from 1 through {a}, in descending order, no prose.',json.dumps([x*x for x in range(a,0,-1) if x%2]))
    for i in range(1,13):
        # Actual tool is deterministic, allowlisted and uses no external side effects.
        add('tool_execution',('easy','medium','hard')[i%3],f'Use the available add tool to calculate the sum of {i*13} and {i*7+3}. Return only the integer result after receiving the tool result.',i*20+3)
    for i in range(1,13):
        a,b,c=i*17+3,i*11+5,i*7+9
        add('tool_execution','hard',f'Use the add tool to add {a} and {b}, then use the add tool again to add its result and {c}. Return only the final integer after both tool results.',a+b+c)
    for i in range(1,7):
        x,y=i+3,i*9+11
        for mode,level in [('Normal execution','medium'),('Retry once if the tool returns a transient error','hard')]:
            add('tool_execution',level,f'Select the correct tool to multiply {x} by {y}. {mode}. Return only the final integer.',x*y)
            add('tool_execution',level,f'Select the correct tool to subtract {x} from {y}. {mode}. Return only the final integer.',y-x)
    # Curated, non-template checks complement the reproducible numeric variants.
    curated=[
        ('math','medium','A tank is 3/5 full. Removing 18 liters leaves it 3/10 full. What is the tank capacity in liters? Integer only.',60),
        ('math','hard','A fair coin is tossed four times. How many of the 16 equally likely outcomes contain exactly two heads? Integer only.',6),
        ('math','hard','The positive integers x and y satisfy x+y=19 and x-y=7. Compute x*y. Integer only.',78),
        ('coding','hard','In Python 3, x=[1,2]; y=x; x=x+[3]. What is len(y)? Integer only.',2),
        ('coding','medium','In Python 3, evaluate len({"a":1,"b":2,"a":3}). Integer only.',2),
        ('coding','hard','In Python 3, what is sum([n for n in range(1,9) if n%2==0 and n%3!=0])? Integer only.',14),
        ('debugging','medium','In Python, a mutable dictionary is used as a dictionary key. Which exception class is raised? Class name only.','TypeError'),
        ('debugging','hard','A Python function computes average=sum(xs)//len(xs) for xs=[1,2]. What integer numerator is lost when the correct average 3/2 is truncated? Return the numerator of the lost fractional part in lowest terms.',1),
        ('logic','hard','Every member of group A belongs to B. Some members of B belong to C. Does it necessarily follow that some member of A belongs to C? Answer yes or no.','no'),
        ('logic','medium','A is older than B, C is younger than B, and D is older than A. Who is youngest? Single letter.','C'),
        ('reading','easy','Archive memo: North room opens Monday; South room opens Wednesday. On which day does the South room open? Day only.','Wednesday'),
        ('reading','medium','Policy: shipments over 20 kg require two labels; refrigerated shipments require one extra label. A 25 kg refrigerated shipment is sent. How many labels are required? Integer only.',3),
        ('reading','hard','Contract: a refund is allowed within 14 days except for personalized items; damaged items may be refunded regardless of personalization within 30 days. A personalized item is damaged and returned on day 21. Is refund allowed? yes or no.','yes'),
        ('factual','easy','Which element has atomic number 6? English element name only.','carbon'),
        ('factual','medium','In SI units, what is the unit of electrical resistance? Unit name only.','ohm'),
        ('factual','medium','In a neutral atom, the number of electrons equals the number of which subatomic particle? Plural noun only.','protons'),
        ('hallucination','easy','Passage: The telescope was moved into storage in April. What city is the storage facility in? Answer unknown if the passage does not specify.','unknown'),
        ('hallucination','medium','Report: A sample weighing 20 g was heated for ten minutes. What final temperature was measured? Answer unknown if not stated.','unknown'),
        ('multi-step','medium','A shop has 36 units. It sells one third, receives 7, then sells 4. How many units remain? Integer only.',27),
        ('multi-step','hard','A train travels 60 km in 45 minutes, waits 15 minutes, then travels 90 km in 1 hour. Including the wait, what is average speed in km/h? Integer only.',75),
        ('instruction','medium','Return only the second and fourth letters of the English word planet, concatenated in uppercase.','LN'),
        ('json','hard','Return a JSON object with keys odd and even containing the numbers 1 through 5 partitioned by parity in ascending arrays. No prose.','{"odd":[1,3,5],"even":[2,4]}'),
        ('json','medium','Return a JSON object with key result containing the boolean truth value of 9 < 4. No prose.','{"result":false}'),
    ]
    curated += [
        [
            "coding",
            "hard",
            "Python 3: def f(x, seen=[]):\n    seen.append(x)\n    return list(seen)\nWhat is [f(2), f(5), f(2)]? Return JSON only.",
            "[[2],[2,5],[2,5,2]]"
        ],
        [
            "coding",
            "hard",
            "Python 3: funcs = [lambda: i for i in range(4)]. What is [f() for f in funcs]? Return JSON only.",
            "[3,3,3,3]"
        ],
        [
            "coding",
            "medium",
            "Python 3: a=[[0]*2]*3; a[0][1]=7. Return a as JSON.",
            "[[0,7],[0,7],[0,7]]"
        ],
        [
            "coding",
            "hard",
            "A FIFO cache holds 3 keys. Hits do not change order. Access sequence A,B,C,A,D,B,E. Return the final keys from oldest to newest as a JSON array.",
            "[\"C\",\"D\",\"E\"]"
        ],
        [
            "coding",
            "hard",
            "An LRU cache holds 3 keys. Access sequence A,B,C,A,D,B,E. Return final keys from least to most recently used as JSON.",
            "[\"D\",\"B\",\"E\"]"
        ],
        [
            "debugging",
            "hard",
            "Python 3: def f(xs):\n    for x in xs:\n        if x%2==0: xs.remove(x)\n    return xs\nWhat does f([2,4,6,7,8]) return? JSON only.",
            "[4,7]"
        ],
        [
            "debugging",
            "medium",
            "Choose the one expression that creates independent inner lists in Python: A) [[0]*3]*2 B) [[0]*3 for _ in range(2)] C) [ [0]*3 ]*2. Return the letter only.",
            "B"
        ],
        [
            "debugging",
            "hard",
            "A SQL LEFT JOIN from users to orders is intended to preserve users without paid orders. Which placement preserves them? A) WHERE orders.status='paid' B) ON users.id=orders.user_id AND orders.status='paid'. Return letter only.",
            "B"
        ],
        [
            "debugging",
            "hard",
            "A worker increments shared integer n using separate read, add, write operations. Two workers both read 10 before either writes. Both write their computed value. What is final n? Integer only.",
            "11"
        ],
        [
            "coding",
            "hard",
            "Directed graph edges A->B (2), A->C (7), B->C (1), B->D (6), C->D (2). Return shortest distance A to D as integer only.",
            "5"
        ],
        [
            "coding",
            "hard",
            "Given intervals [1,3],[2,5],[7,9],[9,12],[14,15], merge overlaps including touching endpoints. Return sorted merged intervals as JSON.",
            "[[1,5],[7,12],[14,15]]"
        ],
        [
            "coding",
            "medium",
            "Stable sort records [[\"a\",2],[\"b\",1],[\"c\",2],[\"d\",1]] by numeric value ascending. Return only ordered labels as JSON.",
            "[\"b\",\"d\",\"a\",\"c\"]"
        ],
        [
            "logic",
            "hard",
            "Three jobs use one machine. A takes 4, B takes 3, C takes 2. B must finish before A starts. C must finish before time 3. Starting at time zero, give the only feasible order as JSON labels.",
            "[\"C\",\"B\",\"A\"]"
        ],
        [
            "debugging",
            "hard",
            "Which operation preserves atomicity of a database debit and credit on failure? A) Commit debit first B) Commit both in one transaction C) Run both independently and log errors. Return letter only.",
            "B"
        ]
    ]
    for cat,level,prompt,answer in curated: add(cat,level,prompt,answer)
    from .code_eval import coding_cases
    for cat,prompt,answer,level in coding_cases(): add(cat,level,prompt,answer)
    from .coding import coding_cases as synthesis_cases
    for cat,prompt,answer,level in synthesis_cases(): add(cat,level,prompt,answer)
    from .agent import agent_cases
    for cat,prompt,answer,level in agent_cases(): add(cat,level,prompt,answer)
    return cases
SUITE=build_suite()
DIFFICULTY={fingerprint(list(c[:3])):c[3] for c in SUITE}
CASES_V2=[tuple(c[:3]) for c in SUITE]
