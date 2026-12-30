"""Exercise metadata sharing, refresh and persistent local GETs without running simulations."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server


def check_updates(tmp):
    source=tmp/'chapter.json'
    source.write_text('one',encoding='utf-8')
    scans=[]
    def load(watch,indexes):
        scans.append(indexes)
        watch[source]=server.signature(source)
        return dict(chapter=source.read_text(encoding='utf8')),{}
    with patch.object(server,'library',load):
        catalog=server.Catalog()
        with ThreadPoolExecutor(4) as workers:
            pages=list(workers.map(lambda _:catalog.get()[2],range(12)))
        assert len(scans)==1 and len(set(pages))==1
        source.write_text('two chapters',encoding='utf8')
        assert catalog.get()[0]['chapter']=='two chapters' and len(scans)==2
        catalog.created-=65
        assert catalog.get()[0]['chapter']=='two chapters' and len(scans)==3
        source.unlink()
        try:
            catalog.get()
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('missing manifest silently reused')
        source.write_text('new lesson',encoding='utf8')
        assert catalog.get()[0]['chapter']=='new lesson'
        assert len(scans)==5
    print('PASS concurrent metadata reuse, manifest edit, refresh, missing input and recovery')


def check_requests(tmp):
    pristine,files=server.library()
    with server.make_server(0,tmp) as srv:
        th=threading.Thread(target=srv.serve_forever,kwargs={'poll_interval':.05},daemon=True)
        th.start()
        conn=HTTPConnection('127.0.0.1',srv.server_port,timeout=15)
        try:
            ports=set()
            p=next(x for x in pristine['projects'] if x['id']=='spi-master')
            key=p['logKey']
            for url in ['/','/app.js','/api/health','/api/library','/api/library','/api/text/'+key]:
                conn.request('GET',url)
                response=conn.getresponse()
                assert response.status==200 and response.version==11
                data=response.read()
                assert int(response.getheader('Content-Length'))==len(data)
                ports.add(conn.sock.getsockname())
                if url=='/api/library':
                    assert json.loads(data)==json.loads(json.dumps(pristine))
                if url.startswith('/api/text/'):
                    assert json.loads(data)['text']==files[key].read_text(encoding='utf-8-sig')
            assert len(ports)==1
            assert srv.course_files==files
            conn.request('POST','/api/run',body='{}',headers={'Content-Type':'application/json'})
            resp=conn.getresponse()
            assert resp.status==403 and resp.will_close
            resp.read()
            assert conn.sock is None
            conn.request('GET','/api/health',body=b'')
            resp=conn.getresponse()
            assert json.loads(resp.read())['app']==server.APP
        finally:
            conn.close()
            srv.shutdown()
            th.join(5)
    print('PASS six GETs on one socket, identical live catalog and evidence, refused POST closed, new connection healthy')


if __name__=='__main__':
    with TemporaryDirectory() as folder:
        check_updates(Path(folder))
        check_requests(Path(folder))
