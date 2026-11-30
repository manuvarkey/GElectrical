# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""HTML to PDF adapter for the project report (ADR 0016).

Two back ends render the same report files:

* the WeasyPrint **Python package** (development environments on every
  platform, Linux, Flatpak and macOS builds) with the restricted URL
  fetcher of defect D10; this is the behaviour before M5, unchanged;
* the official WeasyPrint **executable** (Windows packaged builds, where
  the sidecar does not bundle WeasyPrint's native libraries). It is used
  when the environment variable ``GELECTRICAL_WEASYPRINT`` names it (the
  Tauri shell sets it from its resources) or after
  :func:`set_weasyprint_executable`.

Both receive the report HTML file, the stylesheet and the report folder as
base URL. No GUI imports.
"""

import logging
import os
import subprocess

log = logging.getLogger(__name__)

ENV_EXECUTABLE = 'GELECTRICAL_WEASYPRINT'
EXECUTABLE_TIMEOUT = 300  # seconds

_executable = None


class PdfRenderError(RuntimeError):
    """The report PDF could not be rendered"""


def set_weasyprint_executable(path):
    """Use the WeasyPrint executable at ``path`` (``None``: environment or
    Python package)"""
    global _executable
    _executable = path


def weasyprint_executable():
    """Path of the WeasyPrint executable in use, or ``None`` for the Python
    package"""
    path = _executable or os.environ.get(ENV_EXECUTABLE) or None
    if path and not os.path.isfile(path):
        raise PdfRenderError('WeasyPrint executable not found: ' + path)
    return path


def executable_command(executable, html_file, css_file, pdf_file, base_url):
    """Command line of the WeasyPrint executable (``weasyprint [options]
    input output``)"""
    return [executable, '--encoding', 'utf-8', '--base-url', base_url,
            '--stylesheet', css_file, html_file, pdf_file]


def render_report_pdf(html_out, css_out, folder, html_file, css_file, pdf_file, url_fetcher_factory=None):
    """Render ``html_out`` (already written to ``html_file``) with the
    stylesheet ``css_out`` (written to ``css_file``) into ``pdf_file``.

    ``url_fetcher_factory(allowed_files)`` builds the restricted fetcher of
    the Python back end (D10)."""
    executable = weasyprint_executable()
    if executable:
        return _render_with_executable(executable, html_file, css_file, pdf_file, folder)
    return _render_with_package(html_out, css_out, folder, css_file, pdf_file, url_fetcher_factory)


def _render_with_package(html_out, css_out, folder, css_file, pdf_file, url_fetcher_factory):
    import io
    from weasyprint import HTML
    css_obj = io.BytesIO(bytes(css_out, 'utf-8'))
    from gelectrical.core.fonts import bundled_font_files
    url_fetcher = url_fetcher_factory([css_file] + bundled_font_files()) if url_fetcher_factory else None
    kwargs = {'url_fetcher': url_fetcher} if url_fetcher else {}
    HTML(string=html_out, base_url=folder, **kwargs).write_pdf(pdf_file, stylesheets=[css_obj])
    return 'package'


def _render_with_executable(executable, html_file, css_file, pdf_file, folder):
    command = executable_command(executable, html_file, css_file, pdf_file, folder)
    log.info('render_report_pdf - running WeasyPrint executable - %s', executable)
    kwargs = {}
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        completed = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=EXECUTABLE_TIMEOUT, check=False, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise PdfRenderError('WeasyPrint did not finish within %d s' % EXECUTABLE_TIMEOUT) from exc
    except OSError as exc:
        raise PdfRenderError('WeasyPrint could not be started: %s' % exc) from exc
    stderr = completed.stderr.decode('utf-8', 'replace').strip()
    if stderr:
        log.warning('render_report_pdf - WeasyPrint messages - %s', stderr[-4000:])
    if completed.returncode != 0 or not os.path.isfile(pdf_file):
        raise PdfRenderError('WeasyPrint failed (exit code %s): %s' % (completed.returncode, stderr[-500:]))
    return 'executable'
