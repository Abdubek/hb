import math,bpy
from mathutils import Vector,Matrix,Quaternion,Euler
HB_SYMBOLS={
'mathutils.Matrix':'Mutable square float32 matrices of size 2, 3 or 4',
'mathutils.Matrix.Identity':'Identity matrix', 'mathutils.Matrix.Translation':'Homogeneous translation matrix',
'mathutils.Matrix.Rotation':'Axis-angle rotation matrix','mathutils.Matrix.Scale':'Uniform or directional scaling matrix',
'mathutils.Matrix.Diagonal':'Diagonal matrix','mathutils.Matrix.copy':'Independent copy',
'mathutils.Matrix.inverted':'Inverse with optional fallback','mathutils.Matrix.invert':'invert(fallback=None, /); inverse in place or independent copy of a same-sized Matrix fallback; validate before mutation',
'mathutils.Matrix.transposed':'Transposed copy','mathutils.Matrix.transpose':'In-place transpose',
'mathutils.Matrix.determinant':'Matrix determinant','mathutils.Matrix.to_3x3':'Resize to 3x3','mathutils.Matrix.to_4x4':'Resize to 4x4',
'mathutils.Matrix.to_quaternion':'Rotation quaternion from a matrix','mathutils.Matrix.to_euler':'Euler rotation from a matrix',
'mathutils.Matrix.translation':'Mutable homogeneous translation vector',
'mathutils.Euler':'Mutable float32 Euler angles, six rotation orders','mathutils.Euler.x':'X angle','mathutils.Euler.y':'Y angle','mathutils.Euler.z':'Z angle',
'mathutils.Euler.order':'Rotation order','mathutils.Euler.copy':'Independent copy','mathutils.Euler.to_matrix':'Rotation matrix','mathutils.Euler.to_quaternion':'Rotation quaternion','mathutils.Euler.zero':'Zero angles',
'mathutils.Quaternion':'Float32 quaternion from components or axis and angle','mathutils.Quaternion.copy':'Independent copy',
'mathutils.Quaternion.w':'Scalar component','mathutils.Quaternion.x':'X component','mathutils.Quaternion.y':'Y component','mathutils.Quaternion.z':'Z component',
'mathutils.Quaternion.magnitude':'Quaternion norm','mathutils.Quaternion.normalize':'Normalize in place','mathutils.Quaternion.normalized':'Normalized copy',
'mathutils.Quaternion.conjugate':'Conjugate in place','mathutils.Quaternion.conjugated':'Conjugated copy','mathutils.Quaternion.invert':'Invert in place','mathutils.Quaternion.inverted':'Inverted copy',
'mathutils.Quaternion.to_matrix':'3x3 rotation matrix','mathutils.Quaternion.to_euler':'Euler conversion in six orders','mathutils.Quaternion.dot':'dot(other, /); exactly four numeric iterable components; nonmutating float with float32 products and left-to-right sums',
'mathutils.Vector.to_track_quat':'Track signed local axis toward vector with world Z as up; quaternion signs are rotation-equivalent',
'bpy.types.Object.rotation_euler.x':'Mutable X Euler angle','bpy.types.Object.rotation_euler.y':'Mutable Y Euler angle','bpy.types.Object.rotation_euler.z':'Mutable Z Euler angle',
'bpy.types.Object.rotation_euler.to_matrix':'Object rotation matrix','bpy.types.Object.rotation_euler.to_quaternion':'Object rotation quaternion',
}
def close(a,b):return all(abs(x-y)<1e-5 for x,y in zip(a,b))
def flat(m):return [v for row in m for v in row]
for order in ('XYZ','XZY','YXZ','YZX','ZXY','ZYX'):
 e=Euler((.2,-.3,.4),order);assert e.order==order
 m=e.to_matrix();q=e.to_quaternion();assert close(flat(m),flat(q.to_matrix()))
 assert close(flat(m),flat(m.to_euler(order).to_matrix()))
 assert close(flat(m),flat(q.to_euler(order).to_matrix()))
 ec=e.copy();ec.x=.9;assert abs(e.x-.2)<1e-6;ec.zero();assert tuple(ec)==(0,0,0)
for n in (2,3,4):
 m=Matrix.Identity(n);assert m.determinant()==1
 assert close(flat(m),flat(m.inverted()))
 mc=m.copy();mc[0][0]=2;assert m[0][0]==1 and mc[0][0]==2
 d=Matrix.Diagonal(tuple(range(1,n+1)));assert abs(d.determinant()-math.factorial(n))<1e-5
 assert close(flat(d@d.inverted()),flat(m))
