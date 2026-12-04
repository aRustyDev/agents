"""Bounded, memory-only preflight evidence ingress; not an admission fence."""
from dataclasses import dataclass, replace
import math
import re
import threading
import time
from typing import Optional

import graph_evidence
import oidc_validator


@dataclass(frozen=True)
class _Record:
    repository_id: int
    workflow_id: int
    workflow_path: str
    run_id: int
    attempt: int
    sha: str
    ref: str
    event: str
    check_run_id: int
    preflight_job_id: int
    expires: int
    protected_job_id: Optional[int] = None
    protected_check_run_id: Optional[int] = None
    expired: bool = False


class PreflightEvidence:
    """Verify OIDC and graph with trusted host adapters, retain no JWT.

    A process restart loses all evidence. A match is only one input to an
    independently qualified operation verifier and both mandatory fences.
    """
    def __init__(self, config, validator, reader_factory, *, clock=time.time,
                 capacity=1024, max_inflight=8):
        if (not isinstance(config, graph_evidence.GraphConfig) or not callable(validator)
                or not callable(reader_factory) or not callable(clock)
                or type(capacity) is not int or not 1 <= capacity <= 10000
                or type(max_inflight) is not int or not 1 <= max_inflight <= 32):
            raise ValueError('Invalid preflight configuration')
        self.config = config
        self.validator = validator
        self.reader_factory = reader_factory
        self.clock = clock
        self.capacity = capacity
        self._records = {}
        self._lock = threading.Lock()
        self._inflight = threading.BoundedSemaphore(max_inflight)

    def _expire_locked(self, now):
        """Record observed expiry irreversibly for pinned evidence."""
        retained = {}
        for key, record in self._records.items():
            if record.expires <= now:
                if record.protected_job_id is not None:
                    retained[key] = replace(record, expired=True)
            else:
                retained[key] = record
        self._records = retained

    def submit(self, token):
        """Authenticate before retaining only the identity-bound result."""
        if not isinstance(token, str) or not 0 < len(token) <= 32768:
            return False
        if not self._inflight.acquire(blocking=False):
            return False
        try:
            with self._lock:
                now = self.clock()
                if type(now) not in (int, float) or not math.isfinite(now):
                    return False
                self._expire_locked(now)
            cfg = self.config
            claims = self.validator(token, oidc_validator.ISSUER, cfg.audience)
            if not isinstance(claims, dict):
                return False
            number = claims.get('run_id')
            if not isinstance(number, str) or not re.fullmatch(r'[1-9][0-9]{0,19}', number):
                return False
            snapshot = {'repository_id': cfg.repository_id, 'workflow_id': cfg.run_workflow_id,
                        'workflow_path': cfg.workflow_path, 'run_id': int(number), 'attempt': 1,
                        'sha': claims.get('sha'), 'ref': cfg.default_ref, 'event': cfg.event}
            # Do not retain evidence until the reader lease has settled.
            with self.reader_factory() as reader:
                graph = graph_evidence.GraphEvidence(cfg, self.validator, reader.list_jobs,
                                                     reader.read_workflow, self.clock)
                preflight_job_id = graph.verify_preflight_job(token, snapshot)
            if type(preflight_job_id) is not int or preflight_job_id <= 0:
                return False
            expires = claims.get('exp')
            if type(expires) is not int:
                return False
            check_id = claims.get('check_run_id')
            if not isinstance(check_id, str) or not re.fullmatch(r'[1-9][0-9]{0,19}', check_id):
                return False
            record = _Record(**snapshot, check_run_id=int(check_id), preflight_job_id=preflight_job_id,
                             expires=expires)
            key = (record.repository_id, record.run_id, record.attempt)
            with self._lock:
                now = self.clock()
                if type(now) not in (int, float) or not math.isfinite(now):
                    return False
                self._expire_locked(now)
                if now >= expires:
                    return False
                old = self._records.get(key)
                # Replay is idempotent and never extends the original lifetime.
                if old is not None:
                    return replace(old, protected_job_id=None, protected_check_run_id=None) == record
                if len(self._records) >= self.capacity:
                    return False
                self._records[key] = record
            return True
        except Exception:
            return False
        finally:
            # Validation or a read may fail after time advanced. Preserve any
            # expiry observed at exit even if no new evidence was accepted.
            try:
                with self._lock:
                    now = self.clock()
                    if type(now) in (int, float) and math.isfinite(now):
                        self._expire_locked(now)
            except Exception:
                pass
            self._inflight.release()

    def matches(self, snapshot):
        try:
            if not isinstance(snapshot, dict):
                return False
            key = (snapshot.get('repository_id'), snapshot.get('run_id'), snapshot.get('attempt'))
            if any(type(v) is not int or v <= 0 for v in key):
                return False
            fields = ('repository_id', 'workflow_id', 'workflow_path', 'run_id',
                      'attempt', 'sha', 'ref', 'event')
            with self._lock:
                now = self.clock()
                if type(now) not in (int, float) or not math.isfinite(now):
                    return False
                self._expire_locked(now)
                record = self._records.get(key)
                if record is None or record.expired:
                    return False
                if not all(type(snapshot.get(name)) is type(getattr(record, name))
                           and snapshot[name] == getattr(record, name) for name in fields):
                    return False
            # Jobs can be scheduled after the preflight list was read. Refresh
            # the complete attempt listing at each policy verification. This is
            # still a snapshot, not a fence against later GitHub changes.
            # A failed or ambiguous lease cleanup must not pin an identity.
            with self.reader_factory() as reader:
                listing = reader.list_jobs(record.run_id, record.attempt)
            protected_id = graph_evidence.verify_listing(self.config, listing, record.run_id, record.attempt,
                                                         record.check_run_id, record.sha, require_all=True,
                                                         expected_preflight_job_id=record.preflight_job_id)
            protected = next(job for job in listing.jobs if job['id'] == protected_id)
            protected_check_id = int(protected['check_run_url'].rsplit('/', 1)[1])
            with self._lock:
                now = self.clock()
                if type(now) not in (int, float) or not math.isfinite(now):
                    return False
                self._expire_locked(now)
                current = self._records.get(key)
                if (current is None or current.expired or now >= current.expires
                        or replace(current, protected_job_id=None, protected_check_run_id=None)
                           != replace(record, protected_job_id=None, protected_check_run_id=None)
                        or type(protected_id) is not int or protected_id <= 0 or protected_check_id <= 0):
                    return False
                if current.protected_job_id is None:
                    self._records[key] = replace(current, protected_job_id=protected_id,
                                                 protected_check_run_id=protected_check_id)
                    return True
                return current.protected_job_id == protected_id and current.protected_check_run_id == protected_check_id
        except Exception:
            return False



