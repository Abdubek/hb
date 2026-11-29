"""setdefault results and cached values retain API provenance in preflight."""
import unittest

import test_cli
import test_server


GOLDEN = test_cli.ROOT / 'compat/golden/m3_checker_setdefault.py'
CONTROL = '''import bpy
bpy.ops.mesh.primitive_cube_add(location=(1,2,3))
obj=bpy.context.object
for vertex in obj.data.vertices:
    vertex.co.x*=2
    vertex.co.y*=3
world=bpy.data.worlds.new('Cache')
world.color=(.1,.2,.3)
bpy.context.scene.world=world
'''
BAD = '''import bpy
open('executed','w').write('started')
cache={}
alias=cache
alias.setdefault('world',bpy.data.worlds.new('Cache'))
world=cache['world']
world.use_nodes=True
nodes=world.node_tree.nodes
nodes.remove(next(iter(nodes)))
'''


class CheckerSetdefault(unittest.TestCase):
    setUp = test_cli.CLI.setUp
    tearDown = test_cli.CLI.tearDown
    hb = test_cli.CLI.hb
    script = test_cli.CLI.script
    exchange = test_server.Server.exchange

    def test_returned_and_stored_values_keep_api_types(self):
        cases = [
            "{}.setdefault('point',Vector((1,2,3))).freeze()",
            "cache={}\ncache.setdefault('point',Vector((1,2,3)))\ncache['point'].freeze()",
            "cache={}\nalias=cache\nalias.setdefault('point',Vector((1,2,3)))\ncache['point'].freeze()",
            "cache={}\nalias=cache\ncache.setdefault('point',Vector((1,2,3)))\nalias['point'].freeze()",
            "cache={}\nalias=(other:=cache)\nalias.setdefault('point',Vector((1,2,3)))\nother['point'].freeze()",
            "def store(cache,value):cache.setdefault('point',value)\ncache={}\nstore(cache,Vector((1,2,3)))\ncache['point'].freeze()",
            "def store(cache,value=Vector((1,2,3))):cache.setdefault('point',value)\ncache={}\nstore(cache)\ncache['point'].freeze()",
            "def store(cache):return cache.setdefault('point',Vector((1,2,3)))\nstore({}).freeze()",
            "cache={'inner':{}}\ncache['inner'].setdefault('point',Vector((1,2,3)))\ncache['inner']['point'].freeze()",
            "cache={'inner':{'deep':{}}}\ncache['inner']['deep'].setdefault('point',Vector((1,2,3)))\ncache['inner']['deep']['point'].freeze()",
            "cache={}\ncache.setdefault('points',[Vector((1,2,3))])\ncache['points'][0].freeze()",
            "cache={}\ncache.setdefault('points',{'point':Vector((1,2,3))})\ncache['points']['point'].freeze()",
            "cache={}\ninsert=cache.setdefault\ninsert('point',Vector((1,2,3))).freeze()",
            "cache={}\ncache.copy().setdefault('point',Vector((1,2,3))).freeze()",
            "cache={}\ncache.setdefault('matrix',Matrix.Identity(3))\ncache['matrix'].unsupported_magic()",
        ]
        for source in cases:
            with self.subTest(source=source):
                errors = self.hb('check', self.script('from mathutils import Matrix,Vector\n'+source), ok=False)['errors']
                self.assertEqual(len(errors), 1, errors)
                expected = 'mathutils.Matrix.unsupported_magic' if 'Matrix.Identity' in source else 'mathutils.Vector.freeze'
                self.assertIn(expected, errors[0]['message'])

    def test_conservative_unions_and_receiver_boundaries(self):
        source = ("import bpy\nfrom mathutils import Vector\ncache={'point':Vector((1,2,3))}\n"
                  "value=cache.setdefault('point',bpy.context.object)\nvalue.unsupported_magic()")
        errors = self.hb('check', self.script(source), ok=False)['errors']
        self.assertEqual(len(errors), 2, errors)
        for path in ('mathutils.Vector.unsupported_magic', 'bpy.types.Object.unsupported_magic'):
            self.assertTrue(any(path in e['message'] for e in errors), errors)
        source = 'import bpy\nbpy.context.object.setdefault("point",1)'
        errors = self.hb('check', self.script(source), ok=False)['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertIn('bpy.types.Object.setdefault', errors[0]['message'])
        # A method on a copied dict must not insert into the original's type.
        source = ("from mathutils import Vector\ncache={'plain':1}\ncopied=cache.copy()\n"
                  "copied.setdefault('point',Vector((1,2,3)))\ncache['plain'].freeze()")
        self.hb('check', self.script(source))
        # Retaining explicit nested dict shapes must not grow recursive Python
        # helper results without bound during inference.
        source = ('def nested(depth):\n'
                  '    return {"child":{"leaf":nested(depth-1)}} if depth else {}\n'
                  'assert nested(2)["child"]["leaf"]["child"]["leaf"]=={}')
        self.hb('check', self.script(source))
        self.hb('run', self.script(source))

    def test_python_semantics_geometry_and_export_match_control(self):
        self.hb('check', GOLDEN)
        self.hb('run', GOLDEN, '--out', 'setdefault.glb')
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        self.assertEqual(test_cli.revision(self.path / 'scene.hb')['scene'],
                         test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual((self.path / 'setdefault.glb').read_bytes(),
                         (self.path / 'control.glb').read_bytes())

    def test_mcp_rejects_cached_api_error_before_execution_and_recovers(self):
        replies = self.exchange('--mcp', [
            test_server.request(0, 'initialize', {'protocolVersion': '2025-11-25',
                                                 'clientInfo': {}, 'capabilities': {}}),
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            test_server.request(1, 'tools/call', {'name': 'hb_run', 'arguments': {'code': BAD}}),
            test_server.request(2, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': GOLDEN.read_text(), 'args': ['--out', 'mcp.glb']}}),
            test_server.request(3, 'tools/call', {'name': 'hb_query',
                                                'arguments': {'args': ['stats']}}),
        ], self.path)
        self.assertTrue(replies[1]['result']['isError'])
        payload = replies[1]['result']['structuredContent']
        self.assertIn('errors', payload, payload)
        self.assertEqual(len(payload['errors']), 1, payload)
        self.assertIn('bpy.types.World.node_tree.nodes.remove', payload['errors'][0]['message'])
        self.assertFalse((self.path / 'executed').exists())
        self.assertFalse(replies[2]['result']['isError'], replies[2])
        self.assertEqual(replies[3]['result']['structuredContent']['result']['objects'], 1)
        self.assertEqual(replies[3]['result']['structuredContent']['revision'],
                         replies[2]['result']['structuredContent']['revision'])
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        self.assertEqual(test_cli.revision(self.path / 'scene.hb')['scene'],
                         test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual((self.path / 'mcp.glb').read_bytes(),
                         (self.path / 'control.glb').read_bytes())
