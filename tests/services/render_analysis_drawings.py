"""Render the sheets of the analysed copy of a project (helper of
``test_analysis_reports.py``, run in a subprocess).

The services open the project and run the analysis in the baseline
file-settings mode; the drawings of the analysed copy (the project the
drawing PDF is exported from) are rasterized like the regression baseline
(``capture.render_drawings``). The process isolates its environment like the
baseline capture first (per-user directories, locale), so that the user's
fontconfig settings do not change the text raster.

Usage: python render_analysis_drawings.py <project.gepro> <output folder>
Prints a JSON object: job status, completed flag, the files written and the
resolved drawing fonts.
"""

import json
import os
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'baseline'), ROOT]

import headless  # noqa: E402

FILE_MODE = {'diagnostics': True, 'powerflow': True, 'sc_sym': True, 'sc_gf': True}


def main(path, out):
    scratch = headless.isolate_environment()
    os.environ['GELECTRICAL_USER_DATA_DIR'] = tempfile.mkdtemp(dir=scratch)
    import canonical
    import capture
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    runtime = Runtime(emit=lambda event: None,
                      settings=SettingsStore(os.environ['GELECTRICAL_USER_DATA_DIR'], persist=False))
    try:
        runtime.call('project.open', {'path': path})
        job = runtime.call('analysis.start', {'settings': FILE_MODE})['job']
        while True:
            info = runtime.call('analysis.job', {'job': job})
            if info['status'] not in ('queued', 'running'):
                break
            time.sleep(0.05)
        result = {'status': info['status'], 'completed': False, 'files': [],
                  'fonts': canonical.canon(capture.font_fingerprint(headless.import_legacy()[1]))}
        if info['status'] == 'finished' and runtime.call('analysis.status')['results']['completed']:
            def read():
                project = runtime.get_session().analysis.project
                session = types.SimpleNamespace(project=project, misc=headless.import_legacy()[1])
                return capture.render_drawings(session, out)
            result['completed'] = True
            result['files'] = runtime.run_on_owner(read).result()
    finally:
        runtime.close()
    print(json.dumps(result))


if __name__ == '__main__':
    main(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]))
