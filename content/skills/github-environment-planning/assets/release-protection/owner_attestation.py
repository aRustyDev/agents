"""Owner-signed credential inventory audit evidence; never a GitHub fence."""
from contextlib import closing
from dataclasses import dataclass
import json
import math
import os
import re
import secrets
import sqlite3
import stat
import subprocess
import tempfile
import time

import oidc_validator


CATEGORIES = ('authorized_apps', 'collaborators', 'deploy_keys', 'installed_apps',
              'oauth_apps', 'personal_access_tokens')
MAX_STATEMENT = 32768
MAX_VALIDITY = 300
MAX_CHALLENGE_AGE = 600
MAX_CHALLENGES = 10000
SIGNATURE_DOMAIN = b'repo-init-owner-inventory-v1\0'
_TABLE = ("CREATE TABLE challenges (nonce TEXT NOT NULL PRIMARY KEY "
          "CHECK(length(nonce)=64 AND nonce NOT GLOB '*[^0-9a-f]*'), "
          "created INTEGER NOT NULL CHECK(created > 0), "
          "used INTEGER NOT NULL CHECK(used IN (0, 1)))")
_CLOCK_TABLE = ("CREATE TABLE clock_watermark (id INTEGER NOT NULL PRIMARY KEY CHECK(id=1), "
                "latest INTEGER NOT NULL CHECK(latest > 0))")


class AttestationError(Exception):
    """Attestation configuration or challenge storage is unavailable."""


@dataclass(frozen=True)
class AttestationConfig:
    owner_id: int
    repository_id: int
    controller_app_id: int
    controller_installation_id: int


def _positive(value):
    return type(value) is int and 0 < value <= 9223372036854775807


def _clock(clock):
    value = clock()
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 9223372036854775807:
        raise AttestationError('Trusted clock unavailable')
    return int(value)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


class ChallengeStore:
    """Issue and consume challenges on one trusted persistent local host."""
    def __init__(self, path, *, clock=time.time):
        if not callable(clock):
            raise AttestationError('Trusted clock unavailable')
        self.clock = clock
        self.path = os.path.abspath(os.fspath(path))
        try:
            parent = os.stat(os.path.dirname(self.path), follow_symlinks=False)
            if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
                raise AttestationError('Challenge directory is not private')
            fd = os.open(self.path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or info.st_mode & 0o077 or info.st_nlink != 1):
                    raise AttestationError('Challenge file is not private')
            finally:
                os.close(fd)
        except OSError as exc:
            raise AttestationError('Challenge storage unavailable') from exc
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
            if not objects:
                db.execute(_TABLE)
                db.execute(_CLOCK_TABLE)
                db.execute('INSERT INTO clock_watermark VALUES (1, ?)', (_clock(self.clock),))
            self._validate(db)

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _validate(db):
        objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        if set(objects) != {('table', 'challenges', _TABLE), ('table', 'clock_watermark', _CLOCK_TABLE)}:
            raise AttestationError('Challenge schema is incompatible')
        invalid = db.execute("SELECT 1 FROM challenges WHERE nonce IS NULL OR typeof(nonce) <> 'text' "
                             "OR length(nonce) <> 64 OR nonce GLOB '*[^0-9a-f]*' "
                             "OR typeof(created) <> 'integer' OR created < 1 "
                             "OR typeof(used) <> 'integer' OR used NOT IN (0, 1) LIMIT 1").fetchone()
        clock = db.execute('SELECT id, latest, typeof(id), typeof(latest) FROM clock_watermark').fetchall()
        if (invalid or len(clock) != 1 or clock[0][0] != 1 or not _positive(clock[0][1])
                or clock[0][2:] != ('integer', 'integer')):
            raise AttestationError('Challenge state is invalid')

    @staticmethod
    def _advance_clock(db, now):
        changed = db.execute('UPDATE clock_watermark SET latest=? WHERE id=1 AND latest<=?', (now, now)).rowcount
        if changed != 1:
            raise AttestationError('Trusted clock moved backward')

    def observe(self, now):
        if not _positive(now):
            raise AttestationError('Trusted clock unavailable')
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._validate(db)
            self._advance_clock(db, now)

    def issue(self):
        nonce = secrets.token_hex(32)
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._validate(db)
            now = _clock(self.clock)
            self._advance_clock(db, now)
            if db.execute('SELECT count(*) FROM challenges').fetchone()[0] >= MAX_CHALLENGES:
                raise AttestationError('Challenge ledger is full')
            db.execute('INSERT INTO challenges VALUES (?, ?, 0)', (nonce, now))
        return nonce

    def consume(self, nonce, issued_at, expires_at):
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._validate(db)
            now = _clock(self.clock)
            self._advance_clock(db, now)
            if not issued_at <= now < expires_at:
                return False
            changed = db.execute('UPDATE challenges SET used=1 WHERE nonce=? AND used=0 '
                                 'AND created<=? AND created>=?',
                                 (nonce, issued_at, now - MAX_CHALLENGE_AGE)).rowcount
            return changed == 1


