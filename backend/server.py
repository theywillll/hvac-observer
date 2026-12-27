"""Loopback-only standard-library demo/API server. No public deployment support."""
import argparse
import json
import logging
import threading
import time
import uuid
import sqlite3
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from .engine import Engine
from .storage import Store, ROOT
from .simulator import generate, SCENARIOS, demo_baseline
from .profiles import profiles, match
from .calibration import apply_calibration
from .validation import validate
from .current_live import receipt_deadlines, ingest_projection, live_projection
from .current_sessions import session_config_for_source

class Application:
    def __init__(self, db, config, scenario, hardware=False, baseline=None):
        if config.get('observation_only') and not hardware:
            raise ValueError('Use a separate simulator configuration and database')
        self.lock = threading.RLock()
        self.config = config
        self.engine = Engine(config, baseline if hardware else demo_baseline())
        self.store = Store(db, str(uuid.uuid4()), 'hardware' if hardware else 'simulator', config)
        self.latest = None
        self.received = None
        self.current_deadlines = (None,None,None)
        self.last_status_ns = None
        self.current_revoked = False
        self.hardware = hardware
        self.scenario = scenario
        self.error = None
        self.stop = threading.Event()

    def ingest(self, frame):
        with self.lock:
            validate(frame)
            if self.config.get('observation_only') and frame['source'] != 'hardware':
                raise ValueError('Field sessions accept hardware frames only')
            now_ns=time.monotonic_ns()
            deadlines=receipt_deadlines(frame,now_ns)
            projected=ingest_projection(frame,deadlines,now_ns)
            result = self.engine.update(apply_calibration(projected,self.config))
            result['raw_values'] = deepcopy(dict(frame))
            result['calibration'] = self.config.get('calibration',{})
            self.store.save(result)
            self.latest = deepcopy(result)
            self.current_deadlines = deadlines
            self.last_status_ns = now_ns
            self.current_revoked = False
            self.received = time.monotonic()
            self.error = None
            return result

    def acquisition_failed(self, error):
        with self.lock:
            self.error=str(error)
            self.current_revoked=True

    def status(self):
        with self.lock:
            now_ns=time.monotonic_ns()
            age=None if self.received is None else time.monotonic()-self.received
            stale=age is None or age>15 or age<0
            if self.last_status_ns is not None and now_ns<self.last_status_ns:self.current_revoked=True
            self.last_status_ns=now_ns
            blocked='acquisition_error' if self.error is not None else 'clock' if self.current_revoked else 'stale' if stale else None
            latest,live=live_projection(self.latest,self.current_deadlines,now_ns,blocked)
            return dict(latest=latest,current_live=live,stale=stale,error=self.error,simulation=not self.hardware,
                        unit_id=self.config.get("unit_id"), scenario=self.scenario,age_s=age)

def handler_for(app):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body, mime='application/json'):
            data = json.dumps(body,allow_nan=False).encode() if mime == 'application/json' else body
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == '/api/status': return self.respond(200,app.status())
            if parsed.path == '/api/profiles': return self.respond(200,profiles())
            if parsed.path == '/api/profile':
                return self.respond(200, match(query.get('manufacturer',[''])[0],query.get('model',[''])[0]))
            if parsed.path == '/api/history':
                try: limit=max(1,min(2000,int(query.get('limit',['720'])[0])))
                except ValueError: return self.respond(400,{'error':'limit must be an integer'})
                with app.lock: data=app.store.history(limit)
                return self.respond(200,data)
            names = {'/':'index.html','/app.js':'app.js','/current-view.js':'current-view.js','/style.css':'style.css'}
            if parsed.path in names:
                name=names[parsed.path]
                mime={'html':'text/html; charset=utf-8','js':'text/javascript','css':'text/css'}[name.split('.')[-1]]
                return self.respond(200,(ROOT/'dashboard'/name).read_bytes(),mime)
            self.respond(404,{'error':'not found'})

        def do_POST(self):
            # Hardware is ingested inside the process, not via an unauthenticated write API.
            self.respond(405,{'error':'read-only API'})

        def log_message(self, fmt, *args): logging.debug(fmt,*args)
    return Handler

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--db',default='hvac.sqlite3')
    p.add_argument('--config',default=str(ROOT/'config.example.json'))
    p.add_argument('--scenario',choices=SCENARIOS,default='dirty_filter')
    p.add_argument('--source',choices=['simulator','uno','pi','jsonl'],default='simulator')
    p.add_argument('--input',help='JSONL acquisition spool for jsonl source')
    p.add_argument('--baseline',help='Reviewed baseline JSON (hardware only)')
    p.add_argument('--current-session-ledger',help='Existing dedicated local ledger for optional UNO current session')
    p.add_argument('--current-session-authority',help='Expected ledger authority printed at explicit initialization')
    p.add_argument('--speed',type=float,default=20,help='Simulation speed multiplier')
    args=p.parse_args(argv)
    if args.speed <= 0: p.error('speed must be positive')
    config=json.loads(Path(args.config).read_text())
    baseline=json.loads(Path(args.baseline).read_text()) if args.baseline else None
    if args.source != 'simulator' and baseline and baseline.get('synthetic'):
        p.error('Synthetic baselines cannot be used with hardware')
    try:
        if args.current_session_ledger and Path(args.current_session_ledger).resolve()==Path(args.db).resolve():
            raise ValueError('Current session ledger must be separate from measurement database')
        current_session_config=session_config_for_source(
            args.source,args.current_session_ledger,args.current_session_authority)
    except (ValueError,OSError,sqlite3.Error) as exc:p.error(str(exc))
    if config.get('observation_only') and (args.source=='simulator' or args.baseline):
        p.error('Field observation requires hardware and forbids baselines')
    app=Application(args.db,config,args.scenario,args.source!='simulator',baseline)
    def worker():
        try:
            if args.source=='simulator':
                stream=generate(args.scenario,count=10**8,start=datetime.now(timezone.utc))
            else:
                from .acquisition import frames
                stream=frames(args.source,args.input,app.stop,current_session_config=current_session_config)
            for frame in stream:
                if app.stop.is_set(): break
                app.ingest(frame)
                if args.source=='simulator' and app.stop.wait(5/args.speed): break
        except Exception as exc:
            logging.exception('Acquisition stopped')
            app.acquisition_failed(exc)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),handler_for(app))
    thread=threading.Thread(target=worker,daemon=True)
    thread.start()
    print(f'HVAC Observer: http://127.0.0.1:{args.port} | source={args.source}',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        app.stop.set()
        server.server_close()
        thread.join(timeout=3)
        if not thread.is_alive(): app.store.close()

if __name__=='__main__': main()
