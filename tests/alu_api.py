"""Check the fixed ALU replay route. --live performs all six builds in a temporary server."""
import argparse
from pathlib import Path
import json
import sys
import threading
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server


def check(port,live):
    origin='http://127.0.0.1:'+str(port)
    def call(data,code):
        req=Request(origin+'/api/run',data=json.dumps(data).encode(),
                    headers={'Origin':origin,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=1850) as response:
                body=json.load(response)
                assert response.status==code
                return body
        except HTTPError as err:
            assert err.code==code and 'error' in json.load(err)
    valid=dict(id='aluprobe-compare',fault=False)
    with patch.object(server.subprocess,'run',side_effect=RuntimeError('unexpected simulation')) as dispatch:
        for change in [dict(fault=True),dict(seed=1),dict(probe='side'),dict(fault=0),dict(id='aluprobe/compare')]:
            call({**valid,**change},400)
        try:
            server.rerun(valid['id'],False,expected_commit='0'*40)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted project binding')
        dispatch.assert_not_called()
    print('PASS five invalid requests and project binding refused',flush=True)
    if live:
        data=call(valid,200)['output']
        assert data.count('Fatal: PROBE_FAIL expected ')==6 and data.count('ALU_CHECK n=10000 ')==6
        assert 'AT_REQ ns=45 id=1 op=0 a=206 b=198' in data
        assert 'PIN_REQ ns=45 id=1 op=0 a=109 b=107' in data
        assert 'PASS 6 builds | 12 ALU UVM runs' in data
        print(data,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as folder,server.make_server(0,Path(folder)/'batches') as srv:
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            check(srv.server_port,parser.parse_args().live)
        finally:
            srv.shutdown()
            thread.join(timeout=5)
