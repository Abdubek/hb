"""Numbering API iterables must not bypass preflight or change runtime geometry."""
import unittest

import test_cli
import test_server


GOLDEN = test_cli.ROOT / 'compat/golden/m3_checker_enumerate.py'
PRELUDE = 'import bpy,bmesh\nfrom mathutils import Vector,Matrix\n'
CASES = [
    ('for i,obj in enumerate(bpy.context.selected_objects):\n    obj.unsupported_magic()',
     ['bpy.types.Object.unsupported_magic']),
    ('for i,obj in enumerate(bpy.data.objects,start=3):\n    obj.unsupported_magic()',
     ['bpy.types.Object.unsupported_magic']),
    ('for i,value in enumerate([Vector((1,2,3))]):\n    value.freeze()',
     ['mathutils.Vector.freeze']),
    ('values=enumerate([Matrix.Identity(3)])\nnext(values)[1].unsupported_magic()',
     ['mathutils.Matrix.unsupported_magic']),
    ('pair=list(enumerate([Vector((1,2,3))]))[0]\npair[1].freeze()',
     ['mathutils.Vector.freeze']),
    ('values=[v for i,v in enumerate([Vector((1,2,3))])]\nvalues[0].freeze()',
     ['mathutils.Vector.freeze']),
    ('next(v for i,v in enumerate([Vector((1,2,3))])).freeze()',
     ['mathutils.Vector.freeze']),
    ('def numbered(values):return enumerate(values,start=-2)\n'
     'for i,v in numbered([Vector((1,2,3))]):\n    v.freeze()',
     ['mathutils.Vector.freeze']),
    ('def consume(values):\n    for i,v in enumerate(values):v.freeze()\n'
     'consume([Vector((1,2,3))])', ['mathutils.Vector.freeze']),
    ('def consume(values=[Vector((1,2,3))]):\n'
     '    for i,v in enumerate(values):v.freeze()\nconsume()', ['mathutils.Vector.freeze']),
    ('for i,(obj,value) in enumerate(((bpy.context.object,Vector((1,2,3))),)):\n'
     '    obj.unsupported_magic()\n    value.freeze()',
     ['bpy.types.Object.unsupported_magic','mathutils.Vector.freeze']),
    ('mesh=bmesh.new()\nfor i,v in enumerate(mesh.verts):v.unsupported_magic()',
     ['bmesh.types.BMVert.unsupported_magic']),
    ('for i,row in enumerate(Matrix.Identity(3)):\n    row.freeze()',
     ['mathutils.Vector.freeze']),
    ('values={i:v for i,v in enumerate([Vector((1,2,3))])}\nvalues[0].freeze()',
     ['mathutils.Vector.freeze']),
    ('for i,(j,v) in enumerate(enumerate([Vector((1,2,3))])):\n    v.freeze()',
     ['mathutils.Vector.freeze']),
    ('def numbered(values):return list(enumerate(values))\n'
     'def first(values):return numbered(values)[0][1]\n'
     'first([Vector((1,2,3))]).freeze()', ['mathutils.Vector.freeze']),
    ('values=[Vector((1,2,3))] if True else [bpy.context.object]\n'
     'for i,value in enumerate(values):value.unsupported_magic()',
     ['mathutils.Vector.unsupported_magic','bpy.types.Object.unsupported_magic']),
    ("for i,world in enumerate([bpy.data.worlds.new('W')]):\n"
     '    world.node_tree.nodes.remove(None)', ['bpy.types.World.node_tree.nodes.remove']),
]
CONTROL = '''import bpy
for i in range(2):
    bpy.ops.mesh.primitive_cube_add()
    bpy.context.object.name='Part'+str(i)
first=bpy.data.objects['Part0'];second=bpy.data.objects['Part1']
first.location=(3,2,1);first.scale=(1,1,1)
second.location=(6,2,2);second.scale=(2,1,1)
for vertex in first.data.vertices:
    vertex.co.z*=2
'''


