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
import warnings

from github import Auth, Github
from github.Repository import Repository
from invoke.exceptions import Exit


def resolve_token(token: str | None = None, password: str | None = None) -> str | None:
    """Resolve the GitHub token to use.

    The token comes from the ``token`` argument, then from ``GITHUB_TOKEN``.
    Without either, the deprecated ``password`` argument or ``GITHUB_PASSWORD``
    is used as the token. Username is not needed with a token and is ignored.

    Meant to be called directly by the public API function so that the
    deprecation warning points to the caller's code.
    """
    token = token or os.getenv("GITHUB_TOKEN")
    if token:
        return token
    password = password or os.getenv("GITHUB_PASSWORD")
    if password:
        warnings.warn(
            "GitHub username/password is deprecated and will be removed in "
            "rellu 3.0. The password is used as a token. Give a token or set "
            "GITHUB_TOKEN instead.",
            DeprecationWarning,
            stacklevel=3,
        )
    return password


def get_repository(
    name: str, token: str | None = None, auth_required: bool = False
) -> Repository:
    if auth_required and not token:
        raise Exit("GitHub token required: give --token or set GITHUB_TOKEN.")
    github = Github(auth=Auth.Token(token)) if token else Github()
    return github.get_repo(name)
