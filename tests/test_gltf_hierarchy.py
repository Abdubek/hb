"""Deep valid glTF ancestors must not abort HB or strand the writer lock."""
import base64
import json
import math
import os
import struct
import subprocess
import unittest

import test_cli
import test_server


# The shell lowers its own stack before exec; the test runner stays untouched.
LIMITED = '''set -e
ulimit -c 0
ulimit -s "$1"
shift
exec "$@"
'''


def document(depth=600, reverse=False):
    nodes=[]
    order=list(reversed(range(depth))) if reverse else list(range(depth))
    for position in range(depth):
        node={'name':f'Node{position:04d}'}
        if position==0:
            node.update(translation=[1,2,3],rotation=[0,0,math.sqrt(.5),math.sqrt(.5)])
        elif position%2:
            node['translation']=[.125,0,0]
        else:
            node['matrix']=[1,0,0,0, 0,1,0,0, 0,0,1,0, .125,0,0,1]
        if position+1<depth:node['children']=[order[position+1]]
        else:node['mesh']=0
        nodes.append(node)
    if reverse:nodes.reverse()
    binary=struct.pack('<9f',0,0,0,1,0,0,0,1,0)
    return {'asset':{'version':'2.0'},'buffers':[{'byteLength':len(binary),
            'uri':'data:application/octet-stream;base64,'+base64.b64encode(binary).decode()}],
            'bufferViews':[{'buffer':0,'byteLength':len(binary)}],
            'accessors':[{'bufferView':0,'componentType':5126,'type':'VEC3','count':3,
                          'min':[0,0,0],'max':[1,1,0]}],
            'meshes':[{'name':'Triangle','primitives':[{'attributes':{'POSITION':0}}]}],
            'nodes':nodes,'scenes':[{'nodes':[order[0]]}],'scene':0}


