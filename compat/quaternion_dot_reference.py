"""Capture Quaternion.dot observations without embedding Blender source code.

blender --background --factory-startup --python-exit-code 1 \\
  --python compat/quaternion_dot_reference.py -- /tmp/quaternion-dot-reference.json
"""
import json
from pathlib import Path
import random
import sys

import bpy
from mathutils import Quaternion, Vector


def operand(kind, values):
    if kind == 'quaternion': return Quaternion(values)
    if kind == 'vector': return Vector(values)
    if kind == 'tuple': return tuple(values)
    if kind == 'iterator': return iter(values)
    if kind == 'generator': return (x for x in values)
    if kind == 'range': return range(*values)
    if kind == 'dict': return {x: None for x in values}
    if kind == 'bytes': return bytes(values)
    return values


specs = []
pairs = [([1,0,0,0],[0,1,0,0]), ([.5]*4,[-.5]*4), ([0]*4,[1,2,3,4]),
         ([3.1,-1.2,5.3,2.4],[1.1,-2.2,3.3,-4.4])]
for a,b in pairs:
    for kind in ('quaternion','vector','tuple','list','iterator','generator'):
        specs.append(dict(a=a,other=b,kind=kind))
for kind, values in (('range',[1,5]),('dict',[1,2,3,4]),('bytes',[1,2,3,4])):
    specs.append(dict(a=[1,2,3,4],other=values,kind=kind))
for values in ([],[1],[1,2,3],[1,2,3,4,5],None,3,'1234',
               [1,2,3,'4'],[[1]]*4,[1,2,3,4,'bad']):
    specs.append(dict(a=[1,2,3,4],other=values,kind='list'))
for kind in ('iterator','generator'):
    for values in ([1,2,3],[1,2,3,4,5],[1,2,3,'4']):
        specs.append(dict(a=[1,2,3,4],other=values,kind=kind))

rng = random.Random(20261130)
for index in range(40):
    scale=(1e-15,.001,1,1e5)[index%4]
    specs.append(dict(a=[rng.uniform(-1,1)*scale for _ in range(4)],
                      other=[rng.uniform(-1,1)*scale for _ in range(4)],
                      kind=('quaternion','tuple','iterator','vector')[index%4]))
# Cancellation distinguishes float32 products and sums from wider arithmetic.
for a,b in (([1e10,1,1e10,0],[1,1,-1,0]),
            ([1e10,1,-1e10,1],[1,1,1,1]),
            ([1.1,2.2,3.3,4.4],[2.2,-1.1,4.4,-3.3]),
            ([1e-30]*4,[1e-15]*4),
            ([-0.0]*4,[1]*4), ([-0.0,0.0,-0.0,0.0],[1]*4)):
    for kind in ('quaternion','tuple','iterator'):
        specs.append(dict(a=a,other=b,kind=kind))

records=[]
for spec in specs:
    quaternion=Quaternion(spec['a']);other=operand(spec['kind'],spec['other'])
    before=[float(x).hex() for x in quaternion]
    other_before=list(other) if isinstance(other,(Quaternion,Vector,list,tuple)) else None
    try:
        result=quaternion.dot(other)
        assert type(result) is float
        observed={'result':result.hex()}
    except (TypeError,ValueError) as error:observed={'error':type(error).__name__}
    assert [float(x).hex() for x in quaternion]==before
    if other_before is not None:assert list(other)==other_before
    records.append(dict(**spec,**observed))
Path(sys.argv[sys.argv.index('--')+1]).write_text(
    '{"blender": '+json.dumps(bpy.app.version_string)+', "cases": [\n'+
    ',\n'.join(json.dumps(row) for row in records)+'\n]}\n')
print('QUATERNION_DOT_REFERENCE_OK: %d cases' % len(records))
