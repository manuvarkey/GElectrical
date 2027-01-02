"""The overview of the code names only files, classes and functions that exist.

Everything in code type in docs/architecture/code-overview.md is a name of the code or a path, and
so are the names in its diagrams. The test does not check what the overview says about them.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OVERVIEW = ROOT / 'docs' / 'architecture' / 'code-overview.md'
SOURCES = [*ROOT.glob('gelectrical/**/*.py'), *ROOT.glob('modern/backend/**/*.py'),
           *ROOT.glob('modern/src/**/*.ts'), *ROOT.glob('modern/src-tauri/src/*.rs')]
# Those in the sequence diagrams that are not in the code
PEOPLE = {'User', 'AI assistant'}

# Definitions in TypeScript and Rust
CLASSES = re.compile(r'^\s*(?:export |pub )*(?:class|interface|struct|function) (\w+)', re.M)
MEMBERS = re.compile(r'(?:function|fn) (\w+)|^  (?:async )?(\w+)(?:<\w+>)?\(', re.M)
# Methods of the backend and tools of the MCP server, for example @command('drawing.move')
SERVICES = re.compile(r"^@\w+\('([\w.]+)'", re.M)


def python_names(text):
    """``{class or function: names of its members}`` of a Python file"""
    found = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef):
            found.setdefault(node.name, set())
        if isinstance(node, ast.ClassDef):
            members = found.setdefault(node.name, set())
            # Methods, and the names given in the class itself
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    members.add(item.name)
                elif isinstance(item, ast.AnnAssign):
                    members.add(item.target.id)
            # self.name = ... in a method
            members.update(item.attr for item in ast.walk(node)
                           if isinstance(item, ast.Attribute) and isinstance(item.ctx, ast.Store)
                           and isinstance(item.value, ast.Name) and item.value.id == 'self')
    return found


def code_names():
    """``{class or function: names of its members}`` of all sources. In TypeScript and Rust the
    members are all functions of the file."""
    names = {}
    for path in SOURCES:
        text = path.read_text(encoding='utf-8')
        if path.suffix == '.py':
            found = python_names(text)
            found.update({service: set() for service in SERVICES.findall(text)})
        else:
            members = {first or second for first, second in MEMBERS.findall(text)}
            found = {name: members for name in {*CLASSES.findall(text), *members}}
        for name, members in found.items():
            names.setdefault(name, set()).update(members)
    return names


def missing_names(text):
    """The names in the overview ``text`` that are not in the code, sorted"""
    names = code_names()
    known = set(names).union(*names.values())
    files = ['/' + path.relative_to(ROOT).as_posix() for path in SOURCES]
    missing = set()

    def check(name):
        """``name``: a path from the top of the repository, the end of one (``gepro.py``), or a name"""
        name = name.removesuffix('()')
        in_sources = name.endswith(('.py', '.ts')) and any(path.endswith('/' + name) for path in files)
        in_sources = in_sources or name.endswith('/') and any('/' + name in path for path in files)
        if not (name in known or '/' in name and (ROOT / name).exists() or in_sources):
            missing.add(name)

    # Step 1: the text, without the diagrams
    for name in re.findall(r'`([^`\n]+)`', re.sub(r'```.*?```', '', text, flags=re.S)):
        check(name)
    for diagram in re.findall(r'```mermaid\n(.*?)```', text, re.S):
        # Step 2: class diagrams: each member belongs to its class
        for name, members in re.findall(r'^ *class (\w+)(?: \{(.*?)\})?', diagram, re.S | re.M):
            check(name)
            missing.update('%s.%s' % (name, member) for member in re.findall(r'\+(\w+)', members)
                           if member not in names.get(name, ()))
        # Step 3: sequence diagrams: who takes part, and the calls in messages and notes, as name(...) or service.name
        for name in re.findall(r'(?:participant|actor) \w+ as (.+)', diagram):
            if name not in PEOPLE:
                check(name)
        for message in re.findall(r'^ *(?:\w+-?->>\w+|Note over [\w,]+): (.+)', diagram, re.M):
            for name in re.findall(r'(\w+)\(|\b([a-z]+\.[a-z_]+)\b', message):
                check(name[0] or name[1])
    return sorted(missing)


def test_the_overview_names_what_exists():
    assert missing_names(OVERVIEW.read_text(encoding='utf-8')) == []


def test_a_name_that_does_not_exist_is_found():
    text = ('`no_function` `gelectrical/model/no_file.py` `run_analysis`\n'
            '```mermaid\nclassDiagram\n    class Session {\n        +no_method()\n        +undo()\n    }\n```\n'
            '```mermaid\nsequenceDiagram\n    participant A as NoClass\n    A->>A: no_call(), analysis.start\n```\n')
    assert missing_names(text) == ['NoClass', 'Session.no_method', 'gelectrical/model/no_file.py', 'no_call',
                                   'no_function']
