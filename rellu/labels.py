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
from typing import Any

from invoke.exceptions import Exit

from .repo import graphql, require_token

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


LABELS_QUERY = """
query ($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    id
    labels(first: 100, after: $cursor) {
      nodes { id name }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""

CREATE_LABEL = """
mutation ($repositoryId: ID!, $name: String!, $color: String!, $description: String!) {
  createLabel(input: {repositoryId: $repositoryId, name: $name, color: $color, description: $description}) {
    label { id }
  }
}
"""

UPDATE_LABEL = """
mutation ($id: ID!, $name: String!, $color: String!, $description: String!) {
  updateLabel(input: {id: $id, name: $name, color: $color, description: $description}) {
    label { id }
  }
}
"""


def initialize_labels(
    repository: str,
    *,
    token: str | None = None,
) -> None:
    token = require_token(token)
    labels = [_parse_label(line) for line in LABELS.splitlines() if line.strip()]
    repository_id, existing = _get_existing_labels(repository, token)
    for name, color, description in labels:
        variables = {"name": name, "color": color, "description": description}
        try:
            variables["id"] = existing[_normalize(name)]
        except KeyError:
            variables["repositoryId"] = repository_id
            graphql(CREATE_LABEL, variables, token)
        else:
            graphql(UPDATE_LABEL, variables, token)


def _get_existing_labels(repository: str, token: str) -> tuple[str, dict[str, str]]:
    """Return the repository ID and a normalized name -> label ID map."""
    owner, _, name = repository.partition("/")
    variables: dict[str, Any] = {"owner": owner, "name": name, "cursor": None}
    existing: dict[str, str] = {}
    while True:
        repo = graphql(LABELS_QUERY, variables, token)["repository"]
        labels = repo["labels"]
        for label in labels["nodes"]:
            existing[_normalize(label["name"])] = label["id"]
        if not labels["pageInfo"]["hasNextPage"]:
            return repo["id"], existing
        variables["cursor"] = labels["pageInfo"]["endCursor"]


def _parse_label(line: str) -> list[str]:
    tokens = re.split(r"\s{2,}", line)
    if len(tokens) == 2:
        tokens.append("")
    if len(tokens) != 3 or len(tokens[1]) != 6:
        raise Exit(f"Invalid label information:\n{line}")
    return tokens


def _normalize(label: str) -> str:
    return label.lower().replace(" ", "")
