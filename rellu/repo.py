# Copyright 2017- Robot Framework Foundation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os

from github import Auth, Github
from github.Repository import Repository
from invoke.exceptions import Exit


def resolve_token(token: str | None = None) -> str | None:
    """Resolve the GitHub token: the ``token`` argument, then ``GITHUB_TOKEN``."""
    return token or os.getenv("GITHUB_TOKEN") or None


def get_github(token: str | None = None) -> Github:
    return Github(auth=Auth.Token(token)) if token else Github()


def get_repository(
    name: str, token: str | None = None, auth_required: bool = False
) -> Repository:
    if auth_required and not token:
        raise Exit("GitHub token required: give --token or set GITHUB_TOKEN.")
    return get_github(token).get_repo(name)
