"""Record anonymous public requests without headers, cookies or exception bodies."""
import json,threading
from datetime import datetime,timezone
from urllib.parse import urljoin, urlsplit
import requests
from kgga.graph.memory import root
_lock=threading.Lock()

_HOSTS = {'api.github.com', 'raw.githubusercontent.com', 'registry.npmjs.org', 'pypi.org'}


def _request(url, host):
    """Follow a bounded chain, checking the origin before each request."""
    for _ in range(5):
        target = urlsplit(url)
        if (target.scheme != 'https' or target.hostname != host
                or target.username is not None or target.port not in (None, 443)):
            raise ValueError('Unexpected public URL')
        response = requests.get(url, timeout=(4, 10), stream=True, allow_redirects=False,
                                headers={'User-Agent': 'KG-GA-course-demo'})
        if not response.is_redirect:
            return response
        with response:
            url = urljoin(url, response.headers['Location'])
    raise requests.TooManyRedirects()


def get(url):
    host=urlsplit(url).hostname
    if host not in _HOSTS:
        return None
    log=dict(url=url,fetched=datetime.now(timezone.utc).isoformat(),status=None,remaining=None)
    try:
        with _request(url, host) as r:
            log.update(status=r.status_code,remaining=r.headers.get('X-RateLimit-Remaining'),reset=r.headers.get('X-RateLimit-Reset'))
            if r.status_code!=200:
                log['error']='rate_limit' if r.status_code==429 or (r.status_code==403 and log['remaining']=='0') else 'missing' if r.status_code==404 else 'http'
                return None
            raw=r.raw.read(1900001,decode_content=True)
            if len(raw)>1900000:
                log['error']='oversize'
                return None
            data=raw.decode(errors='replace') if host=='raw.githubusercontent.com' else json.loads(raw)
            if isinstance(data,list):log['count']=len(data)
            if not data and not isinstance(data,list):log['error']='empty'
            return data
    except Exception as e:
        log['error']=type(e).__name__
        return None
    finally:
        with _lock:
            folder=root/'live_sessions'
            folder.mkdir(mode=0o700,exist_ok=True)
            with (folder/'requests.jsonl').open('a') as f:
                print(json.dumps(log),file=f)
