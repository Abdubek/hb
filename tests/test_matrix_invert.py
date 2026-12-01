"""Fallback inversion must not corrupt transforms reused by a modeling script."""
import unittest

import test_cli
import test_server


PRELUDE = '''import bpy
from mathutils import Matrix
bpy.ops.mesh.primitive_cube_add()
obj=bpy.context.object
'''
MODEL = PRELUDE + '''fallback=Matrix.Translation((2,3,4))
transform=Matrix.Diagonal((1,0,1,1))
row=transform[0]
translation=transform.translation
assert transform.invert(fallback) is None
row[0]=2
translation.x+=1
fallback.translation.y+=2
obj.location=translation
for vertex in obj.data.vertices:
    vertex.co=fallback @ vertex.co
'''
CONTROL = PRELUDE + '''obj.location=(3,3,4)
for vertex in obj.data.vertices:
    vertex.co.x+=2
    vertex.co.y+=5
    vertex.co.z+=4
'''


class MatrixInvert(unittest.TestCase):
    setUp = test_cli.CLI.setUp
    tearDown = test_cli.CLI.tearDown
    hb = test_cli.CLI.hb
    script = test_cli.CLI.script
    exchange = test_server.Server.exchange

    def test_reused_fallback_matches_direct_scene_and_glb(self):
        self.hb('check', self.script(MODEL))
        self.hb('run', self.script(MODEL), '--out', 'invert.glb')
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        actual = test_cli.revision(self.path / 'scene.hb')['scene']
        self.assertEqual(actual, test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual(actual['objects'][0]['location'], [3, 3, 4])
        self.assertEqual(sorted({v[0] for v in actual['meshes'][0]['vertices']}), [1, 3])
        self.assertEqual((self.path / 'invert.glb').read_bytes(), (self.path / 'control.glb').read_bytes())

    def test_independent_storage_row_views_and_self_fallback(self):
        self.hb('run', self.script('''from mathutils import Matrix
for size in (2,3,4):
    fallback=Matrix.Identity(size)
    matrix=Matrix.Diagonal(tuple([1]*(size-1)+[0]))
    row=matrix[0]
    assert matrix.invert(fallback) is None
    row[0]=7
    assert matrix[0][0]==7 and fallback[0][0]==1
    fallback[1][1]=9
    assert matrix[1][1]==1
    matrix[0]=tuple([3]+[0]*(size-1))
    assert row[0]==3 and fallback[0][0]==1
    singular=Matrix.Diagonal(tuple([1]*(size-1)+[0]))
    before=[list(row) for row in singular]
    assert singular.invert(singular) is None
    assert [list(row) for row in singular]==before
    regular=Matrix.Diagonal(tuple(2**i for i in range(size)))
    assert regular.invert(None) is None
    assert tuple(regular[i][i] for i in range(size))==tuple(2.**-i for i in range(size))
'''))

    def test_invalid_fallbacks_do_not_mutate_or_commit(self):
        self.hb('run', self.script('''from mathutils import Matrix
for singular in (False,True):
    for other in (False,7,((1,0),(0,1)),Matrix.Identity(2),Matrix.Identity(4),
                  Matrix(((1,0,0),(0,1,0)))):
        matrix=Matrix.Diagonal((1,0 if singular else 2,1))
        before=[list(row) for row in matrix]
        try:matrix.invert(other)
        except TypeError:pass
        else:raise AssertionError('Invalid fallback accepted')
        assert [list(row) for row in matrix]==before
matrix=Matrix.Diagonal((1,0,1))
for call,error in ((lambda:matrix.invert(None),ValueError),
                   (lambda:matrix.invert(None,None),ValueError),
                   (lambda:matrix.invert(fallback=Matrix.Identity(3)),TypeError)):
    try:call()
    except error:pass
    else:raise AssertionError('Invalid inversion accepted')
assert matrix[1][1]==0
'''))
        self.hb('run', self.script(CONTROL))
        before = (self.path / 'scene.hb').read_bytes()
        history = set((self.path / 'scene.hb.revisions').iterdir())
        result = self.hb('run', self.script('import bpy\nfrom mathutils import Matrix\n'
            'bpy.context.object.location.x=9\nMatrix.Identity(3).invert(Matrix.Identity(2))'), ok=False)
        self.assertEqual(result['error']['code'], 'SCRIPT_ERROR')
        self.assertEqual((self.path / 'scene.hb').read_bytes(), before)
        self.assertEqual(set((self.path / 'scene.hb.revisions').iterdir()), history)
        self.assertFalse((self.path / 'scene.hb.lock').exists())

    def test_mcp_uses_independent_fallback_and_recovers_after_rejection(self):
        replies = self.exchange('--mcp', [
            test_server.request(0, 'initialize', {'protocolVersion': '2025-11-25',
                                                 'clientInfo': {}, 'capabilities': {}}),
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            test_server.request(1, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': MODEL, 'args': ['--out', 'mcp.glb']}}),
            test_server.request(2, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': 'import bpy\nfrom mathutils import Matrix\n'
                        'bpy.context.object.location.x=9\nMatrix.Identity(3).invert(False)'}}),
            test_server.request(3, 'tools/call', {'name': 'hb_query',
                                                'arguments': {'args': ['stats']}}),
        ], self.path)
        self.assertFalse(replies[1]['result']['isError'], replies[1])
        self.assertTrue(replies[2]['result']['isError'])
        self.assertEqual(replies[2]['result']['structuredContent']['error']['code'], 'SCRIPT_ERROR')
        self.assertEqual(replies[3]['result']['structuredContent']['revision'], replies[1]['result']['structuredContent']['revision'])
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        self.assertEqual(test_cli.revision(self.path / 'scene.hb')['scene'], test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual((self.path / 'mcp.glb').read_bytes(), (self.path / 'control.glb').read_bytes())