class GltfHierarchy(unittest.TestCase):
    setUp = test_cli.CLI.setUp
    tearDown = test_cli.CLI.tearDown
    hb = test_cli.CLI.hb
    script = test_cli.CLI.script

    def asset(self, doc, name='asset.gltf'):
        path=self.path/name
        path.write_text(json.dumps(doc))
        return path

    def limited(self, *args, messages=None):
        return subprocess.run(['/bin/sh','-c',LIMITED,'hb-limited-stack','128',str(test_cli.HB),*map(str,args)],
            cwd=self.path,input=None if messages is None else ''.join(json.dumps(v)+'\n' for v in messages),
            capture_output=True,text=True,timeout=30)

    @unittest.skipUnless(os.name=='posix','Requires Unix stack limits')
    def test_deep_forward_and_reverse_hierarchies_match_normal_stack(self):
        for reverse in (False,True):
            with self.subTest(reverse=reverse):
                path=self.asset(document(reverse=reverse))
                normal=f'normal-{reverse}.hb';limited=f'limited-{reverse}.hb'
                self.hb('import',path,'--scene',normal)
                expected=test_cli.revision(self.path/normal)
                self.hb('export','normal.glb','--scene',normal)
                result=self.limited('import',path,'--scene',limited)
                self.assertEqual(result.returncode,0,result.stderr+result.stdout)
                self.assertTrue(json.loads(result.stdout)['ok'])
                self.assertEqual(test_cli.revision(self.path/limited),expected)
                self.assertFalse((self.path/(limited+'.lock')).exists())
                self.hb('export','limited.glb','--scene',limited)
                self.assertEqual((self.path/'limited.glb').read_bytes(),(self.path/'normal.glb').read_bytes())

    def test_bpy_import_retains_parent_order_and_world_geometry(self):
        depth=24
        for reverse in (False,True):
            with self.subTest(reverse=reverse):
                path=self.asset(document(depth,reverse))
                scene=f'operator-{reverse}.hb'
                source=('import bpy\nfrom mathutils import Vector\n'
                        f'bpy.ops.import_scene.gltf(filepath={str(path)!r})\n'
                        f'leaf=bpy.data.objects["Node{depth-1:04d}"]\n'
                        'assert len(bpy.data.objects)=='+str(depth)+'\n'
                        f'assert leaf.parent.name=="Node{depth-2:04d}"\n'
                        'points=[leaf.matrix_world @ vertex.co for vertex in leaf.data.vertices]\n'
                        f'expected=((1,-3,{2+(depth-1)*.125}),(1,-3,{3+(depth-1)*.125}),(0,-3,{2+(depth-1)*.125}))\n'
                        'for point,target in zip(points,expected):\n'
                        '    assert max(abs(a-b) for a,b in zip(point,target))<1e-5\n')
                self.hb('check',self.script(source))
                self.hb('run',self.script(source),'--scene',scene,'--out','operator.glb')
                self.assertEqual(len(test_cli.revision(self.path/scene)['scene']['objects']),depth)

    def test_invalid_hierarchies_preserve_scene_and_history(self):
        self.hb('run',self.script('import bpy\nbpy.ops.mesh.primitive_cube_add()'))
        before=(self.path/'scene.hb').read_bytes()
        history=set((self.path/'scene.hb.revisions').iterdir())
        cases=[]
        doc=document(3);doc['nodes'][2]['children']=[0];cases.append(doc)
        doc=document(3);doc['nodes'][1]['children']=[0,2]
        doc['scenes'][0]['nodes']=[2];cases.append(doc)  # Cycle reached through ancestors only.
        doc=document(3);doc['nodes'][0]['children'].append(2);cases.append(doc)
        doc=document(3);doc['nodes'][2]['children']=[99];cases.append(doc)
        doc=document(3);doc['scenes'][0]['nodes']=[0,0];cases.append(doc)
        for doc in cases:
            with self.subTest(doc=doc):
                path=self.asset(doc)
                self.assertEqual(self.hb('import',path,ok=False)['error']['code'],'IMPORT_ERROR')
                source=('import bpy\nbpy.context.object.location.x=9\n'
                        f'bpy.ops.import_scene.gltf(filepath={str(path)!r})')
                self.assertEqual(self.hb('run',self.script(source),ok=False)['error']['code'],'SCRIPT_ERROR')
                self.assertEqual((self.path/'scene.hb').read_bytes(),before)
                self.assertEqual(set((self.path/'scene.hb.revisions').iterdir()),history)
                self.assertFalse((self.path/'scene.hb.lock').exists())

    @unittest.skipUnless(os.name=='posix','Requires Unix stack limits')
    def test_limited_stack_servers_continue_after_invalid_and_deep_imports(self):
        valid=self.asset(document(), 'deep.gltf')
        invalid=document(3);invalid['nodes'][2]['children']=[0]
        bad=self.asset(invalid,'cyclic.gltf')
        for mode in ('--jsonrpc','--mcp'):
            with self.subTest(mode=mode):
                scene=mode[2:]+'.hb';messages=[]
                if mode=='--mcp':
                    messages=[test_server.request(0,'initialize',{'protocolVersion':'2025-11-25',
                              'clientInfo':{},'capabilities':{}}),
                              {'jsonrpc':'2.0','method':'notifications/initialized'}]
                operations=[('import',{'args':[str(bad)]}),('import',{'args':[str(valid)]}),
                            ('query',{'args':['stats']}),('export',{'args':[mode[2:]+'.glb']}),('log',{})]
                for identifier,(command,arguments) in enumerate(operations,1):
                    arguments={**arguments,'scene':scene}
                    messages.append(test_server.request(identifier,'tools/call',{'name':'hb_'+command,
                                    'arguments':arguments}) if mode=='--mcp' else
                                    test_server.request(identifier,command,arguments))
                process=self.limited('serve',mode,messages=messages)
                self.assertEqual(process.returncode,0,process.stderr+process.stdout)
                replies=[json.loads(line) for line in process.stdout.splitlines()]
                if mode=='--mcp':
                    replies=replies[1:]
                    bodies=[reply['result']['structuredContent'] for reply in replies]
                    self.assertTrue(replies[0]['result']['isError'])
                    self.assertTrue(all(not reply['result']['isError'] for reply in replies[1:]))
                    error=bodies[0]['error']
                else:
                    error=replies[0]['error']['data']
                    bodies=[None]+[reply['result'] for reply in replies[1:]]
                self.assertEqual([reply['id'] for reply in replies],[1,2,3,4,5])
                self.assertEqual(error['code'],'IMPORT_ERROR')
                self.assertEqual(bodies[2]['result']['objects'],600)
                self.assertEqual(len(bodies[4]['revisions']),1)
                self.assertEqual(len(test_cli.revision(self.path/scene)['scene']['objects']),600)
                self.assertFalse((self.path/(scene+'.lock')).exists())
