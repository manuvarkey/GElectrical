"""Report PDF adapter (M5, ADR 0016): executable back end selection and
command line. The WeasyPrint executable is replaced by a small Python
script, so these tests need neither WeasyPrint nor Windows."""

import os
import sys

import pytest

from gelectrical.reports import pdf


@pytest.fixture(autouse=True)
def reset_executable(monkeypatch):
    monkeypatch.delenv(pdf.ENV_EXECUTABLE, raising=False)
    pdf.set_weasyprint_executable(None)
    yield
    pdf.set_weasyprint_executable(None)


def fake_executable(tmp_path, exit_code=0, write_pdf=True):
    """Executable that records its arguments and writes the output file"""
    script = tmp_path / 'fake_weasyprint.py'
    script.write_text(
        'import json, sys\n'
        'open(sys.argv[0] + ".args.json", "w").write(json.dumps(sys.argv[1:]))\n'
        'sys.stderr.write("warning from fake\\n")\n'
        + ('open(sys.argv[-1], "wb").write(b"%PDF-1.7 fake")\n' if write_pdf else '')
        + 'sys.exit(%d)\n' % exit_code, encoding='utf-8')
    if os.name == 'nt':
        launcher = tmp_path / 'fake_weasyprint.bat'
        launcher.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script), encoding='utf-8')
    else:
        launcher = tmp_path / 'fake_weasyprint'
        launcher.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script), encoding='utf-8')
        launcher.chmod(0o755)
    return str(launcher), str(script) + '.args.json'


def report_files(tmp_path):
    folder = tmp_path / 'report'
    folder.mkdir()
    html_file, css_file, pdf_file = (str(folder / name) for name in ('report.html', 'report.css', 'report.pdf'))
    with open(html_file, 'w', encoding='utf-8') as fp:
        fp.write('<html><body>Report</body></html>')
    with open(css_file, 'w', encoding='utf-8') as fp:
        fp.write('body {}')
    return str(folder), html_file, css_file, pdf_file


def test_python_package_is_the_default():
    assert pdf.weasyprint_executable() is None


def test_environment_selects_the_executable(tmp_path, monkeypatch):
    executable, _ = fake_executable(tmp_path)
    monkeypatch.setenv(pdf.ENV_EXECUTABLE, executable)
    assert pdf.weasyprint_executable() == executable


def test_missing_executable_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv(pdf.ENV_EXECUTABLE, str(tmp_path / 'missing.exe'))
    with pytest.raises(pdf.PdfRenderError, match='not found'):
        pdf.weasyprint_executable()


def test_command_line():
    assert pdf.executable_command('wp', 'in.html', 'r.css', 'out.pdf', '/base') == [
        'wp', '--encoding', 'utf-8', '--base-url', '/base', '--stylesheet', 'r.css', 'in.html', 'out.pdf']


def test_executable_renders_the_report_files(tmp_path):
    executable, args_file = fake_executable(tmp_path)
    pdf.set_weasyprint_executable(executable)
    folder, html_file, css_file, pdf_file = report_files(tmp_path)
    used = pdf.render_report_pdf('<html/>', 'body {}', folder, html_file, css_file, pdf_file)
    assert used == 'executable'
    with open(pdf_file, 'rb') as fp:
        assert fp.read().startswith(b'%PDF')
    import json
    with open(args_file, encoding='utf-8') as fp:
        assert json.load(fp) == ['--encoding', 'utf-8', '--base-url', folder, '--stylesheet', css_file,
                                 html_file, pdf_file]


def test_executable_failure_raises(tmp_path):
    executable, _ = fake_executable(tmp_path, exit_code=2, write_pdf=False)
    pdf.set_weasyprint_executable(executable)
    folder, html_file, css_file, pdf_file = report_files(tmp_path)
    with pytest.raises(pdf.PdfRenderError, match='exit code 2'):
        pdf.render_report_pdf('<html/>', 'body {}', folder, html_file, css_file, pdf_file)