t=Matrix.Translation((1,2,3));assert tuple(t.translation)==(1,2,3)
t.translation.z=4;assert tuple(t@Vector((2,3,4)))==(3,5,8)
t.translation=(0,0,0);assert close(flat(t),flat(Matrix.Identity(4)))
r=Matrix.Rotation(.4,4,'Z');assert close(flat(r.transposed()),flat(r.inverted()))
r.transpose();r.invert();assert close(flat(r),flat(Matrix.Rotation(.4,4,'Z')))
assert close(flat(Matrix.Scale(2,3)),flat(Matrix.Diagonal((2,2,2))))
assert close(flat(Matrix.Scale(3,3,Vector((1,0,0)))),flat(Matrix.Diagonal((3,1,1))))
q=Quaternion((0,0,1),.4);v=Vector((1,2,3));assert close(q@v,q.to_matrix()@v)
c=q.copy();c.conjugate();assert close(c,q.conjugated());c.invert();assert close(c,q)
c=Quaternion((2,1,3,4));c.normalize();assert abs(c.magnitude-1)<1e-6
assert abs(c.dot(c)-1)<1e-6
for d in ((1,2,3),(0,0,-1),(0,0,1),(1,0,0),(0,1,0),(-2,3,-4)):
 q=Vector(d).to_track_quat('-Z','Y');assert close(q@Vector((0,0,-1)),Vector(d).normalized())
bpy.ops.mesh.primitive_cube_add();o=bpy.context.object
o.rotation_euler=Vector((2,-4,-3)).to_track_quat('-Z','Y').to_euler()
o.rotation_euler.z+=.1
assert close(flat(o.rotation_euler.to_matrix()),flat(o.rotation_euler.to_quaternion().to_matrix()))

assert tuple(Quaternion((0,0,0,0)).normalized())==(0,1,0,0)
assert tuple(Quaternion((0,0,0),1))==(1,0,0,0)

assert tuple(Quaternion((1e-30,0,0,0)).normalized())==(0,1,0,0)
assert tuple(Quaternion((1e-30,0,0,0)).inverted())==tuple(Quaternion((1e-30,0,0,0)))
assert abs(Quaternion((0,0,0,0)).to_euler().x-math.pi)<1e-6
assert tuple(Matrix.Diagonal((0,0,0)).to_quaternion())==(1,0,0,0)
assert abs(Matrix.Diagonal((-1,1,1)).to_euler().z-math.pi)<1e-6
assert close(flat(Quaternion((2,1,3,4)).to_euler().to_matrix()),flat(Quaternion((2,1,3,4)).normalized().to_matrix()))

# Native input/error classes and exact float results, including cancellation.
import json,os
def dot_operand(kind,values):
 if kind=='quaternion':return Quaternion(values)
 if kind=='vector':return Vector(values)
 if kind=='tuple':return tuple(values)
 if kind=='iterator':return iter(values)
 if kind=='generator':return (x for x in values)
 if kind=='range':return range(*values)
 if kind=='dict':return {x:None for x in values}
 if kind=='bytes':return bytes(values)
 return values

with open(os.path.join(os.path.dirname(__file__),'../fixtures/quaternion-dot-reference.json')) as source:
 reference=json.load(source)
for row in reference['cases']:
 quaternion=Quaternion(row['a']);other=dot_operand(row['kind'],row['other'])
 before=[float(x).hex() for x in quaternion]
 other_before=list(other) if isinstance(other,(Quaternion,Vector,list,tuple)) else None
 try:result=quaternion.dot(other)
 except (TypeError,ValueError) as error:
  assert type(error).__name__==row.get('error'),(row,error)
 else:
  assert 'error' not in row and type(result) is float,row
  assert result.hex()==row['result'],(row,result.hex())
 assert [float(x).hex() for x in quaternion]==before
 if other_before is not None:assert list(other)==other_before


# Native Matrix.invert fallback identity, validation and independent storage.
def invert_fallback(kind,matrix):
 if kind=='match':return Matrix.Diagonal(tuple(2**i for i in range(len(matrix))))
 if kind=='self':return matrix
 if kind.startswith('identity'):return Matrix.Identity(int(kind[-1]))
 if kind=='rectangle':return Matrix(((1,0,0),(0,1,0)))
 if kind=='tuple':return ((1,0),(0,1))
 if kind=='false':return False
 return None

with open(os.path.join(os.path.dirname(__file__),'../fixtures/matrix-invert-reference.json')) as source:
 reference=json.load(source)
for spec in reference['cases']:
 matrix=Matrix(spec['rows']);view=matrix[0];kind=spec['kind'];other=invert_fallback(kind,matrix)
 try:
  if kind=='keyword':result=matrix.invert(fallback=other)
  elif kind=='extra':result=matrix.invert(other,other)
  elif kind=='omitted':result=matrix.invert()
  else:result=matrix.invert(other)
  observed={'returned_none':result is None}
 except (TypeError,ValueError) as error:observed={'error':type(error).__name__}
 observed['matrix']=[list(row) for row in matrix];observed['row_view']=list(view)
 observed['fallback']=[list(row) for row in other] if isinstance(other,Matrix) else None
 if 'error' not in observed:
  matrix[0][0]+=7
  if isinstance(other,Matrix):other[-1][-1]+=9
  observed['mutated_matrix']=[list(row) for row in matrix];observed['mutated_row_view']=list(view)
  observed['mutated_fallback']=[list(row) for row in other] if isinstance(other,Matrix) else None
 expected={key:value for key,value in spec.items() if key not in ('rows','kind')}
 assert observed==expected,(spec,observed)
