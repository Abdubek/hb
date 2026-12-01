"""Capture Matrix.invert fallback semantics without embedding Blender source.

blender --background --factory-startup --python-exit-code 1 \\
  --python compat/matrix_invert_reference.py -- /tmp/matrix-invert-reference.json
"""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix


def fallback(kind, matrix):
    if kind == 'match': return Matrix.Diagonal(tuple(2**i for i in range(len(matrix))))
    if kind == 'self': return matrix
    if kind.startswith('identity'): return Matrix.Identity(int(kind[-1]))
    if kind == 'rectangle': return Matrix(((1,0,0),(0,1,0)))
    if kind == 'tuple': return ((1,0),(0,1))
    if kind == 'false': return False
    return None


specs=[]
for size in (2,3,4):
    for singular in (False,True):
        rows=[[float(2**i) if i==j else 0. for j in range(size)] for i in range(size)]
        if singular: rows[-1][-1]=0.
        for kind in ('omitted','none','match','self','identity2','identity3','identity4',
                     'rectangle','tuple','false','keyword','extra'):
            specs.append(dict(rows=rows,kind=kind))
for rows in (((1,0,0),(0,1,0)),((1,0),(0,1),(0,0))):
    for kind in ('omitted','none','match','false','keyword','extra'):
        specs.append(dict(rows=rows,kind=kind))

records=[]
for spec in specs:
    matrix=Matrix(spec['rows']);view=matrix[0];kind=spec['kind']
    other=fallback(kind,matrix)
    try:
        if kind=='keyword': result=matrix.invert(fallback=other)
        elif kind=='extra': result=matrix.invert(other,other)
        elif kind=='omitted': result=matrix.invert()
        else: result=matrix.invert(other)
        assert result is None
        observed={'returned_none':True}
    except (TypeError,ValueError) as error: observed={'error':type(error).__name__}
    observed['matrix']=[list(row) for row in matrix]
    observed['row_view']=list(view)
    observed['fallback']=[list(row) for row in other] if isinstance(other,Matrix) else None
    if 'error' not in observed:
        matrix[0][0]+=7
        if isinstance(other,Matrix): other[-1][-1]+=9
        observed['mutated_matrix']=[list(row) for row in matrix]
        observed['mutated_row_view']=list(view)
        observed['mutated_fallback']=[list(row) for row in other] if isinstance(other,Matrix) else None
    records.append(dict(**spec,**observed))
Path(sys.argv[sys.argv.index('--')+1]).write_text(
    '{"blender": '+json.dumps(bpy.app.version_string)+', "cases": [\n'+
    ',\n'.join(json.dumps(row) for row in records)+'\n]}\n')
print('MATRIX_INVERT_REFERENCE_OK: %d cases' % len(records))
