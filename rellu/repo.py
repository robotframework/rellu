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

    Explicit arguments win over environment variables, and a token wins over
    a password from the same source. The order is the ``token`` argument,
    the deprecated ``password`` argument, ``GITHUB_TOKEN`` and the deprecated
    ``GITHUB_PASSWORD``. A password is used as the token. Username is not
    needed with a token and is ignored.

    Meant to be called directly by the public API function so that the
    deprecation warning points to the caller's code.
    """
    if token:
        return token
    if password:
        _warn_password_deprecated()
        return password
    token = os.getenv("GITHUB_TOKEN")
    if token:
        return token
    password = os.getenv("GITHUB_PASSWORD")
    if password:
        _warn_password_deprecated()
        return password
    return None


def _warn_password_deprecated() -> None:
    warnings.warn(
        "GitHub username/password is deprecated and will be removed in "
        "rellu 3.0. The password is used as a token. Give a token or set "
        "GITHUB_TOKEN instead.",
        DeprecationWarning,
        stacklevel=4,
    )


def get_github(token: str | None = None) -> Github:
    return Github(auth=Auth.Token(token)) if token else Github()


def get_repository(
    name: str, token: str | None = None, auth_required: bool = False
) -> Repository:
    if auth_required and not token:
        raise Exit("GitHub token required: give --token or set GITHUB_TOKEN.")
    return get_github(token).get_repo(name)
