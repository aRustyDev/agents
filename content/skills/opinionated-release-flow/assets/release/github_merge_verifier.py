"""Read-only candidate-to-squash merge observations for a trusted host.

This adapter does not authenticate historical push payloads, prove that GitHub
used squash, evaluate review policy, or supply an authorization fence. Those
must be established by the independently protected authority required below.
GitHub observations and sampled bracketing are not an atomic snapshot.
"""

from dataclasses import asdict, dataclass
import json
import re
from urllib.parse import quote

import github_attempt_reader
import receipt
import release_pair


class MergeDenied(Exception):
    """A merge identity, observation or independent control was unavailable."""


@dataclass(frozen=True)
class MergePins:
    """Independently configured values, never selected by an incoming receipt."""

    repository: str
    repository_id: int
    pull_request: int
    pull_request_id: int
    base_ref: str
    head_ref: str
    final_head_sha: str
    squash_sha: str
    push_run_id: int
    push_attempt: int
    push_before_sha: str
    push_after_sha: str


def _require(value):
    if not value:
        raise MergeDenied('Merge evidence denied') from None


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _validate(pins, reader):
    _require(type(pins) is MergePins
             and type(pins.repository) is str
             and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', pins.repository)
             and all(part not in ('.', '..') for part in pins.repository.split('/'))
             and all(type(getattr(pins, key)) is int and 0 < getattr(pins, key) <= receipt.MAX_ID
                     for key in ('repository_id', 'pull_request', 'pull_request_id', 'push_run_id', 'push_attempt'))
             and receipt._git_ref(pins.base_ref) and receipt._git_ref(pins.head_ref)
             and pins.base_ref != pins.head_ref
             and all(type(getattr(pins, key)) is str and re.fullmatch(r'[0-9a-f]{40}', getattr(pins, key))
                     for key in ('final_head_sha', 'squash_sha', 'push_before_sha', 'push_after_sha'))
             and pins.final_head_sha != pins.squash_sha
             and pins.push_before_sha != pins.squash_sha
             and type(reader) is github_attempt_reader.GitHubAttemptReader
             and reader.state in ('in_progress', 'completed_success'))
    expected = reader.expected
    _require(expected.repository == pins.repository and expected.repository_id == pins.repository_id
             and expected.event_name == 'push' and expected.ref == pins.base_ref
             and expected.sha == pins.push_after_sha and expected.run_id == pins.push_run_id
             and expected.run_attempt == pins.push_attempt)


