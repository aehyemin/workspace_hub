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
                    model='demo',token='secret-test',autoUpdate='on',windowsProxy='on')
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
            self.assertTrue(self.server.windows_proxy)
            self.assertEqual(self.server.config['token'],'secret-test')
            values.update(token='',clear=True)
            connections.configure(self.server,values,self.app)
            connections.init(self.server)
            connections.restore(self.server,self.app)
            self.assertFalse(self.server.config['token'])

    def test_online_diagnostics_do_not_expose_addresses(self):
        from urllib.error import HTTPError, URLError
        from ssl import SSLCertVerificationError
        from socket import gaierror
        cases = [
            (HTTPError('https://private.invalid',407,'private',{},None),'HTTP 407'),
            (URLError(SSLCertVerificationError('private')),'TLS_CERT'),
            (URLError(gaierror('private')),'DNS'),
            (TimeoutError('private'),'TIMEOUT'),
            (ValueError('redirect'),'REDIRECT')
        ]
        for exc,code in cases:
            with self.subTest(code=code), mock.patch('updater.download',side_effect=exc):
                r=updater.check(self.server,self.app,True)
                self.assertTrue(r['diagnostic'].startswith(code))
                self.assertNotIn('private',r['diagnostic'])
                self.assertFalse(r['connected'])

    def test_online_error_does_not_hide_local_check(self):
        (self.work/'Updates'/'workspace_hub-main.zip').write_bytes(archive(release(2)))
        with mock.patch('updater.download',return_value=b'<!doctype html>private'):
            r=updater.check(self.server,self.app,True)
            self.assertEqual(r['localBuild'],2)
            self.assertFalse(r['online'])
            self.assertTrue(r['diagnostic'].startswith('HTML'))
        broken=release(2)
        broken['reader.js']=b'other'
        (self.work/'Updates'/'workspace_hub-main.zip').write_bytes(archive(broken))
        r=updater.check(self.server,self.app,False)
        self.assertTrue(r['localErrors'][0].startswith('HASH'))
        self.assertNotIn('next',r)

    def test_proxy_is_explicit_and_still_validates(self):
        self.server.windows_proxy=True
        with mock.patch('updater.download') as plain, mock.patch('updater.windows_download') as proxied:
            proxied.return_value=archive(release(2))
            self.assertTrue(updater.check(self.server,self.app,True)['online'])
            proxied.return_value=b'<html>gateway</html>'
            self.assertTrue(updater.check(self.server,self.app,True)['diagnostic'].startswith('HTML'))
            self.assertIsNone(self.server.pending)
            plain.assert_not_called()

    def test_proxy_errors(self):
        for status,code in [(407,'HTTP 407'),(21,'PROXY_NONE'),(22,'REDIRECT'),(24,'TIMEOUT'),(25,'TLS')]:
            with self.assertRaises(Exception) as caught:
                updater.windows_result(status,b'')
            self.assertTrue(updater.diagnostic(caught.exception,'download').startswith(code))

    def test_download_details(self):
        from urllib.error import URLError
        from http.client import IncompleteRead
        for reason,expected in [
            (OSError("Tunnel connection failed: 407 AuthenticationRequired"),"HTTP 407"),
            (OSError("Tunnel connection failed: 407"),"HTTP 407"),
            (OSError("Tunnel connection failed: 403 private-name"),"PROXY HTTP 403"),
            (OSError(10051,"private-name"),"NETWORK · OSError 10051"),
            (IncompleteRead(b"private-name"),"INCOMPLETE"),
        ]:
            with self.subTest(expected=expected):
                msg=updater.download_error(URLError(reason),False)
                self.assertTrue(msg.startswith(expected),msg)
                self.assertNotIn("private-name",msg)
        with mock.patch("updater.download",side_effect=URLError(OSError("Tunnel connection failed: 407"))):
            result=updater.check(self.server,self.app,True)
            self.assertIn("Windows 프록시 인증",result["diagnostic"])
            self.assertFalse(result["connected"])
            self.assertEqual(self.data.read_text(),"preserve")


class RepositoryDownloadTests(TestCase):
    def test_size_limit_and_proxy(self):
        blob=b"x"*(updater.MAX+1)
        with mock.patch("updater.urllib.request.build_opener") as make:
            response=make.return_value.open.return_value.__enter__.return_value
            response.read.return_value=blob
            self.assertEqual(len(updater.repo_download("demo/test","main",False)),len(blob))
            response.read.assert_called_once_with(64*1024*1024+1)
        self.assertIs(updater.windows_result(0,blob,updater.REPO_MAX),blob)
        with self.assertRaises(ValueError):
            updater.windows_result(0,blob)
        with self.assertRaises(ValueError):
            updater.windows_result(23,b"",updater.REPO_MAX)

    def test_commit_time_and_large_branch(self):
        server=SimpleNamespace(windows_proxy=True)
        sha="1"*40
        item=dict(sha=sha,message="fix\nbody",committer={"date":"2026-12-29T01:05:00Z"})
        with mock.patch.object(updater,"windows_download",return_value=json.dumps(item).encode()) as win:
            result=updater.public_commit(server,"demo/test",sha)
            self.assertEqual(result["subject"],"fix")
            self.assertEqual(result["committedAt"],1798506300000)
            self.assertEqual(updater.public_commit(server,"demo/test",sha),result)
            self.assertEqual(win.call_count,1)
            win.return_value=json.dumps([dict(sha=sha,commit=item)]).encode()
            self.assertEqual(updater.public_commit(server,"demo/test","","work/demo")["commit"],sha)
            self.assertIn("work%2Fdemo",win.call_args.args[0])
            win.side_effect=TimeoutError()
            self.assertEqual(updater.public_commit(server,"demo/test","2"*40),{})
