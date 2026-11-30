"""Shared bucket-byte ledger, version 2.1.

v2 (2026-11-29):
  * ONE request path. The body is streamed in blocks; every block is charged as it arrives; bytes received before ANY exception are charged (try/finally).
  * No redirects: a 3xx is refused (RedirectRefused); its body is drained (up to ONE BLOCK) and charged. The Location is never requested.
    (requests.Session.send would read and discard a 3xx body before returning, uncounted; the request therefore goes through the adapter directly.)
  * `Accept-Encoding: identity` is sent and any `Content-Encoding` other than identity is refused (ContentEncodingRefused); the body is read RAW
    (urllib3 decode_content=False), up to one block of it is drained and charged. Counted bytes are the bytes on the wire (transfer framing excluded).
  * The declared Content-Length is a pre-read refusal against min(remaining budget, max_bytes) BY DEFAULT. Without a declared length the body is capped at the same bound.
  * No hidden retries (the session adapter has none). `retries` (default 2) re-requests after a connection error, a short read, or a retryable status; EVERY attempt is charged.
  * Status, refusals, short reads and retries are recorded per note in the ledger (by_note[note]["events"]). Scheme must be http(s).
  * Optional `byte_range=(first, last)`: a 206 body is counted like any body, bounded by the range length, Content-Range checked.
v2.1:
  * OVERRUN BOUND, stated correctly. A first version re-checked the budget per block and a test with 16 simultaneous bodies showed it can overshoot by almost
    N x one block (reads return what has piled up in the socket while a thread waits for the ledger lock). v2.1 therefore RESERVES each block in the shared
    ledger before reading it (atomic, never past the cap) and refunds the unused part: through fetch() the ledger total never exceeds the cap (bound: 0 bytes over),
    and holds at most one block in flight per concurrent request (conservative: a killed process leaves at most that over-counted). One extra byte is reserved
    per body to detect a body longer than its bound. RemoteArray's require() of planned chunks still protects whole reads up front. Two ledger writes per block.
  * head(url, note): HEAD through the same allow-list, no-redirect and identity-encoding rules; records the status, reads no body, returns status and headers.
  * Retries on 429, 500, 502, 503, 504 (short backoff), each attempt charged (its error body too) and counted as an event ("retry_status_503", ...).
  * assert_real_run_env(): a real run's launcher calls it; it raises if NETBUDGET_TEST_HOSTS is set or the allow-list is not exactly the two S3 hosts, and returns the
    effective allow-list for the run record.
Limits (stated):
  * A pre-read refusal (declared length over the budget or max_bytes, a 3xx, a Content-Encoding, an unexpected status) stops READING but not the bytes already in the kernel
    buffers: the server may have written up to the receive window (about 1.5-1.8 MB in the audit's cases 4a/4b) before the connection closed, and the ledger shows 0 for
    them. The interface counter will see them. In a run with refusals expect interface/ledger above 1.10 and explain it from the refusal counts in the ledger events
    (refused_declared_length, refused_redirect, refused_content_encoding, refused_content_range). Do not charge them; size caps with refusals in mind.
  * byte_range: Content-Range is now checked (it must start at the requested first byte and end no later than the requested last byte, else the response is refused) and a 206
    body is never read past the requested range length, whatever max_bytes is. Multi-range requests are not supported. Use ranges with max_bytes = range length anyway.
  * A 3xx or Content-Encoding body larger than one block is NOT drained: the rest is not read or charged, though the interface counter still sees what
the kernel received (rx_backstop reports it). HTTP headers and TLS framing are not counted. Multi-range requests are not supported.
Public API kept: LEDGER_NAME, CAP_BYTES, LEDGER, CACHE, ALLOWED_HOSTS, CapExceeded, HostNotAllowed, total(), remaining(), charge(), require(), fetch(), RemoteArray.
NETBUDGET_TEST_HOSTS (comma-separated host:port) extends the allow-list for offline tests only; a real run asserts it is unset."""
import os, json, time, fcntl, itertools, threading, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import numpy as np, requests, urllib3

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LEDGER_NAME = os.environ.get("NETBUDGET_LEDGER_NAME", "default")
CAP_BYTES = int(float(os.environ.get("NETBUDGET_CAP_BYTES", 3e9)))
LEDGER = os.path.join(ROOT, "logs", f"net_ledger_{LEDGER_NAME}.json")
CACHE = os.environ.get("NETBUDGET_CHUNK_CACHE", os.path.join(ROOT, "data", "chunk_cache"))
ALLOWED_HOSTS = {"vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com", "vesuvius-challenge-open-data.s3.amazonaws.com"}
ALLOWED_HOSTS |= {h for h in os.environ.get("NETBUDGET_TEST_HOSTS", "").split(",") if h}
__version__ = "2.1"
BLOCK = 256 * 1024
REAL_HOSTS = {"vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com", "vesuvius-challenge-open-data.s3.amazonaws.com"}
RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF = 0.25                                                                  # seconds; doubled per retry
_lock = threading.Lock(); _session = None

