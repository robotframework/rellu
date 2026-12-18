import os  # deliberate lint failure, throwaway PR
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

"""Utilities to ease creating releases on GitHub.

These utilities are designed to be used by Robot Framework and tools/libraries
in its ecosystem, but they can be used by other projects too.

Utilities use Invoke <http://pyinvoke.org> internally. Project specific
documentation, such as the Releasing section in rellu's own CONTRIBUTING.md,
ought to contain more details about releasing.
"""

from importlib import metadata

from .labels import initialize_labels
from .releasenotes import Issue, ReleaseNotesGenerator
from .version import Version

try:
    __version__ = metadata.version("rellu")
except metadata.PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = ["Issue", "ReleaseNotesGenerator", "Version", "initialize_labels"]