class CheckerEnumerate(unittest.TestCase):
    setUp = test_cli.CLI.setUp
    tearDown = test_cli.CLI.tearDown
    hb = test_cli.CLI.hb
    script = test_cli.CLI.script
    exchange = test_server.Server.exchange

    def test_numbered_elements_keep_api_candidates(self):
        for source, expected in CASES:
            with self.subTest(source=source):
                errors = self.hb('check', self.script(PRELUDE + source), ok=False)['errors']
                self.assertEqual(len(errors), len(expected), errors)
                for path in expected:
                    self.assertTrue(any(path in error['message'] for error in errors), errors)

    def test_named_functions_and_api_aliases_are_not_builtin_enumerate(self):
        cases = [
            'def enumerate(values):return values\nenumerate([Vector((1,2,3))])[0].freeze()',
            "enumerate=bpy.data.objects.get\nenumerate('Cube').unsupported_magic()",
            "def get(enumerate):return enumerate('Cube')\n"
            'get(bpy.data.objects.get).unsupported_magic()',
        ]
        for source in cases:
            with self.subTest(source=source):
                errors = self.hb('check', self.script(PRELUDE + source), ok=False)['errors']
                expected = 'mathutils.Vector.freeze' if '.freeze()' in source else 'bpy.types.Object.unsupported_magic'
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(expected, errors[0]['message'])

    def test_numbered_model_matches_direct_scene_and_glb(self):
        self.hb('check', GOLDEN)
        self.hb('run', GOLDEN, '--out', 'numbered.glb')
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        scene = test_cli.revision(self.path / 'scene.hb')['scene']
        self.assertEqual(scene, test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual([obj['location'] for obj in scene['objects']], [[3,2,1],[6,2,2]])
        self.assertEqual((self.path / 'numbered.glb').read_bytes(), (self.path / 'control.glb').read_bytes())

    def test_mcp_rejects_before_side_effects_and_recovers(self):
        source = ("import bpy\nopen('executed','w').write('started')\n"
                  "world=bpy.data.worlds.new('Enumerated')\nworld.use_nodes=True\n"
                  'for i,value in enumerate([world]):\n'
                  '    value.node_tree.nodes.remove(next(iter(value.node_tree.nodes)))\n')
        replies = self.exchange('--mcp', [
            test_server.request(0, 'initialize', {'protocolVersion': '2025-11-25',
                                                 'clientInfo': {}, 'capabilities': {}}),
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            test_server.request(1, 'tools/call', {'name': 'hb_run', 'arguments': {'code': source}}),
            test_server.request(2, 'tools/call', {'name': 'hb_run', 'arguments': {
                'code': GOLDEN.read_text(), 'args': ['--out', 'mcp.glb']}}),
            test_server.request(3, 'tools/call', {'name': 'hb_query',
                                                'arguments': {'args': ['stats']}}),
        ], self.path)
        payload = replies[1]['result']['structuredContent']
        self.assertTrue(replies[1]['result']['isError'])
        self.assertIn('errors', payload, payload)
        self.assertEqual(len(payload['errors']), 1, payload)
        self.assertIn('bpy.types.World.node_tree.nodes.remove', payload['errors'][0]['message'])
        self.assertFalse((self.path / 'executed').exists())
        self.assertFalse(replies[2]['result']['isError'], replies[2])
        self.assertEqual(replies[3]['result']['structuredContent']['result']['objects'], 2)
        self.assertEqual(replies[3]['result']['structuredContent']['revision'], replies[2]['result']['structuredContent']['revision'])
        self.hb('run', self.script(CONTROL), '--scene', 'control.hb', '--out', 'control.glb')
        self.assertEqual(test_cli.revision(self.path / 'scene.hb')['scene'], test_cli.revision(self.path / 'control.hb')['scene'])
        self.assertEqual((self.path / 'mcp.glb').read_bytes(), (self.path / 'control.glb').read_bytes())
