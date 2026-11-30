#!/usr/bin/env python3
"""Discover one deployment environment without entering or creating it."""
import argparse
import json
import os
import re
import sys
from urllib import error, request

ROLES = ("preview", "dev", "stage", "prod")
MAX_RESPONSE = 1024 * 1024


class Unavailable(Exception):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Unavailable("GitHub API redirected the request")


def get_json(path, token):
    req = request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "repo-init-dry-run",
    })
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=10) as response:
            if response.status != 200:
                raise Unavailable("GitHub API did not return a successful response")
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise Unavailable("GitHub API response was too large")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise Unavailable("GitHub API response was invalid")
        return value
    except error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise Unavailable("GitHub API request was unavailable") from exc
    except (error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Unavailable("GitHub API request was unavailable or invalid") from exc


def discover(role, environment, get=get_json):
    if role not in ROLES:
        raise Unavailable("Unknown deployment environment")
    if environment.get("GITHUB_API_URL", "https://api.github.com") != "https://api.github.com":
        raise Unavailable("This discovery template requires the github.com API")
    repo = environment.get("GITHUB_REPOSITORY", "")
    repo_id = environment.get("GITHUB_REPOSITORY_ID", "")
    token = environment.get("GH_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/[A-Za-z0-9_.-]+", repo) or repo.split("/")[-1] in (".", ".."):
        raise Unavailable("Missing or invalid repository identity")
    if not re.fullmatch(r"[1-9][0-9]*", repo_id) or not token or any(c.isspace() for c in token):
        raise Unavailable("Repository identity or read token is unavailable")
    metadata = get("/repos/" + repo, token)
    if not metadata or str(metadata.get("id", "")) != repo_id or str(metadata.get("full_name", "")).casefold() != repo.casefold():
        raise Unavailable("Repository metadata was unavailable or mismatched")
    result = get("/repos/" + repo + "/environments/" + role, token)
    if result is None:
        return "absent or inaccessible"
    if result.get("name") != role:
        raise Unavailable("Environment metadata was mismatched")
    return "present"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=ROLES, required=True)
    args = parser.parse_args()
    try:
        status = discover(args.environment, os.environ)
    except Unavailable as exc:
        print("Dry-run discovery blocked: " + str(exc), file=sys.stderr)
        return 1
    print("### Deployment dry-run discovery")
    print(f"Environment `{args.environment}`: {status}.")
    print("No environment was entered or created; no target credentials or deployment were used.")
    print("Environment and repository owners must verify provisioning and protections. "
          "Artifact, eligibility, authorization, target access, and deployment behavior remain unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
