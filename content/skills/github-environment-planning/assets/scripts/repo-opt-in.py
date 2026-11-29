#!/usr/bin/env python3
"""Read the selected GitHub repository's deployment opt-in without caching."""
import argparse
import json
import os
import re
import sys
from urllib import error, request


ROLES = ("preview", "dev", "stage", "prod", "release")
MAX_RESPONSE_BYTES = 1024 * 1024


class Blocked(Exception):
    """An opt-in cannot be established from authoritative repository data."""


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # In particular, never forward a repository-reader token to another host.
        raise Blocked("GitHub API redirected the request")


def github_json(path, token):
    http_request = request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repo-init-environment-planning",
        },
    )
    opener = request.build_opener(NoRedirect())
    try:
        with opener.open(http_request, timeout=10) as response:
            if response.status != 200:
                raise Blocked("GitHub API did not return a successful response")
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise Blocked("GitHub API response was too large")
        result = json.loads(body)
        if not isinstance(result, dict):
            raise Blocked("GitHub API response was not an object")
        return result
    except (error.HTTPError, error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        # Avoid displaying authorization headers or untrusted API body contents.
        raise Blocked("GitHub API request was unavailable or invalid") from exc


def check_opt_in(role, environment, get_json=github_json):
    if role not in ROLES:
        raise Blocked("Unknown deployment role")
    if environment.get("GITHUB_API_URL", "https://api.github.com") != "https://api.github.com":
        raise Blocked("This reader requires the github.com API")
    repository = environment.get("GITHUB_REPOSITORY", "")
    repository_id = environment.get("GITHUB_REPOSITORY_ID", "")
    token = environment.get("GH_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/[A-Za-z0-9_.-]+", repository) or repository.split("/")[-1] in (".", ".."):
        raise Blocked("Missing or invalid repository identity")
    if not re.fullmatch(r"[1-9][0-9]*", repository_id):
        raise Blocked("Missing or invalid repository ID")
    if not token or any(char.isspace() for char in token):
        raise Blocked("Repository metadata reader token is unavailable")

    metadata = get_json("/repos/" + repository, token)
    if str(metadata.get("id", "")) != repository_id or str(metadata.get("full_name", "")).casefold() != repository.casefold():
        raise Blocked("Repository metadata did not match the current repository")
    variable = "REPO_INIT_" + role.upper() + "_ENABLED"
    record = get_json("/repos/" + repository + "/actions/variables/" + variable, token)
    if record.get("name") != variable or record.get("value") != "true":
        raise Blocked("Repository-level deployment opt-in is absent or disabled")
    return variable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=ROLES, required=True)
    args = parser.parse_args()
    try:
        variable = check_opt_in(args.role, os.environ)
    except Blocked as exc:
        print("Deployment blocked: " + str(exc), file=sys.stderr)
        return 1
    print("Verified repository-level opt-in " + variable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
