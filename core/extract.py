"""Извлечение текста из файла CV так, как его увидит парсер работодателя."""
import os
import re
import subprocess
import zipfile


class ExtractError(Exception):
    pass


def from_pdf(path):
    """Пробуем по очереди: pdfminer.six -> pdftotext -> понятная ошибка."""
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        return extract_text(path), 'pdfminer.six'
    except ImportError:
        pass
    try:
        res = subprocess.run(['pdftotext', '-layout', path, '-'],
                             capture_output=True, text=True, timeout=60)
        if res.returncode == 0:
            return res.stdout, 'pdftotext'
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    raise ExtractError(
        'Не установлен парсер PDF. Запусти ./setup.sh (поставит pdfminer.six) '
        'или установи вручную: pip3 install pdfminer.six'
    )


def from_docx(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read('word/document.xml').decode('utf-8', 'replace')
    xml = re.sub(r'</w:p>', '\n', xml)
    xml = re.sub(r'<w:tab[^>]*/>', ' ', xml)
    return re.sub(r'<[^>]+>', '', xml), 'docx(zip)'


def page_count(path):
    if not path.lower().endswith('.pdf'):
        return None
    try:
        with open(path, 'rb') as fh:
            raw = fh.read()
        n = len(re.findall(rb'/Type\s*/Page[^s]', raw))
        return n or None
    except OSError:
        return None


def from_pdf_plumber(path):
    import pdfplumber  # type: ignore
    with pdfplumber.open(path) as pdf:
        return '\n'.join((pg.extract_text() or '') for pg in pdf.pages)


def extract_all(path):
    """Несколько «взглядов» на один файл: разные ATS используют разные парсеры,
    и видят они РАЗНОЕ. Нас интересует худший случай, а не удобный."""
    views = []
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        try:
            from pdfminer.high_level import extract_text  # type: ignore
            views.append({'extractor': 'pdfminer.six', 'text': extract_text(path)})
        except Exception as exc:
            views.append({'extractor': 'pdfminer.six', 'text': '', 'error': str(exc)})
        try:
            views.append({'extractor': 'pdfplumber', 'text': from_pdf_plumber(path)})
        except Exception:
            pass
        views = [v for v in views if v.get('text')]
        if not views:
            raise ExtractError('Ни один парсер PDF не смог прочитать файл. Запусти ./setup.sh')
    else:
        one = extract(path)
        views.append({'extractor': one['extractor'], 'text': one['text']})
    pages = page_count(path)
    for v in views:
        v['pages'] = pages
        v['path'] = path
    return views


def extract(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        text, how = from_pdf(path)
    elif ext == '.docx':
        text, how = from_docx(path)
    else:
        with open(path, encoding='utf-8', errors='replace') as fh:
            text, how = fh.read(), 'plain'
    return {'path': path, 'text': text, 'extractor': how, 'pages': page_count(path)}
