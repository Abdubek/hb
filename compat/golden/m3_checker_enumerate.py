"""Runtime controls for numbered API iterables; enumerate remains Python's builtin."""
import bpy
from mathutils import Matrix,Vector

parts=[]
for number in range(2):
    bpy.ops.mesh.primitive_cube_add()
    part=bpy.context.object;part.name='Part'+str(number)
    parts.append(part)
for index,part in enumerate(parts,start=1):
    part.location=(index*3,0,index)
    part.scale=(index,1,1)

def numbered(values,start=1):return enumerate(values,start=start)
for index,vertex in numbered(parts[0].data.vertices):
    vertex.co.z*=2
assert index==8
count,first=next(enumerate(parts,start=-2))
first.location.y=-count
for _,(point,delta) in enumerate(((parts[1].location,Vector((0,2,0))),)):
    point+=delta
locations=[tuple(part.location) for _,part in enumerate(parts)]
assert locations==[(3,2,1),(6,2,2)]
assert sorted({vertex.co.z for _,vertex in enumerate(parts[0].data.vertices)})==[-2,2]

matrix=Matrix.Identity(3)
for index,row in enumerate(matrix,start=1):
    row*=index
assert tuple(matrix[i][i] for i in range(3))==(1,2,3)
assert list(enumerate(Vector((1,2,3)),start=4))==[(4,1),(5,2),(6,3)]
assert [value for _,(_,value) in enumerate(enumerate(('a','b'),start=-1))]==['a','b']
assert list(numbered((),start=10))==[]
iterator=iter((parts[0],parts[1]));pairs=enumerate(iterator,start=-1)
assert next(pairs)==(-1,parts[0]) and next(pairs)==(0,parts[1])
assert list(iterator)==[] and list(pairs)==[]
assert len(list(enumerate((value for value in parts))))==2
