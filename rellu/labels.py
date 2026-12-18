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

import re

from invoke.exceptions import Exit

from .repo import get_repository, resolve_token

LABELS = """
bug                       d73a4a
enhancement               a2eeef
task                      ededed    Generic task not listed in release notes

alpha 1                   ffffff
alpha 2                   ffffff
alpha 3                   ffffff
beta 1                    ffffff
beta 2                    ffffff
beta 3                    ffffff
rc 1                      ffffff
rc 2                      ffffff
rc 3                      ffffff

backwards incompatible    fbca04
deprecation               fef2c0

duplicate                 000000
wont fix                  000000
invalid                   000000
in progress               ededed
pending                   ededed
needs review              ededed

good first issue          7057ff    Good for newcomers
help wanted               008672    Extra help appreciated
acknowledge               bc82e0    To be acknowledged in release notes

priority: critical        00441b
priority: high            006d2c
priority: medium          238b45
priority: low             41ae76
no notes                  2cf7c4    Issue does not need to be mentioned in release notes
"""


def initialize_labels(
    repository: str,
    username: str | None = None,
    password: str | None = None,
    *,
    token: str | None = None,
) -> None:
    token = resolve_token(token, password)
    repo = get_repository(repository, token, auth_required=True)
    labels = [_parse_label(line) for line in LABELS.splitlines() if line.strip()]
    existing_labels = {
        _normalize(label.name): label.name for label in repo.get_labels()
    }
    for name, color, description in labels:
        try:
            normalized = existing_labels[_normalize(name)]
        except KeyError:
            repo.create_label(name, color, description)
        else:
            repo.get_label(normalized).edit(name, color, description)


def _parse_label(line: str) -> list[str]:
    tokens = re.split(r"\s{2,}", line)
    if len(tokens) == 2:
        tokens.append("")
    if len(tokens) != 3 or len(tokens[1]) != 6:
        raise Exit(f"Invalid label information:\n{line}")
    return tokens


def _normalize(label: str) -> str:
    return label.lower().replace(" ", "")