class CapExceeded(RuntimeError): pass
class HostNotAllowed(RuntimeError): pass
class RedirectRefused(RuntimeError): pass
class ContentEncodingRefused(RuntimeError): pass
class UnexpectedStatus(RuntimeError): pass
class ShortRead(RuntimeError): pass
class RetryableStatus(RuntimeError): pass

def assert_real_run_env():
    """For the launcher of every real run: refuse test hosts; return the effective allow-list for the run record."""
    if os.environ.get("NETBUDGET_TEST_HOSTS"): raise RuntimeError("NETBUDGET_TEST_HOSTS is set: not a real run")
    if set(ALLOWED_HOSTS) != REAL_HOSTS: raise RuntimeError(f"allow-list is not the two S3 hosts: {sorted(ALLOWED_HOSTS)}")
    return sorted(ALLOWED_HOSTS)

def _load():
    return json.load(open(LEDGER)) if os.path.exists(LEDGER) else {"ledger_name": LEDGER_NAME, "cap_bytes": CAP_BYTES, "total_bytes": 0, "requests": 0, "by_note": {}}
def total(): return _load()["total_bytes"]
def remaining(): return CAP_BYTES - total()

def _charge(n, note, requests_n, events, limit_to_cap):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with _lock, open(LEDGER + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = _load()
        if limit_to_cap: n = max(0, min(int(n), CAP_BYTES - d["total_bytes"]))               # atomic: the total never passes the cap through a reservation
        d["total_bytes"] += int(n); d["requests"] += requests_n; d["cap_bytes"] = CAP_BYTES
        e = d["by_note"].setdefault(note or "-", {"bytes": 0, "requests": 0, "first_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        e["bytes"] += int(n); e["requests"] += requests_n; e["last_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for k, v in (events or {}).items(): ev = e.setdefault("events", {}); ev[k] = ev.get(k, 0) + v
        with open(LEDGER + ".tmp", "w") as f: json.dump(d, f, indent=1)
        os.replace(LEDGER + ".tmp", LEDGER)
        return d["total_bytes"], int(n)

def charge(n, note="", requests_n=1, events=None):
    """Add n bytes (negative = refund) and optional event counters to the ledger. Safe across threads and processes. Returns the new total."""
    return _charge(n, note, requests_n, events, False)[0]

def reserve(n, note=""):
    """Atomically charge up to n bytes BEFORE reading them, never past the cap. Returns the number granted (0 = budget spent). The caller refunds the unused part."""
    return _charge(n, note, 0, None, True)[1]

def require(planned, what=""):
    left = remaining()
    if planned > left: raise CapExceeded(f"{what}: planned {planned} bytes > remaining {left} of cap {CAP_BYTES} ({LEDGER_NAME}); nothing fetched")

def _check_url(url):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https"): raise HostNotAllowed(f"scheme {p.scheme!r} is not allowed")
    if p.netloc not in ALLOWED_HOSTS: raise HostNotAllowed(f"{p.netloc} is not an allowed host")
_check_host = lambda url: _check_url(url if "://" in url else "https://" + url)

def session(pool=32):
    global _session
    if _session is None:
        _session = requests.Session()
        for scheme in ("https://", "http://"): _session.mount(scheme, requests.adapters.HTTPAdapter(pool_connections=pool, pool_maxsize=pool, max_retries=0))
    return _session

def _send(url, timeout, byte_range=None):
    """One request through the adapter directly: Session.send would read and discard a 3xx body to follow or prepare a redirect (uncounted); here nothing
    reads the body but this reader. Proxy/CA settings of the environment are honoured via merge_environment_settings."""
    s = session(); hd = {"Accept-Encoding": "identity"}
    if byte_range is not None: hd["Range"] = f"bytes={int(byte_range[0])}-{int(byte_range[1])}"
    prep = s.prepare_request(requests.Request("GET", url, headers=hd))
    settings = s.merge_environment_settings(prep.url, {}, True, None, None)
    return s.get_adapter(prep.url).send(prep, stream=True, timeout=timeout, verify=settings["verify"], cert=settings["cert"], proxies=settings["proxies"])

def _read_counted(r, note, limit):
    """Read r.raw in blocks. Before EVERY read the block is reserved in the shared ledger (atomic, never past the cap); after it the unused part is refunded, so the
    ledger holds bytes actually received (plus at most one block in flight per concurrent request). `limit` bounds THIS body (declared length / max_bytes / budget
    at the start); one extra byte is reserved to detect a body longer than that. Returns (bytes, received). Bytes received before an exception stay charged."""
    buf = []; got = 0
    while True:
        want = min(BLOCK, max(1, limit - got + 1)); granted = reserve(want, note)
        if granted <= 0: raise CapExceeded(f"shared budget spent: cap {CAP_BYTES}; stopped after {got} bytes of this body")
        try: b = r.raw.read(granted, decode_content=False)
        except urllib3.exceptions.HTTPError as e:                                 # short read (IncompleteRead / ProtocolError) or read timeout
            charge(-granted, note, requests_n=0, events={"short_read": 1}); raise ShortRead(f"connection broken after {got} bytes: {type(e).__name__}") from e
        except BaseException:
            charge(-granted, note, requests_n=0); raise
        if len(b) < granted: charge(-(granted - len(b)), note, requests_n=0)
        if not b: break
        got += len(b); buf.append(b)
        if got > limit: raise CapExceeded(f"body larger than the bound {limit} (received {got}); stopped")
    return b"".join(buf), got

def _read_small(r, note):
    """Error body of a retryable status: charged (bounded by one block)."""
    return _drain_and_charge(r, note)

def _drain_and_charge(r, note, n=BLOCK):
    """Read and charge up to one block of an error/refused body (reserved first, never past the cap). The rest is NOT read (stated limit)."""
    g = reserve(n, note)
    if g <= 0: return 0
    try: b = r.raw.read(g, decode_content=False)
    except urllib3.exceptions.HTTPError: b = b""
    if len(b) < g: charge(-(g - len(b)), note, requests_n=0)
    return len(b)

def _attempt(url, note, max_bytes, timeout, byte_range=None):
    _check_url(url)
    if remaining() <= 0: raise CapExceeded(f"cap {CAP_BYTES} reached ({LEDGER_NAME}); {url} not fetched")
    if max_bytes is not None: require(max_bytes, url)
    r = _send(url, timeout, byte_range)
    got = 0
    try:
        charge(0, note, requests_n=1, events={f"status_{r.status_code}": 1})
        if 300 <= r.status_code < 400:
            _drain_and_charge(r, note); charge(0, note, requests_n=0, events={"refused_redirect": 1}); raise RedirectRefused(f"{r.status_code} from {url} (Location: {r.headers.get('Location')}); redirects are refused")
        enc = (r.headers.get("Content-Encoding") or "identity").strip().lower()
        if enc not in ("", "identity"):
            _drain_and_charge(r, note); charge(0, note, requests_n=0, events={"refused_content_encoding": 1}); raise ContentEncodingRefused(f"Content-Encoding {enc!r} from {url}")
        cl = r.headers.get("Content-Length"); cl = int(cl) if cl is not None and cl.isdigit() else None
        left = remaining(); bound = left if max_bytes is None else min(max_bytes, left)
        if r.status_code in (403, 404):
            _, got = _read_counted(r, note, min(bound, 1_000_000)); return None
        if r.status_code in RETRY_STATUS:
            _read_small(r, note); raise RetryableStatus(f"status {r.status_code} from {url}")
        if r.status_code == 206 and byte_range is None or r.status_code not in (200, 206):
            _drain_and_charge(r, note); raise UnexpectedStatus(f"status {r.status_code} from {url}")
        if r.status_code == 206:
            want = byte_range[1] - byte_range[0] + 1; bound = min(bound, want)          # a 206 body is never allowed past the requested range length
            cr = (r.headers.get("Content-Range") or "").strip().lower().split()
            try: a, b = [int(v) for v in cr[1].split("/")[0].split("-")]
            except Exception: a = b = None
            if cr[:1] != ["bytes"] or a != int(byte_range[0]) or b is None or b > int(byte_range[1]):
                _drain_and_charge(r, note); charge(0, note, requests_n=0, events={"refused_content_range": 1}); raise UnexpectedStatus(f"Content-Range {r.headers.get('Content-Range')!r} does not match the requested range {byte_range} from {url}")
        if cl is not None and cl > bound:
            charge(0, note, requests_n=0, events={"refused_declared_length": 1}); raise CapExceeded(f"declared Content-Length {cl} > bound {bound} (remaining {left}, max_bytes {max_bytes}) from {url}; body not read")
        data, got = _read_counted(r, note, bound)
        if cl is not None and got != cl:
            charge(0, note, requests_n=0, events={"short_read": 1}); raise ShortRead(f"received {got} of declared {cl} from {url}")
        return data
    finally:
        r.close()

def fetch(url, note="", max_bytes=None, timeout=60, retries=2, byte_range=None):
    """GET one object, counted block by block. Returns bytes, or None for 403/404 (absent chunk). Raises CapExceeded, HostNotAllowed, RedirectRefused,
    ContentEncodingRefused, UnexpectedStatus, ShortRead, RetryableStatus (after the retries). `byte_range=(first, last)` for a single Range request. `retries` extra
    attempts after a connection error, a short read, or a status in RETRY_STATUS (429, 500, 502, 503, 504) with a short backoff; every attempt is charged."""
    last = None
    for attempt in range(retries + 1):
        try: return _attempt(url, note, max_bytes, timeout, byte_range)
        except (requests.exceptions.ConnectionError, requests.exceptions.ChunkedEncodingError, requests.exceptions.Timeout, ShortRead, RetryableStatus) as e:
            last = e; ev = ("retry" if attempt < retries else "failed_after_retries")
            if isinstance(e, RetryableStatus): ev = ev + "_status_" + str(e).split()[1]
            charge(0, note, requests_n=0, events={ev: 1})
            if attempt < retries: time.sleep(BACKOFF * (2 ** attempt))
    raise last

def head(url, note="", timeout=60):
    """HEAD through the same rules: allow-list, no redirects (a 3xx raises RedirectRefused), identity encoding requested. Reads no body. Records the status in the
    ledger notes. Returns dict(status, content_length, content_encoding, headers). A 403/404 is returned, not raised; the caller decides."""
    _check_url(url); s = session(); prep = s.prepare_request(requests.Request("HEAD", url, headers={"Accept-Encoding": "identity"}))
    st = s.merge_environment_settings(prep.url, {}, True, None, None)
    r = s.get_adapter(prep.url).send(prep, stream=True, timeout=timeout, verify=st["verify"], cert=st["cert"], proxies=st["proxies"])
    try:
        enc = r.headers.get("Content-Encoding"); ev = {f"head_status_{r.status_code}": 1}
        if enc and enc.strip().lower() not in ("", "identity"): ev["head_content_encoding"] = 1
        charge(0, note, requests_n=1, events=ev)
        if 300 <= r.status_code < 400: raise RedirectRefused(f"HEAD {r.status_code} from {url} (Location: {r.headers.get('Location')}); redirects are refused")
        cl = r.headers.get("Content-Length")
        return dict(status=r.status_code, content_length=int(cl) if cl is not None and cl.isdigit() else None, content_encoding=enc, headers={k.lower(): v for k, v in r.headers.items()})
    finally:
        r.close()

class RemoteArray:
    """Lazy zarr v2 array over HTTP(S): arr[z0:z1, y0:y1, x0:x1] -> numpy. Chunks cached on disk (raw bytes; empty file = absent chunk).
    Each chunk request carries max_bytes = uncompressed chunk size + 64 KiB (a compressed chunk cannot exceed that), so no caller can forget a bound."""
    def __init__(self, url, note="", conc=16, cache=True):
        _check_host(url)
        self.url, self.note, self.conc, self.cache = url.rstrip("/"), note or url.split("/")[-2], conc, cache
        p = urllib.parse.urlparse(self.url); self.cdir = os.path.join(CACHE, p.netloc, p.path.strip("/"))
        m = self._cached(".zarray", lambda: fetch(self.url + "/.zarray", self.note, max_bytes=65536))
        m = json.loads(m); assert m["zarr_format"] == 2 and not m.get("filters")
        self.shape, self.chunks, self.dtype = tuple(m["shape"]), tuple(m["chunks"]), np.dtype(m["dtype"])
        self.sep, self.fill = m.get("dimension_separator", "."), m.get("fill_value") or 0
        import numcodecs
        self.codec = numcodecs.get_codec(m["compressor"]) if m["compressor"] else None
        self.chunk_nbytes = int(np.prod(self.chunks)) * self.dtype.itemsize
    def _cached(self, key, getter):
        f = os.path.join(self.cdir, key)
        if self.cache and os.path.exists(f): return open(f, "rb").read()
        b = getter()
        if self.cache:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f + f".tmp{os.getpid()}.{threading.get_ident()}", "wb") as h: h.write(b or b"")
            os.replace(h.name, f)
        return b or b""
    def _chunk(self, c):
        key = self.sep.join(map(str, c))
        raw = self._cached(key, lambda: fetch(f"{self.url}/{key}", self.note, max_bytes=self.chunk_nbytes + 65536))
        if not raw: return None
        return np.frombuffer(self.codec.decode(raw) if self.codec else raw, dtype=self.dtype).reshape(self.chunks)
    def __getitem__(self, key):
        sl = [range(*k.indices(n)) for k, n in zip(key, self.shape)]
        lo = [r.start for r in sl]; size = [len(r) for r in sl]
        idx = list(itertools.product(*[range(lo[i] // self.chunks[i], (lo[i] + size[i] - 1) // self.chunks[i] + 1) for i in range(3)]))
        missing = [c for c in idx if not (self.cache and os.path.exists(os.path.join(self.cdir, self.sep.join(map(str, c)))))]
        require(len(missing) * self.chunk_nbytes, f"{self.note} read of {len(missing)} uncached chunks")
        out = np.full(size, self.fill, self.dtype)
        with ThreadPoolExecutor(self.conc) as ex:
            for c, a in zip(idx, ex.map(self._chunk, idx)):
                if a is None: continue
                so, sc = [], []
                for i in range(3):
                    g0 = c[i] * self.chunks[i]; a0 = max(g0, lo[i]); a1 = min(g0 + self.chunks[i], lo[i] + size[i])
                    so.append(slice(a0 - lo[i], a1 - lo[i])); sc.append(slice(a0 - g0, a1 - g0))
                out[tuple(so)] = a[tuple(sc)]
        return out
