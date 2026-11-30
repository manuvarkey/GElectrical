# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
#
# Adapted from GEstimator modern/backend/mcp_skills.py at c56c3a6e (library
# manifests, skill packages, bounded reads, published snapshots).

"""Skill libraries published as read-only MCP resources.

Bundled libraries live in ``modern/backend/data/skills/<library>/``, user
libraries in ``<user data>/mcp/skills/<library>/``. A library has a
``library.json`` manifest (``schema_version`` 1, ``id``, ``name``,
``description``) and one folder per skill with a ``SKILL.md`` (front matter
``name`` equal to the folder and ``description``) and optional
``references/*.md``. URIs: ``gelectrical://skills/<library>/<skill>[/<path>]``.

The ``shared`` library is always published with the selected one. Paths from
MCP requests never reach the file system: reads look up the snapshot taken
at the last refresh.
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'data' / 'skills'
SCHEME = 'gelectrical://skills/'
MIME = 'text/markdown'
DEFAULT_LIBRARY = 'generic'
SHARED_LIBRARY = 'shared'
SEGMENT = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
MAX_DEPTH = 3
MAX_BYTES = 256 * 1024
MAX_URI = 300
MANIFEST = 'library.json'


class ResourceNotFound(LookupError):
    def __init__(self, uri):
        super().__init__('Resource not found: %s' % str(uri)[:MAX_URI])
        self.uri = uri


def user_directory(data_dir):
    return Path(data_dir) / 'mcp' / 'skills'


def valid_id(value):
    return isinstance(value, str) and len(value) <= 64 and SEGMENT.fullmatch(value) is not None


def _front_matter(text):
    if not text.startswith('---\n'):
        return {}, text
    end = text.find('\n---\n', 4)
    if end < 0:
        return {}, text
    fields = {}
    for line in text[4:end].splitlines():
        key, sep, value = line.partition(':')
        if sep and key.strip():
            fields[key.strip()] = value.strip().strip('"')
    return fields, text[end + 5:]


def _read_file(path, root):
    """Bounded UTF-8 read of a regular file inside ``root`` (no symbolic links)"""
    if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root.resolve(strict=True)):
        raise ValueError('File must be inside its package and cannot be a symbolic link')
    if not path.is_file():
        raise ValueError('Expected a regular file')
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('File exceeds the 256 KiB limit')
    return data.decode('utf-8').replace('\r\n', '\n')


@dataclass(frozen=True)
class SkillDocument:
    metadata: dict
    text: str


@dataclass(frozen=True)
class SkillLibrary:
    identity: str
    name: str
    description: str
    bundled: bool
    documents: dict

    def summary(self):
        return {'id': self.identity, 'name': self.name, 'description': self.description, 'bundled': self.bundled}


def _load_library(folder, bundled, issues):
    if folder.is_symlink():
        raise ValueError('Library folder cannot be a symbolic link')
    try:
        manifest = json.loads(_read_file(folder / MANIFEST, folder))
    except RecursionError as error:
        raise ValueError('library.json is nested too deeply') from error
    if not isinstance(manifest, dict) or manifest.get('schema_version') != 1 \
            or isinstance(manifest.get('schema_version'), bool):
        raise ValueError('library.json must declare schema_version 1')
    identity = manifest.get('id')
    if not valid_id(identity):
        raise ValueError('library.json needs a lowercase id')
    name, description = manifest.get('name'), manifest.get('description', '')
    if not isinstance(name, str) or not name.strip() or len(name) > 120:
        raise ValueError('library.json needs a name of up to 120 characters')
    if not isinstance(description, str) or len(description) > 400:
        raise ValueError('library.json description must be at most 400 characters')
    documents = {}
    for package in sorted(folder.iterdir()):
        try:
            if package.name.startswith('.') or not (package.is_dir() or package.is_symlink()):
                continue
            if package.is_symlink() or not valid_id(package.name):
                raise ValueError('Use a regular skill folder with a lowercase skill id')
            _load_package(identity, package, documents, issues)
        except (OSError, ValueError, UnicodeError) as error:
            issues.append('%s/%s: %s' % (folder.name, package.name, error))
    if not documents:
        raise ValueError('Library has no readable skill packages')
    return SkillLibrary(identity, name.strip(), description.strip(), bundled, documents)


def _load_package(library, package, documents, issues):
    prefix = SCHEME + library + '/' + package.name
    source = package / 'SKILL.md'
    _add_document(documents, prefix, package.name, source, package, main=True)
    for path in sorted(package.rglob('*.md')):
        if path == source:
            continue
        parts = path.relative_to(package).parts
        if len(parts) > MAX_DEPTH or not valid_id(path.stem) or not all(valid_id(p) for p in parts[:-1]):
            continue
        relative = '/'.join(parts)[:-3]   # URIs without the .md suffix
        try:
            _add_document(documents, prefix + '/' + relative, package.name + '/' + relative, path, package)
        except (OSError, ValueError, UnicodeError) as error:
            issues.append('%s/%s/%s: %s' % (library, package.name, relative, error))


def _add_document(documents, uri, name, path, package, main=False):
    if len(uri) > MAX_URI:
        raise ValueError('Skill URI is too long')
    text = _read_file(path, package)
    fields, body = _front_matter(text)
    if not fields.get('description') or (main and fields.get('name') != name):
        raise ValueError('Skills need a description and SKILL.md must name its package')
    title = next((line[2:].strip() for line in body.splitlines() if line.startswith('# ')), name)
    metadata = {'uri': uri, 'name': name, 'title': title, 'description': fields['description'],
                'mimeType': MIME, 'size': len(text.encode('utf-8')),
                'annotations': {'audience': ['assistant'], 'priority': 1.0 if main else 0.5}}
    documents[uri] = SkillDocument(metadata, text)


@dataclass(frozen=True)
class SkillCatalog:
    """One published snapshot used by resources and tool reads"""
    library_id: str
    documents: dict

    def list_resources(self):
        return [document.metadata for document in self.documents.values()]

    def read(self, uri):
        if not isinstance(uri, str) or len(uri) > MAX_URI or uri not in self.documents:
            raise ResourceNotFound(uri)
        return self.documents[uri].text

    def skills(self):
        """Skills with their references (for clients without resource support)"""
        catalog = {}
        for resource in self.list_resources():
            library, skill, *parts = resource['uri'][len(SCHEME):].split('/')
            key = library + '/' + skill
            entry = {'uri': resource['uri'], 'title': resource['title'], 'description': resource['description']}
            if parts:
                catalog[key]['references'].append(dict(entry, path='/'.join(parts)))
            else:
                catalog[key] = dict(entry, references=[])
        return list(catalog.values())


class SkillLibraries:
    def __init__(self, packaged=ROOT, user=None, requested=DEFAULT_LIBRARY):
        self.packaged = Path(packaged)
        self.user = Path(user) if user is not None else None
        self.requested = requested
        self.refresh()

    def refresh(self):
        libraries, issues = {}, []
        roots = [(self.packaged, True)] + ([(self.user, False)] if self.user is not None else [])
        for root, bundled in roots:
            try:
                folders = sorted(root.iterdir())
            except FileNotFoundError:
                if bundled:
                    issues.append('Packaged skill library folder is unavailable')
                continue
            except OSError as error:
                issues.append('Cannot scan skill libraries in %s: %s' % (root, error))
                continue
            for folder in folders:
                try:
                    if folder.name.startswith('.') or not (folder.is_dir() or folder.is_symlink()):
                        continue
                    library = _load_library(folder, bundled, issues)
                    if library.identity in libraries or (
                            not bundled and library.identity in (DEFAULT_LIBRARY, SHARED_LIBRARY)):
                        raise ValueError("Duplicate or reserved library id '%s'" % library.identity)
                    libraries[library.identity] = library
                except (OSError, ValueError, UnicodeError) as error:
                    issues.append('%s: %s' % (folder.name, error))
        self._libraries, self.issues = libraries, issues
        self._publish()
        return self.status()

    def select(self, identity):
        self.requested = identity
        self._publish()

    def _publish(self):
        active_id = self.requested if self.requested in self._libraries and self.requested != SHARED_LIBRARY \
            else DEFAULT_LIBRARY
        documents = {}
        for identity in (active_id, SHARED_LIBRARY):
            if identity in self._libraries:
                documents.update(self._libraries[identity].documents)
        # Replacing the object keeps each request on one snapshot
        self.active = SkillCatalog(active_id, documents)

    def status(self):
        return {'libraries': [library.summary() for identity, library in self._libraries.items()
                              if identity != SHARED_LIBRARY],
                'active_library': self.active.library_id, 'requested_library': self.requested,
                'user_directory': str(self.user) if self.user is not None else None,
                'issues': list(self.issues)}

    def open_directory(self):
        os.makedirs(self.user, exist_ok=True)
        return str(self.user)
