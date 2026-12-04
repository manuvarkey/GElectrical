"""Drive the headless GElectrical engine for baseline capture (M2).

``capture.py`` runs every capture step on the engine alone: no GTK, no
display. PyGObject is blocked, so a GTK import anywhere in the engine fails
the capture. The names (``import_legacy``, ``LegacySession``) are those of
the retired GTK capture module (ADR 0030), whose interface this keeps.
"""

import copy
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def isolate_environment(scratch_dir=None):
    """Point per-user directories at a scratch folder, fix the locale and
    block PyGObject, so that user settings and locale cannot change
    captured values. Must run before ``gelectrical`` is imported."""
    scratch_dir = scratch_dir or tempfile.mkdtemp(prefix='gelectrical_baseline_home_')
    for var, sub in (('XDG_DATA_HOME', 'data'), ('XDG_CONFIG_HOME', 'config'),
                     ('XDG_CACHE_HOME', 'cache'), ('XDG_STATE_HOME', 'state')):
        path = os.path.join(scratch_dir, sub)
        os.makedirs(path, exist_ok=True)
        os.environ[var] = path
    os.environ['LC_ALL'] = 'C.UTF-8'
    os.environ['LANG'] = 'C.UTF-8'
    sys.modules['gi'] = None
    return scratch_dir


def import_legacy():
    """Return (None, misc-like namespace) built from the engine modules."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    sys.modules.setdefault('gi', None)
    from gelectrical.core import constants, style, undoable, fields
    ns = types.SimpleNamespace()
    for module in (constants, fields, undoable):
        for name in dir(module):
            if not name.startswith('__'):
                setattr(ns, name, getattr(module, name))
    # Style values are read live from gelectrical.core.style
    ns_class = type('EngineMisc', (types.SimpleNamespace,), {
        '__getattr__': lambda self, name: getattr(style, name)})
    misc = ns_class(**vars(ns))
    return None, misc


class LegacySession:
    """One headless ProjectModel with one project loaded."""

    def __init__(self):
        _, misc = import_legacy()
        self.misc = misc
        from gelectrical import undo
        from gelectrical.model.project import ProjectModel
        self.stack = undo.Stack()
        self.stack.savepoint()
        self.project = ProjectModel(stack=self.stack)
        self.messages = []

        def listener(event, **data):
            if event == 'diagnostics':
                self.messages.append(copy.deepcopy(data['results']))

        self.project.subscribe(listener)

    def open(self, filename):
        from gelectrical import persistence
        persistence.load_project(self.project, os.path.abspath(filename))
        self.stack.clear()
        self.stack.savepoint()

    def save(self, filename):
        from gelectrical import persistence
        persistence.save_project(self.project, os.path.abspath(filename))
        self.stack.savepoint()

    def close(self):
        pass

    @property
    def sim(self):
        return self.project.get_project_fields(page='Simulation')

    def elements(self):
        for page, drawing_model in enumerate(self.project.drawing_models):
            for index, element in enumerate(drawing_model.elements):
                yield (page, index), element