class OwnerAttestationVerifier:
    """Verify a pinned-key signed assertion and consume its one-time challenge.

    Acceptance asserts only who signed the statement, not its completeness or
    truth. Never use this component as an authorization or admission fence.
    """
    def __init__(self, config, public_jwk, challenges, *, clock=time.time, openssl='/usr/bin/openssl'):
        if (not isinstance(config, AttestationConfig)
                or not all(_positive(v) for v in (config.owner_id, config.repository_id,
                                                   config.controller_app_id, config.controller_installation_id))
                or not isinstance(public_jwk, dict) or set(public_jwk) != {'kty', 'n', 'e'}
                or public_jwk.get('kty') != 'RSA' or not isinstance(challenges, ChallengeStore)
                or not callable(clock) or not isinstance(openssl, str) or not os.path.isabs(openssl)):
            raise AttestationError('Invalid attestation trust configuration')
        try:
            self.public_key = oidc_validator._public_key(public_jwk)
            self.signature_size = len(oidc_validator._decode(public_jwk['n'], 1024))
        except Exception:
            raise AttestationError('Invalid configured public key') from None
        self.config = config
        self.challenges = challenges
        self.clock = clock
        self.openssl = openssl

    def _signature_ok(self, raw, signature):
        if not isinstance(signature, bytes) or len(signature) != self.signature_size:
            return False
        with tempfile.TemporaryDirectory(prefix='owner-attestation-') as directory:
            key_path = os.path.join(directory, 'public.pem')
            signature_path = os.path.join(directory, 'signature')
            for path, data in ((key_path, self.public_key), (signature_path, signature)):
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
            process = subprocess.run([self.openssl, 'dgst', '-sha256', '-verify', key_path,
                                      '-signature', signature_path], input=SIGNATURE_DOMAIN + raw,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     timeout=10, check=False)
        return process.returncode == 0

    def verify(self, raw, signature, expected_challenge):
        """Return the verified nonsecret assertion once, or None on any failure."""
        try:
            return self._verify(raw, signature, expected_challenge)
        except Exception:
            return None

    def _verify(self, raw, signature, expected_challenge):
        now = _clock(self.clock)
        self.challenges.observe(now)
        if (not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_STATEMENT
                or not isinstance(expected_challenge, str)
                or not re.fullmatch(r'[0-9a-f]{64}', expected_challenge)):
            return None
        statement = json.loads(raw, object_pairs_hook=_unique,
                               parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        if (not isinstance(statement, dict)
                or json.dumps(statement, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode() != raw
                or set(statement) != {'version', 'owner_id', 'repository_id', 'controller_app_id',
                                      'controller_installation_id', 'challenge', 'issued_at', 'expires_at',
                                      'controller_routing', 'inventory'}):
            return None
        cfg = self.config
        if (type(statement['version']) is not int or statement['version'] != 1
                or any(type(statement[name]) is not int or statement[name] != getattr(cfg, name)
                       for name in ('owner_id', 'repository_id', 'controller_app_id', 'controller_installation_id'))
                or statement['challenge'] != expected_challenge or statement['controller_routing'] is not True
                or not _positive(statement['issued_at']) or not _positive(statement['expires_at'])):
            return None
        inventory = statement['inventory']
        if not isinstance(inventory, dict) or set(inventory) != set(CATEGORIES):
            return None
        for entry in inventory.values():
            if not isinstance(entry, dict) or entry.get('status') not in ('reviewed', 'unknown'):
                return None
            if entry['status'] == 'unknown':
                if set(entry) != {'status'}:
                    return None
            else:
                ids = entry.get('ids')
                if (set(entry) != {'status', 'ids'} or not isinstance(ids, list) or len(ids) > 128
                        or not all(_positive(value) for value in ids) or ids != sorted(set(ids))):
                    return None
        installed = inventory['installed_apps']
        if installed['status'] == 'reviewed' and cfg.controller_app_id not in installed['ids']:
            return None
        issued, expires = statement['issued_at'], statement['expires_at']
        if not issued <= now < expires or expires - issued > MAX_VALIDITY:
            return None
        if not self._signature_ok(raw, signature):
            return None
        now = _clock(self.clock)
        self.challenges.observe(now)
        if (not issued <= now < expires
                or not self.challenges.consume(expected_challenge, issued, expires)):
            return None
        now = _clock(self.clock)
        self.challenges.observe(now)
        if not issued <= now < expires:
            return None
        return statement
