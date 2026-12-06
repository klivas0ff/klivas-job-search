"""PDF из того же HTML, что и превью CV. Печатает Chrome, без лишних библиотек."""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time


_BROWSERS = (
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
)
_MAX_BYTES = 10 * 1024 * 1024


def browser():
    for path in _BROWSERS:
        if os.path.isfile(path):
            return path
    return shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')


def _stem(profile, meta):
    from . import vacancy as vac
    person = _token(profile.get('name') or 'CV')
    role = _token(vac.strip_work_mode(meta.get('role') or '') or profile.get('title') or 'QA')
    return person, role


def export_name(profile, meta, ext):
    """CV_<роль из вакансии>_<полное имя>. Компания в имя не входит."""
    person, role = _stem(profile, meta)
    return 'CV_%s_%s.%s' % (role, person, ext)


def letter_name(profile, meta, ext):
    person = _token(profile.get('name') or 'Your_Name')
    company = _token((meta or {}).get('company') or '') or 'Company'
    role = _token((meta or {}).get('role') or '') or 'Role'
    return '%s_Cover_Letter_%s_%s.%s' % (person, company, role, ext)


def write_pdf(html_text, dest):
    exe = browser()
    if not exe:
        raise RuntimeError('Не найден Chrome, чтобы собрать PDF')
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    html_file = tempfile.NamedTemporaryFile('w', suffix='.html', delete=False, encoding='utf-8')
    profile_dir = tempfile.mkdtemp(prefix='cvpdf-')
    pdf_file = os.path.join(tempfile.mkdtemp(prefix='cvpdf-out-'), 'cv.pdf')
    try:
        html_file.write(html_text)
        html_file.close()
        # headless=new на macOS не завершается. old пишет файл и остаётся висеть —
        # забираем PDF, как только он появился, и закрываем процесс.
        proc = subprocess.Popen(
            [exe, '--headless=old', '--disable-gpu', '--no-first-run',
             '--no-default-browser-check', '--disable-extensions', '--disable-crash-reporter',
             '--user-data-dir=' + profile_dir, '--no-pdf-header-footer',
             '--print-to-pdf=' + pdf_file, html_file.name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        ready = False
        deadline = time.time() + 25
        last_size = -1
        while time.time() < deadline:
            if os.path.isfile(pdf_file):
                size = os.path.getsize(pdf_file)
                if size > 800 and size == last_size:
                    ready = True
                    break
                last_size = size
            time.sleep(0.25)
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        if not ready:
            raise RuntimeError('Chrome не собрал PDF')
        shutil.copyfile(pdf_file, dest)
    finally:
        if not html_file.closed:
            html_file.close()
        if os.path.exists(html_file.name):
            os.remove(html_file.name)
        shutil.rmtree(profile_dir, ignore_errors=True)
        shutil.rmtree(os.path.dirname(pdf_file), ignore_errors=True)
    return dest


def within_limit(path, limit=_MAX_BYTES):
    return os.path.getsize(path) <= limit


def _token(value):
    parts = re.findall(r'[A-Za-z0-9]+', value or '')
    token = '_'.join(parts)
    return token[:80] or 'CV'
