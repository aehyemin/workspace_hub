from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock
from zipfile import ZipFile

import connections
import key_store
import local_hub
import updater


def release(build):
    files={n:b'# version '+str(build).encode()+b'\n' for n in updater.FILES}
    files[updater.META]=json.dumps(dict(repository='aehyemin/workspace_hub',build=build,
        sha256={n:updater.sha(b) for n,b in files.items()})).encode()
    return files


def archive(files):
    buf=BytesIO()
    with ZipFile(buf,'w') as z:
        for k,v in files.items():
            z.writestr('workspace_hub-main/'+k,v)
    return buf.getvalue()


class UpdateTests(TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        self.app=root/'app'
        (self.app/'.agent').mkdir(parents=True)
        for name,raw in release(1).items():
            (self.app/name).write_bytes(raw)
        self.work=local_hub.prepare(root/'work',self.app)
        self.server=SimpleNamespace(workspace=self.work,team=None,folder=root,vault=None,ids=set())
        connections.init(self.server)
        self.data=self.work/'.hub-state.json'
        self.data.write_text('preserve')

    def test_online(self):
        with mock.patch('updater.download',return_value=archive(release(2))):
            r=updater.check(self.server,self.app,True)
            self.assertTrue(r['online'])
            result=updater.install(self.app,self.work,r['stamp'],self.server)
            self.assertEqual(updater.snapshot(self.app),release(2))
            self.assertEqual(updater.snapshot(Path(result['backup'])),release(1))
            self.assertEqual(self.data.read_text(),'preserve')
            self.assertNotIn('next',updater.check(self.server,self.app,True))

    def test_failed_network_and_tampering(self):
        with mock.patch('updater.download',side_effect=OSError):
            self.assertFalse(updater.check(self.server,self.app,True)['connected'])
        bundle=release(2)
        bundle["hub.py"]=b'changed'
        with self.assertRaises(ValueError):
            updater.unpack(archive(bundle))
        bundle=release(2)
        bundle["../outside"]=b'x'
        with self.assertRaises(ValueError):
            updater.unpack(archive(bundle))
        self.assertEqual(updater.snapshot(self.app),release(1))

    def test_offline_and_rollback(self):
        f=self.work/'Updates'/'workspace_hub-main.zip'
        f.write_bytes(archive(release(2)))
        info=updater.check(self.server,self.app,False)
        self.assertFalse(info['online'])
        f.write_bytes(archive(release(3)))
        with self.assertRaises(ValueError):
            updater.install(self.app,self.work,info['stamp'])
        info=updater.check(self.server,self.app,False)
        original=updater.replace
        def fail(path,raw):
            if path.name=='hub.py':raise OSError('locked')
            original(path,raw)
        with mock.patch('updater.replace',side_effect=fail),self.assertRaises(OSError):
            updater.install(self.app,self.work,info['stamp'])
        self.assertEqual(updater.snapshot(self.app),release(1))

    def test_windows_key_lifecycle(self):
        path=self.app.parent/'config.json'
        values=dict(project=str(self.app),workspace=str(self.work),url='https://example.invalid/chat',
                    model='demo',token='secret-test',autoUpdate='on')
        stored={}
        def vault(c,token=None):
            k=key_store.target(c)
            if token is not None:stored[k]=token
            return stored.get(k,'')
        with mock.patch.dict("os.environ",{},clear=True),mock.patch('connections.settings_file',return_value=path),\
             mock.patch('key_store.AVAILABLE',True),mock.patch('key_store.access',side_effect=vault):
            connections.init(self.server)
            r=connections.configure(self.server,values,self.app)
            self.assertNotIn('secret-test',json.dumps(r)+path.read_text())
            connections.init(self.server)
            connections.restore(self.server,self.app)
            self.assertTrue(self.server.auto_update)
            self.assertEqual(self.server.config['token'],'secret-test')
            values.update(token='',clear=True)
            connections.configure(self.server,values,self.app)
            connections.init(self.server)
            connections.restore(self.server,self.app)
            self.assertFalse(self.server.config['token'])
