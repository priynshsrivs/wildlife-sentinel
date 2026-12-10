"""Isolated SITL benchmarks. No real inference, external dispatch, or browser timing."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import gc
import json
import logging
import os
from pathlib import Path
import platform
import sqlite3
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def summary(values):
    import numpy as np
    return {'n':len(values),'mean_ms':float(np.mean(values)),
            'p50_ms':float(np.percentile(values,50)),
            'p95_ms':float(np.percentile(values,95)),
            'max_ms':float(max(values))}


async def queue_check(path):
    from ai_service.offline_queue import DelayTolerantQueue
    q=DelayTolerantQueue(path)
    semaphore=asyncio.Semaphore(8)
    expected={f'sitl-{i}':{'sequence':i,'simulated':True} for i in range(1000)}
    async def write(key,payload):
        async with semaphore:
            return await asyncio.to_thread(q.enqueue,payload,'MEDIUM',key)
    jobs=[write(k,v) for k,v in expected.items() for _ in range(2)]
    started=time.perf_counter();await asyncio.gather(*jobs)
    elapsed=time.perf_counter()-started
    gc.collect()
    reopened=DelayTolerantQueue(path)
    recovered={x.item_id:x.payload for x in reopened.get_pending(2000)}
    conn=sqlite3.connect(path)
    mode=conn.execute('PRAGMA journal_mode').fetchone()[0];conn.close()
    assert expected==recovered
    gc.collect()
    return {'attempts':2000,'unique':1000,'recovered':len(recovered),'payload_equality':True,
            'concurrency':8,'elapsed_s':elapsed,'journal_mode':mode,
            'scope':'asynchronous callers, thread-offloaded synchronous SQLite writes; clean object reopen only'}


async def stream_check():
    from ai_service.risk_engine import calculate_combined_risk
    channel=asyncio.Queue()
    async def producer(modality):
        for event in range(100):
            await asyncio.sleep(0)
            risk='HIGH' if event%2==0 else 'LOW'
            await channel.put((event,modality,{'risk_level':risk,'confidence':0.9,'detections':[]}))
    producers=[asyncio.create_task(producer(m)) for m in ['vision','audio']]
    pairs={};counts={}
    for _ in range(200):
        event,modality,payload=await channel.get();pairs.setdefault(event,{})[modality]=payload
    await asyncio.gather(*producers)
    for pair in pairs.values():
        result=calculate_combined_risk(pair['vision'],pair['audio'])['combined_risk']
        counts[result]=counts.get(result,0)+1
    assert counts=={'CRITICAL':50,'LOW':50}
    return {'observations':200,'paired_events':100,'outcomes':counts,'scope':'synthetic risk records, not media inference or false-positive estimation'}


def payload(i):
    return {'camera_id':'CAM_MANUAL_FEED','latitude':12.9698,'longitude':79.1559,
            'threat_level':'MEDIUM','detections':[{'label':f'sitl_person_{i}','confidence':0.9,
            'bbox':[10,10,20,20],'kind':'object'}],'modality':'Fused','vision_confidence':0.9,
            'audio_confidence':0.8,'model_versions':{'vision':'synthetic','audio':'synthetic'},
            'observed_at':datetime.now(timezone.utc).isoformat()}


async def api_check(main, auth):
    import httpx
    results=[]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url='http://sitl') as client:
        for i in range(10):
            r=await client.post('/api/edge/telemetry',headers=auth,json=payload(-100-i));r.raise_for_status()
        for concurrency in [1,8]:
            times=[];sem=asyncio.Semaphore(concurrency)
            async def request(i):
                async with sem:
                    start=time.perf_counter()
                    r=await client.post('/api/edge/telemetry',headers=auth,json=payload(concurrency*1000+i))
                    times.append((time.perf_counter()-start)*1000)
                    assert r.status_code==200 and r.json()['persisted']
            await asyncio.gather(*(request(i) for i in range(200)))
            results.append({'concurrency':concurrency,'http_200':200,**summary(times)})
    return results


def websocket_check(main, auth):
    from fastapi.testclient import TestClient
    # One shared portal, while explicitly suppressing model and worker startup.
    @asynccontextmanager
    async def isolated_lifespan(app):
        yield
    main.app.router.lifespan_context=isolated_lifespan
    client=TestClient(main.app)
    client.__enter__()
    ticket=client.post('/api/auth/ws-ticket',headers=auth).json()['ticket']
    samples=[];acknowledged=0
    with client.websocket_connect('/ws/alerts?ticket='+ticket) as ws:
        with ThreadPoolExecutor(max_workers=1) as pool:
            for i in range(30):
                start=time.perf_counter()
                future=pool.submit(client.post,'/api/edge/telemetry',headers=auth,json=payload(9000+i))
                msg=ws.receive_json()
                samples.append((time.perf_counter()-start)*1000)
                assert msg['type']=='NEW_ALERT'
                ws.send_json({'type':'ACK','event_id':msg['event_id']})
                receipt=future.result(timeout=10)
                assert receipt.status_code==200
                acknowledged+=int(receipt.json()['frontend_notified'])
    client.__exit__(None,None,None)
    assert acknowledged==30
    return {**summary(samples),'acknowledged':acknowledged,
            'scope':'in-process TestClient receive; excludes browser rendering, TCP and real inference'}


def main():
    with tempfile.TemporaryDirectory() as scratch:
        os.environ['DATA_DIR']=scratch
        os.environ['DATABASE_PATH']=str(Path(scratch)/'unused.db')
        os.environ['DISCORD_WEBHOOK_URL']=''
        from backend import main as api, security
        from backend.database import Store
        from backend.realtime import manager
        logging.getLogger().setLevel(logging.ERROR)
        api.store=Store(Path(scratch)/'api.db',Path(scratch)/'images');api.store.initialize()
        security.API_TOKENS={'admin':'sitl-local-test-token'}
        security.SERVICE_TOKEN=''
        api.config.DISCORD_WEBHOOK_URL=''
        api.limiter.enabled=False
        manager.connections.clear();manager.pending.clear();security.tickets.clear()
        auth={'Authorization':'Bearer sitl-local-test-token'}
        result={'host':{'os':platform.platform(),'python':sys.version.split()[0],
                       'cpu':platform.processor(),'logical_cpus':os.cpu_count()},
                'queue':asyncio.run(queue_check(Path(scratch)/'queue.db')),
                'streams':asyncio.run(stream_check()),
                'api':asyncio.run(api_check(api,auth)),
                'websocket':websocket_check(api,auth),
                'limitations':['one local run','rate limiter disabled','ASGI in process; no network',
                               'synthetic telemetry bypasses inference','no React paint timing',
                               'no crash/power-loss/elapsed-blackout test','production files untouched']}
        gc.collect()
    Path(__file__).with_name('sitl_results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