class PreflightEvidenceByWorkflow:
    """Route authenticated preflight claims and authoritative policy snapshots."""
    def __init__(self, entries):
        if not 1 <= len(entries) <= 3 or not all(isinstance(item, PreflightEvidence) for item in entries):
            raise ValueError('Invalid workflow preflight entries')
        self._by_run = {
            (item.config.run_workflow_id, item.config.workflow_path, item.config.event): item for item in entries
        }
        signed_identities = {(item.config.workflow_ref, item.config.event) for item in entries}
        if len(self._by_run) != len(entries) or len(signed_identities) != len(entries):
            raise ValueError('Ambiguous workflow preflight identities')
        if len({item.config.repository_id for item in entries}) != 1:
            raise ValueError('Workflow preflight entries must share a repository')
        self._inflight = threading.BoundedSemaphore(8)

    def submit(self, token):
        if (not isinstance(token, str) or not 0 < len(token) <= 32768
                or not self._inflight.acquire(blocking=False)):
            return False
        try:
            return self._submit(token)
        finally:
            self._inflight.release()

    def _submit(self, token):
        verified = {}
        for item in self._by_run.values():
            cfg = item.config
            if cfg.audience not in verified:
                try:
                    verified[cfg.audience] = item.validator(token, oidc_validator.ISSUER, cfg.audience)
                except oidc_validator.OIDCDenied:
                    verified[cfg.audience] = None
            claims = verified[cfg.audience]
            if (isinstance(claims, dict) and claims.get('workflow_ref') == cfg.workflow_ref
                    and claims.get('event_name') == cfg.event
                    and claims.get('repository_id') == str(cfg.repository_id)
                    and claims.get('ref') == cfg.default_ref and claims.get('ref_type') == 'branch'
                    and claims.get('run_attempt') == '1'):
                return item.submit(token)
        return False

    def matches(self, snapshot):
        if (not isinstance(snapshot, dict) or type(snapshot.get('workflow_id')) is not int
                or not isinstance(snapshot.get('workflow_path'), str)
                or not isinstance(snapshot.get('event'), str)):
            return False
        identity = (snapshot['workflow_id'], snapshot['workflow_path'], snapshot['event'])
        evidence = self._by_run.get(identity)
        return evidence is not None and evidence.matches(snapshot)


class PreflightIngress:
    """Compose a protected preflight endpoint with the unchanged webhook app."""
    def __init__(self, webhook, evidence):
        if not callable(webhook) or not isinstance(evidence, (PreflightEvidence, PreflightEvidenceByWorkflow)):
            raise ValueError('Invalid preflight ingress')
        self.webhook = webhook
        self.evidence = evidence

    def process_one(self):
        return self.webhook.process_one()

    def __call__(self, environ, start_response):
        if environ.get('PATH_INFO') != '/preflight':
            return self.webhook(environ, start_response)
        def respond(status):
            body = b'Accepted' if status.startswith('202') else b'Unavailable'
            start_response(status, [('Content-Type', 'text/plain'), ('Content-Length', str(len(body))),
                                    ('Cache-Control', 'no-store')])
            return [body]
        try:
            if (environ.get('REQUEST_METHOD') != 'POST' or environ.get('wsgi.url_scheme') != 'https'
                    or environ.get('QUERY_STRING', '') or environ.get('CONTENT_TYPE') != 'text/plain'):
                return respond('400 Bad Request')
            length = int(environ.get('CONTENT_LENGTH', ''))
            if not 0 < length <= 32768:
                return respond('400 Bad Request')
            raw = environ['wsgi.input'].read(length)
            if len(raw) != length:
                return respond('400 Bad Request')
            token = raw.decode('ascii')
            return respond('202 Accepted' if self.evidence.submit(token) else '403 Forbidden')
        except Exception:
            return respond('400 Bad Request')
