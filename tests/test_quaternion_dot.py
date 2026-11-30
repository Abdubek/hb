"""Quaternion dot inputs and arithmetic must drive real orientation decisions."""
import unittest

import test_cli
import test_server


PRELUDE = '''import bpy
from mathutils import Quaternion
bpy.ops.mesh.primitive_cube_add()
obj=bpy.context.object
obj.rotation_mode='QUATERNION'
'''
MODEL = PRELUDE + '''rotation=Quaternion((-.5,-.5,-.5,-.5))
if rotation.dot((1,0,0,0))<0:
    rotation=Quaternion(-component for component in rotation)
alignment=rotation.dot(iter((1,0,0,0)))
assert type(alignment) is float and alignment==.5
obj.rotation_quaternion=rotation
obj.location=(0,0,alignment*2)
for vertex in obj.data.vertices:
    vertex.co.x*=1+alignment
'''
CONTROL = PRELUDE + '''obj.rotation_quaternion=(.5,.5,.5,.5)
obj.location=(0,0,1)
for vertex in obj.data.vertices:
    vertex.co.x*=1.5
'''


class QuaternionDot(unittest.TestCase):
    setUp = test_cli.CLI.setUp
    tearDown = test_cli.CLI.tearDown
    hb = test_cli.CLI.hb
    script = test_cli.CLI.script
    exchange = test_server.Server.exchange

    def test_orientation_selection_matches_direct_scene_and_glb(self):
        self.hb('check', self.script(MODEL))
        self.hb('run', self.script(MODEL), '--out', 'dot.glb')
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        actual = test_cli.revision(self.path / 'scene.hb')['scene']
        self.assertEqual(actual, test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual(actual['objects'][0]['location'], [0, 0, 1])
        self.assertEqual(sorted({v[0] for v in actual['meshes'][0]['vertices']}), [-1.5, 1.5])
        self.assertEqual((self.path / 'dot.glb').read_bytes(), (self.path / 'control.glb').read_bytes())

    def test_float32_cancellation_signed_zero_and_live_views(self):
        self.hb('run', self.script('''import bpy
from mathutils import Quaternion,Vector
bpy.ops.mesh.primitive_cube_add()
obj=bpy.context.object
obj.rotation_mode='QUATERNION'
obj.rotation_quaternion=(.5,.5,.5,.5)
view=obj.rotation_quaternion
before=tuple(view)
other=Quaternion((1,0,0,0))
value=view.dot((1,0,0,0))
assert type(value) is float and value==.5
assert view.dot(other)==.5 and tuple(other)==(1,0,0,0)
assert view.dot(Vector((1,0,0,0)))==.5
assert view.dot(iter(view))==1 and tuple(view)==before
assert Quaternion((1e10,1,-1e10,1)).dot(Quaternion((1,1,1,1)))==1
assert Quaternion((-0.0,)*4).dot((1,1,1,1)).hex()=='-0x0.0p+0'
'''))

    def test_errors_preserve_operands_saved_scene_and_history(self):
        self.hb('run', self.script('''from mathutils import Quaternion
quaternion=Quaternion((1,2,3,4));before=tuple(quaternion)
for other,error in ((None,TypeError),(3,TypeError),('1234',TypeError),
                    ([1,2,3,'4'],TypeError),([],ValueError),
                    ([1,2,3],ValueError),([1,2,3,4,5],ValueError),
                    ([1,2,3,4,'bad'],ValueError)):
    try:quaternion.dot(other)
    except error:pass
    else:raise AssertionError('Invalid dot operand accepted')
    assert tuple(quaternion)==before
for call in (lambda:quaternion.dot(),lambda:quaternion.dot(quaternion,quaternion),
             lambda:quaternion.dot(other=quaternion)):
    try:call()
    except TypeError:pass
    else:raise AssertionError('Invalid call accepted')
'''))
        self.hb('run', self.script(CONTROL))
        before = (self.path / 'scene.hb').read_bytes()
        history = set((self.path / 'scene.hb.revisions').iterdir())
        result = self.hb('run', self.script('import bpy\nbpy.context.object.location.x=9\n'
            'bpy.context.object.rotation_quaternion.dot((1,0,0))'), ok=False)
        self.assertEqual(result['error']['code'], 'SCRIPT_ERROR')
        self.assertEqual((self.path / 'scene.hb').read_bytes(), before)
        self.assertEqual(set((self.path / 'scene.hb.revisions').iterdir()), history)
        self.assertFalse((self.path / 'scene.hb.lock').exists())

    def test_mcp_runs_orientation_model_and_recovers_after_invalid_dot(self):
        replies = self.exchange('--mcp', [
            test_server.request(0, 'initialize', {'protocolVersion': '2025-11-25',
                                                 'clientInfo': {}, 'capabilities': {}}),
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            test_server.request(1, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': MODEL, 'args': ['--out', 'mcp.glb']}}),
            test_server.request(2, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': 'import bpy\nbpy.context.object.location.x=9\n'
                        'bpy.context.object.rotation_quaternion.dot((1,0,0))'}}),
            test_server.request(3, 'tools/call', {'name': 'hb_query',
                                                'arguments': {'args': ['stats']}}),
        ], self.path)
        self.assertFalse(replies[1]['result']['isError'], replies[1])
        self.assertTrue(replies[2]['result']['isError'])
        self.assertEqual(replies[2]['result']['structuredContent']['error']['code'], 'SCRIPT_ERROR')
        self.assertEqual(replies[3]['result']['structuredContent']['result']['objects'], 1)
        self.assertEqual(replies[3]['result']['structuredContent']['revision'], replies[1]['result']['structuredContent']['revision'])
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        self.assertEqual(test_cli.revision(self.path / 'scene.hb')['scene'], test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual((self.path / 'mcp.glb').read_bytes(), (self.path / 'control.glb').read_bytes())
