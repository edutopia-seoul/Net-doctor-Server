from pathlib import Path
import ast,itertools,json
p=Path(__file__).resolve().parents[1]/'verification-engine/scoring.py'
nodes=[n for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ['_status_rank','_at_least']]
ns={};exec(compile(ast.Module(body=nodes,type_ignores=[]),'<guard order extraction>','exec'),ns)
rows=[]
for current,requested in itertools.product(['unknown','normal','warning','critical'],repeat=2):
 result=ns['_at_least'](current,requested);rank=ns['_status_rank']
 assert rank(result)==max(rank(current),rank(requested))>=rank(current)
 rows.append({'current':current,'requested':requested,'result':result,'monotonic':True})
assert len(rows)==16
(Path(__file__).parent/'guard_order16.json').write_text(json.dumps({'property':'rank(at_least(c,r)) = max(rank(c),rank(r)) >= rank(c)','cases':rows},indent=2)+'\n')
print('16/16 order checks PASS')
