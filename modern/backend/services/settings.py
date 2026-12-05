# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Program settings storage (same file and format as the legacy GTK app:
``settings.ini`` with truncated field dictionaries in the user data
directory) and the user equipment library folder.

``GELECTRICAL_USER_DATA_DIR`` overrides the user data directory (tests,
portable installs). The drawing, report and report graph fonts apply to the
process-wide style (``core.style``) as in the legacy app; unavailable fonts
fall back to ``monospace`` with a warning (A11, A12). The dark theme, the
interface font (empty: system font) and the graph font settings are applied
by the frontend.
"""

import copy
import re
import json
import logging
import os

from gelectrical.core import constants, fonts, paths, style
from gelectrical.core.fields import new_program_settings, update_fields_dict, get_fields_dict_trunc

from ..desktop_font import desktop_font
from ..dto import fields_schema, field_values
from ..protocol import ServiceError, FILE_ERROR, invalid
from ..registry import runtime_method
from .common import validate_field_value

log = logging.getLogger(__name__)

MAX_RECENT_FILES = 10
# Window view state (panel widths, dialog sizes): numbers or [width, height]
VIEW_KEY = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
MAX_VIEW_KEYS = 32
MAX_VIEW_SIZE = 10000
GENERIC_FONTS = ('monospace', 'sans', 'sans-serif', 'serif', 'cursive', 'fantasy', 'system-ui')
FONT_SETTINGS = (('drawing_font', 'Drawing Font'), ('graph_font', 'Graph Font'), ('report_font', 'Report Font'),
                 ('report_graph_font', 'Report Graph Font'))


def font_str_parse(text):
    """``(family, size)`` of a font setting such as ``"osifont 7"`` or
    ``"DejaVu Sans Bold 10"`` (Pango description subset: style words are
    dropped; family lower case as in the legacy parser)"""
    words = str(text).replace(',', ' ').split()
    size = None
    if words:
        try:
            size = float(words[-1])
            words = words[:-1]
        except ValueError:
            size = None
    styles = {'bold', 'italic', 'oblique', 'light', 'medium', 'semi-bold', 'heavy', 'normal', 'regular',
              'condensed', 'book'}
    while len(words) > 1 and words[-1].lower() in styles:
        words = words[:-1]
    family = ' '.join(words).lower()
    if size is not None and size.is_integer():
        size = int(size)
    return family, size


def installed_font_families():
    """Lower-case font family names known to fontconfig, the bundled
    fonts included"""
    try:
        return {name.lower() for name in fonts.system_font_families()}
    except Exception:
        log.warning('installed_font_families - font list unavailable', exc_info=True)
        return None


def default_user_data_dir():
    override = os.environ.get('GELECTRICAL_USER_DATA_DIR')
    if override:
        return override
    import appdirs
    dirs = appdirs.AppDirs(constants.PROGRAM_NAME, constants.PROGRAM_AUTHOR, version=constants.PROGRAM_VER)
    return dirs.user_data_dir


class SettingsStore:
    """Program settings of one backend process"""

    def __init__(self, data_dir=None, persist=True, apply_style=None):
        self.data_dir = data_dir or default_user_data_dir()
        self.persist = persist
        # Fonts change the process-wide style; stores for tests keep the defaults
        self.apply_style = persist if apply_style is None else apply_style
        self.font_warnings = []
        self.filename = os.path.join(self.data_dir, 'settings.ini')
        self.recent_filename = os.path.join(self.data_dir, 'recent.json')
        self.recent_files = []
        self.view_filename = os.path.join(self.data_dir, 'view.json')
        self.view = {}
        self.library_dir = os.path.join(self.data_dir, 'database')
        self.values = new_program_settings()
        if persist:
            self._load()
            self._load_recent()
            self._load_view()
        self.values['Paths']['library_path']['value'] = self.library_dir
        paths.set_user_library_dir(self.library_dir)
        self.check_fonts()

    def check_fonts(self, families=None):
        """Legacy ``check_for_bad_font_settings`` (A12): unavailable fonts fall
        back to ``monospace`` (stored values are kept) and are listed in
        ``font_warnings``; then the fonts apply to the style when enabled"""
        interface = self.values['Interface']
        if families is None:
            families = self._font_families(interface)
        effective, warnings = {}, []
        for code, caption in FONT_SETTINGS:
            family, size = font_str_parse(interface[code]['value'])
            if families is not None and family not in GENERIC_FONTS and family not in families:
                warnings.append({'code': code, 'caption': caption, 'family': family, 'fallback': 'monospace'})
                family = 'monospace'
            effective[code] = (family, size)
        # Interface font of the desktop window: empty family is the system font;
        # an unavailable family falls back to it
        family, size = font_str_parse(interface['interface_font']['value'])
        if family and families is not None and family not in GENERIC_FONTS and family not in families:
            warnings.append({'code': 'interface_font', 'caption': interface['interface_font']['caption'],
                             'family': family, 'fallback': 'system font'})
            family = ''
        effective['interface_font'] = (family, size)
        self.font_warnings = warnings
        self.effective_fonts = effective
        if self.apply_style:
            face, size = effective['drawing_font']
            style.set_schematic_font(face, size or style.SCHEM_FONT_SIZE)
            style.GRAPH_FONT_FACE, style.GRAPH_FONT_SIZE = effective['graph_font'][0], \
                effective['graph_font'][1] or style.GRAPH_FONT_SIZE
            style.REPORT_FONT_FACE, style.REPORT_FONT_SIZE = effective['report_font'][0], \
                effective['report_font'][1] or style.REPORT_FONT_SIZE
            style.REPORT_GRAPH_FONT_FACE, style.REPORT_GRAPH_FONT_SIZE = effective['report_graph_font'][0], \
                effective['report_graph_font'][1] or style.REPORT_GRAPH_FONT_SIZE
        return warnings

    @staticmethod
    def _font_families(interface):
        """Installed font families for :meth:`check_fonts`. When every
        configured family is generic, bundled or empty (the defaults), none
        needs looking up and the bundled and generic names are returned
        without listing the system fonts (backend start time, packaging
        section 6); otherwise :func:`installed_font_families`."""
        known = set(GENERIC_FONTS) | {name.lower() for name in fonts.bundled_families()}
        codes = [code for code, _caption in FONT_SETTINGS] + ['interface_font']
        configured = {font_str_parse(interface[code]['value'])[0] for code in codes}
        if configured <= known | {''}:
            return known
        return installed_font_families()

    def _load(self):
        try:
            os.makedirs(self.library_dir, exist_ok=True)
            if os.path.exists(self.filename):
                with open(self.filename, 'r', encoding='utf-8') as fp:
                    stored = json.load(fp)
                self.values = update_fields_dict(new_program_settings(), stored)
                log.info('SettingsStore - load - program settings opened at ' + self.filename)
            else:
                self.save()
        except Exception:
            # Same fallback as the legacy app
            log.exception('SettingsStore - load - falling back on default values')
            self.values = new_program_settings()

    def save(self):
        if not self.persist:
            return
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            temp = self.filename + '.tmp'
            with open(temp, 'w', encoding='utf-8') as fp:
                json.dump(get_fields_dict_trunc(self.values), fp, indent=4)
            os.replace(temp, self.filename)
        except OSError as exc:
            raise ServiceError(FILE_ERROR, 'Program settings could not be saved: %s' % exc) from None

    def _load_recent(self):
        try:
            with open(self.recent_filename, 'r', encoding='utf-8') as fp:
                stored = json.load(fp)
            self.recent_files = [p for p in stored if isinstance(p, str)][:MAX_RECENT_FILES]
        except FileNotFoundError:
            self.recent_files = []
        except (OSError, ValueError, TypeError):
            log.warning('SettingsStore - _load_recent - recent files list unreadable, starting empty')
            self.recent_files = []

    def add_recent(self, path):
        """Put ``path`` first in the recent projects list (A04); never fails the caller"""
        path = os.path.abspath(path)
        self.recent_files = [path] + [p for p in self.recent_files if p != path][:MAX_RECENT_FILES - 1]
        self._save_recent()

    def remove_recent(self, path):
        self.recent_files = [p for p in self.recent_files if p != path]
        self._save_recent()

    def _save_recent(self):
        if not self.persist:
            return
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            temp = self.recent_filename + '.tmp'
            with open(temp, 'w', encoding='utf-8') as fp:
                json.dump(self.recent_files, fp, indent=1)
            os.replace(temp, self.recent_filename)
        except OSError:
            log.warning('SettingsStore - _save_recent - recent files list not saved', exc_info=True)

    @staticmethod
    def _view_value(value):
        """A view state value (a size or ``[width, height]``), or None"""
        def size(item):
            return (isinstance(item, (int, float)) and not isinstance(item, bool)
                    and 0 <= item <= MAX_VIEW_SIZE)
        if size(value):
            return value
        if isinstance(value, list) and len(value) == 2 and all(size(item) for item in value):
            return list(value)
        return None

    def _load_view(self):
        try:
            with open(self.view_filename, 'r', encoding='utf-8') as fp:
                stored = json.load(fp)
            self.view = {key: value for key, value in
                         ((key, self._view_value(value)) for key, value in stored.items()
                          if isinstance(key, str) and VIEW_KEY.match(key))
                         if value is not None}
            self.view = dict(list(self.view.items())[:MAX_VIEW_KEYS])
        except FileNotFoundError:
            self.view = {}
        except (OSError, ValueError, TypeError, AttributeError):
            log.warning('SettingsStore - _load_view - view state unreadable, using defaults')
            self.view = {}

    def update_view(self, values):
        """Merge window view state (``{key: size or [width, height]}``; None
        removes a key) and save it"""
        if not isinstance(values, dict) or not values:
            raise invalid('Expected an object of view values', field='values')
        view = dict(self.view)
        for key, value in values.items():
            if not isinstance(key, str) or not VIEW_KEY.match(key):
                raise invalid('Invalid view key %r' % key, field='values')
            if value is None:
                view.pop(key, None)
                continue
            checked = self._view_value(value)
            if checked is None:
                raise invalid('View value of %r must be a size or [width, height] from 0 to %d'
                              % (key, MAX_VIEW_SIZE), field='values.' + key)
            view[key] = checked
        if len(view) > MAX_VIEW_KEYS:
            raise invalid('At most %d view values' % MAX_VIEW_KEYS, field='values')
        self.view = view
        if not self.persist:
            return
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            temp = self.view_filename + '.tmp'
            with open(temp, 'w', encoding='utf-8') as fp:
                json.dump(self.view, fp, indent=1)
            os.replace(temp, self.view_filename)
        except OSError:
            log.warning('SettingsStore - update_view - view state not saved', exc_info=True)

    def update(self, values):
        """Validate ``{page: {code: value}}`` completely, then apply and save"""
        if not isinstance(values, dict) or not values:
            raise invalid('Expected an object of setting pages', field='values')
        updated = copy.deepcopy(self.values)
        for page, page_values in values.items():
            if page not in updated or not isinstance(page_values, dict):
                raise invalid('Unknown settings page %r' % page, field='values')
            for code, value in page_values.items():
                updated[page][code]['value'] = validate_field_value(updated[page], code, value,
                                                                    field_name='values.' + page)
        for page in updated:
            for code in updated[page]:
                self.values[page][code]['value'] = updated[page][code]['value']
        self.save()
        self.check_fonts()


@runtime_method('settings.get')
def get(ctx):
    """Program settings pages with field schemas and values"""
    store = ctx.runtime.settings
    defaults = new_program_settings()
    return {'pages': {page: {'fields': fields_schema(fields), 'values': field_values(fields),
                             'defaults': field_values(defaults.get(page, {}))}
                      for page, fields in store.values.items()},
            'library_dir': store.library_dir,
            'font_warnings': list(store.font_warnings),
            # Font chooser (A11): installed families with the bundled ones
            'font_families': fonts.system_font_families(),
            'bundled_fonts': fonts.bundled_families(),
            'drawing_font': {'family': store.effective_fonts['drawing_font'][0],
                             'size': store.effective_fonts['drawing_font'][1]},
            # Graph views and their PDF export (size in points; None: default size)
            'graph_font': {'family': store.effective_fonts['graph_font'][0],
                           'size': store.effective_fonts['graph_font'][1]},
            # Empty family: the system font; size in points (None: default size)
            'interface_font': {'family': store.effective_fonts['interface_font'][0],
                               'size': store.effective_fonts['interface_font'][1]},
            # Desktop interface font used while interface_font is empty
            # (Windows only; the shell reads it on Linux): family and CSS size
            'desktop_font': desktop_font(),
            # Window view state: panel widths and dialog sizes (settings.set_view)
            'view': dict(store.view)}


@runtime_method('settings.set')
def set_settings(ctx, values):
    """Change program settings (``{page: {code: value}}``; not undoable, like the legacy dialog)"""
    ctx.runtime.settings.update(values)
    return get(ctx)


@runtime_method('settings.set_view')
def set_view(ctx, values):
    """Save window view state such as panel widths and dialog sizes
    (``{key: size or [width, height]}`` in pixels; null removes a key)"""
    ctx.runtime.settings.update_view(values)
    return {'view': dict(ctx.runtime.settings.view)}


@runtime_method('recent.list')
def recent_list(ctx):
    """Recently opened or saved projects, newest first (``exists`` is false for moved or deleted files)"""
    return [{'path': path, 'name': os.path.basename(path), 'exists': os.path.isfile(path)}
            for path in ctx.runtime.settings.recent_files]


@runtime_method('recent.remove')
def recent_remove(ctx, path):
    """Remove a project from the recent projects list"""
    if not isinstance(path, str):
        raise invalid('Expected a path', field='path')
    ctx.runtime.settings.remove_recent(path)
    return recent_list(ctx)
