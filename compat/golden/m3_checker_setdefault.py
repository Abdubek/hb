"""setdefault keeps cached API objects visible without changing Python semantics."""
import bpy
from mathutils import Matrix, Vector


def remember_point(config, value=Vector((1, 2, 3))):
    config.setdefault('point', value)


def remember_object(config, value):
    config.setdefault('object', value)


bpy.ops.mesh.primitive_cube_add()
objects = {}
object_alias = objects
remember_object(object_alias, bpy.context.object)
obj = objects['object']
points = {}
remember_point(points)
obj.location = points['point']
transforms = {'inner': {}}
transforms['inner'].setdefault('matrix', Matrix.Diagonal((2, 3, 1)))
transform = transforms['inner']['matrix']
for vertex in obj.data.vertices:
    vertex.co = transform @ vertex.co
worlds = {}
world = worlds.setdefault('world', bpy.data.worlds.new('Cache'))
world.color = (.1, .2, .3)
bpy.context.scene.world = worlds['world']
assert tuple(obj.location) == (1, 2, 3)
assert sorted({vertex.co.y for vertex in obj.data.vertices}) == [-3, 3]

stored = Vector((4, 5, 6))
fallback = Vector((7, 8, 9))
values = {'point': stored}
insert = values.setdefault
assert insert('point', fallback) is stored and values['point'] is stored
assert insert('missing', fallback) is fallback and values['missing'] is fallback
assert values.setdefault('none') is None and 'none' in values

calls = []


def make():
    calls.append('made')
    return Vector((0, 0, 1))


assert values.setdefault('point', make()) is stored
assert calls == ['made']  # Python evaluates the default even when the key exists.
original = {}
copied = original.copy()
copied.setdefault('point', fallback)
assert original == {} and copied['point'] is fallback