class GitHubMergeVerifier:
    """A `release_pair.verify_merge` adapter with mandatory external authority.

    `reader` is an independently configured GitHubAttemptReader for one exact
    protected-branch push job and attempt. Its host must authenticate its App,
    repository-only read scope, grants, expiry, workflow bytes and custody.
    `verify_authority(pins, candidate_bytes, squash_bytes, observation)` must
    independently authenticate the event-time push ref and before/after and
    link them to that run/attempt, establish the approved squash method and H
    at merge, exact-head review and message/signature policy, and hold/recheck
    the non-bypassable current authorization and writer fence. It must use its
    own protected records, not trust these sampled API fields or the receipts.
    A callback returning True is not proof this authority exists. The caller
    must maintain the fence across publication and recheck after waiting.
    """

    def __init__(self, pins, reader, *, verify_authority):
        try:
            _validate(pins, reader)
            _require(callable(verify_authority))
            self.pins, self.reader, self.authority = pins, reader, verify_authority
            self.prefix = '/repos/' + pins.repository
            return
        except Exception:
            pass
        raise MergeDenied('Merge verifier configuration denied') from None

    def _pull(self, value, *, associated=False):
        p = self.pins
        _require(type(value) is dict and type(value.get('id')) is int and value['id'] == p.pull_request_id
                 and type(value.get('number')) is int and value['number'] == p.pull_request
                 and value.get('state') == 'closed'
                 and (associated or value.get('merged') is True)
                 and value.get('merge_commit_sha') == p.squash_sha
                 and type(value.get('merged_at')) is str and 0 < len(value['merged_at']) <= 64
                 and type(value.get('base')) is dict and type(value.get('head')) is dict)
        base, head = value['base'], value['head']
        _require(type(base.get('repo')) is dict and type(head.get('repo')) is dict
                 and type(base['repo'].get('id')) is int and base['repo']['id'] == p.repository_id
                 and type(head['repo'].get('id')) is int and head['repo']['id'] == p.repository_id
                 and base['repo'].get('full_name') == head['repo'].get('full_name') == p.repository
                 and base.get('ref') == p.base_ref[len('refs/heads/'):]
                 and head.get('ref') == p.head_ref[len('refs/heads/'):]
                 and head.get('sha') == p.final_head_sha
                 and type(value.get('title')) is str and type(value.get('body')) in (str, type(None)))
        # Keep the exact sampled PR object for the independent authority and
        # bracket comparison; it may need title/body attribution and reviewers.
        return value

    def _associated_pull(self):
        p = self.pins
        path = self.prefix + '/commits/' + p.squash_sha + '/pulls'
        found = []
        for page in range(1, 4):
            values = self.reader._get(path, {'per_page': 100, 'page': page})
            _require(type(values) is list and len(values) <= 100)
            if not values:
                _require(len(found) == 1)
                return self._pull(found[0], associated=True)
            found.extend(values)
            # Any second associated PR is ambiguous for this limited adapter.
            _require(len(found) == 1 and len(values) < 100)
        raise MergeDenied('Incomplete PR association') from None

    def _ancestor(self, base, head):
        value = self.reader._get(self.prefix + '/compare/' + base + '...' + head,
                                 {'per_page': 1, 'page': 1})
        _require(type(value) is dict and type(value.get('base_commit')) is dict
                 and value['base_commit'].get('sha') == base
                 and type(value.get('merge_base_commit')) is dict
                 and value['merge_base_commit'].get('sha') == base
                 and type(value.get('ahead_by')) is int and type(value.get('behind_by')) is int
                 and value['behind_by'] == 0)
        if base == head:
            _require(value.get('status') == 'identical' and value['ahead_by'] == 0)
        else:
            _require(value.get('status') == 'ahead' and value['ahead_by'] > 0)
        # The possibly truncated commits list is deliberately not used.
        return {'base': base, 'head': head, 'status': value['status'],
                'ahead_by': value['ahead_by'], 'behind_by': value['behind_by'],
                'merge_base': value['merge_base_commit']['sha']}

    def _observe(self):
        p = self.pins
        pull = self._pull(self.reader._get(self.prefix + '/pulls/' + str(p.pull_request)))
        associated = self._associated_pull()
        _require(associated['id'] == pull['id'])
        commit = self.reader._get(self.prefix + '/commits/' + p.squash_sha)
        _require(type(commit) is dict and commit.get('sha') == p.squash_sha
                 and type(commit.get('parents')) is list and len(commit['parents']) == 1
                 and type(commit['parents'][0]) is dict
                 and type(commit['parents'][0].get('sha')) is str
                 and re.fullmatch(r'[0-9a-f]{40}', commit['parents'][0]['sha'])
                 and type(commit.get('commit')) is dict
                 and type(commit['commit'].get('verification')) is dict
                 and commit['commit']['verification'].get('verified') is True)
        ref_path = quote(p.base_ref[len('refs/'):], safe='/')
        ref = self.reader._get(self.prefix + '/git/ref/' + ref_path)
        _require(type(ref) is dict and ref.get('ref') == p.base_ref
                 and type(ref.get('object')) is dict and ref['object'].get('type') == 'commit'
                 and type(ref['object'].get('sha')) is str
                 and re.fullmatch(r'[0-9a-f]{40}', ref['object']['sha']))
        tip = ref['object']['sha']
        relations = [self._ancestor(p.push_before_sha, p.squash_sha),
                     self._ancestor(p.squash_sha, p.push_after_sha),
                     self._ancestor(p.push_after_sha, tip)]
        return {'pull': pull, 'associated_pull': associated, 'squash_commit': commit,
                'base_ref': ref, 'ancestry': relations}

    def __call__(self, policy, candidate_bytes, squash_bytes):
        try:
            _validate(self.pins, self.reader)
            _require(type(policy) is release_pair.PairPolicy)
            p = self.pins
            _require(all(getattr(policy, key) == getattr(p, key) for key in
                         ('repository_id', 'pull_request', 'base_ref', 'head_ref', 'final_head_sha', 'squash_sha')))
            candidate, squash = receipt.parse_receipt(candidate_bytes), receipt.parse_receipt(squash_bytes)
            for item, mode in ((candidate, 'candidate'), (squash, 'squash')):
                _require(item['mode'] == mode and all(item[key] == getattr(p, key) for key in
                         ('repository_id', 'pull_request', 'base_ref', 'head_ref', 'final_head_sha'))
                         and item['base_repository_id'] == item['head_repository_id'] == p.repository_id)
            _require(candidate['source_sha'] == p.final_head_sha and squash['source_sha'] == p.squash_sha
                     and squash['triggering_push_run_id'] == p.push_run_id
                     and squash['triggering_push_attempt'] == p.push_attempt
                     and squash['triggering_push_before_sha'] == p.push_before_sha
                     and squash['triggering_push_sha'] == p.push_after_sha)
            self.reader.lookup(self.reader.expected)
            first = self._observe()
            captured = _canonical(first)
            _require(self.authority(p, candidate_bytes, squash_bytes, first) is True
                     and _canonical(first) == captured)
            self.reader.lookup(self.reader.expected)
            second = self._observe()
            _require(_canonical(second) == captured
                     and self.authority(p, candidate_bytes, squash_bytes, second) is True
                     and _canonical(second) == captured)
            self.reader.lookup(self.reader.expected)
            return True
        except Exception:
            pass
        raise MergeDenied('Merge verification unavailable or inconsistent') from None
