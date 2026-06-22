"""Pure functions — no IO/process/network."""

import re

DEFAULT_EXTENSIONS = {'.js', '.ts', '.jsx', '.tsx', '.mjs', '.cjs'}
SKIP_DIRS = {'node_modules', 'dist', 'build', '.git', '.next', 'coverage', 'vendor', '__pycache__'}


def parse_params(raw: str):
    """Parse a function param string into names + hasComplex flag."""
    if not raw or not raw.strip():
        return {'names': [], 'hasComplex': False}
    names = []
    has_complex = False
    depth = 0
    current = ''

    for ch in raw:
        if ch in '{[(<':
            depth += 1
            current += ch
        elif ch in '}])>':
            if depth > 0:
                depth -= 1
            current += ch
        elif ch == ',' and depth == 0:
            _process_part(current.strip(), names, lambda: None)
            has_complex = has_complex or _is_complex(current.strip())
            current = ''
        else:
            current += ch

    _process_part(current.strip(), names, lambda: None)
    has_complex = has_complex or _is_complex(current.strip())

    return {'names': names, 'hasComplex': has_complex}


def _is_complex(s: str) -> bool:
    return s.startswith('{') or s.startswith('[')


def _process_part(s: str, names: list, _mark_complex):
    if not s:
        return
    if s.startswith('{') or s.startswith('['):
        return
    s = re.sub(r'^\.\.\.',  '', s)          # rest param
    s = re.sub(r'\s*=[\s\S]*$', '', s)      # default value
    s = re.sub(r':.*$', '', s).strip()      # TypeScript type annotation
    if s and re.match(r'^[a-zA-Z_$][a-zA-Z0-9_$]*$', s):
        names.append(s)


def parse_jsdoc_params(block: str) -> list:
    """Extract @param names from a JSDoc block string."""
    return re.findall(r'@param(?:\s*\{[^}]*\})?\s+([a-zA-Z_$][a-zA-Z0-9_$]*)', block)


def find_preceding_jsdoc(lines: list, line_idx: int):
    """Walk backwards from line_idx-1 to find a JSDoc block, or return None."""
    j = line_idx - 1
    while j >= 0 and lines[j].strip() == '':
        j -= 1
    if j < 0:
        return None
    end_line = lines[j].strip()
    if not (end_line.endswith('*/') or end_line.endswith('* /')):
        return None
    k = j
    while k >= 0 and not lines[k].lstrip().startswith('/**'):
        k -= 1
    if k < 0:
        return None
    return '\n'.join(lines[k:j + 1])


EXPORT_PATTERNS = [
    re.compile(r'^export\s+(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(([^)]*)\)'),
    re.compile(r'^export\s+(?:const|let|var)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s+)?\(([^)]*)\)\s*=>'),
    re.compile(r'^export\s+(?:const|let|var)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s+)?function\s*\(([^)]*)\)'),
    re.compile(r'^export\s+(?:const|let|var)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s+)?function\s+[a-zA-Z_$][a-zA-Z0-9_$]*\s*\(([^)]*)\)'),
]
CLASS_PATTERN = re.compile(r'^export\s+(?:default\s+)?(?:abstract\s+)?class\s+([a-zA-Z_$][a-zA-Z0-9_$]*)')


def scan_content(content: str, no_params: bool = False) -> list:
    """Scan file content and return findings list."""
    lines = content.split('\n')
    findings = []

    for i, line in enumerate(lines):
        trimmed = line.strip()
        if not trimmed.startswith('export'):
            continue

        name = None
        raw_params = None
        kind = 'function'

        for pat in EXPORT_PATTERNS:
            m = pat.match(trimmed)
            if m:
                name = m.group(1)
                raw_params = m.group(2)
                break

        if name is None:
            cm = CLASS_PATTERN.match(trimmed)
            if cm:
                name = cm.group(1)
                kind = 'class'

        if name is None:
            continue

        jsdoc = find_preceding_jsdoc(lines, i)

        if jsdoc is None:
            findings.append({'line': i + 1, 'name': name, 'kind': kind, 'issue': 'missing-jsdoc'})
            continue

        if not no_params and raw_params is not None:
            parsed = parse_params(raw_params)
            func_params = parsed['names']
            has_complex = parsed['hasComplex']
            if not has_complex and func_params:
                jsdoc_params = parse_jsdoc_params(jsdoc)
                missing = [p for p in func_params if p not in jsdoc_params]
                if missing:
                    findings.append({
                        'line': i + 1,
                        'name': name,
                        'kind': kind,
                        'issue': 'undocumented-params',
                        'missingParams': missing,
                    })

    return findings


def summarize(file_results: list) -> dict:
    """Summarize findings across files."""
    error_count = 0
    warn_count = 0
    file_count = 0
    file_with_issues = 0
    for item in file_results:
        findings = item['findings']
        file_count += 1
        if findings:
            file_with_issues += 1
        for f in findings:
            if f['issue'] == 'missing-jsdoc':
                error_count += 1
            else:
                warn_count += 1
    return {
        'ok': error_count == 0 and warn_count == 0,
        'errorCount': error_count,
        'warnCount': warn_count,
        'fileCount': file_count,
        'fileWithIssues': file_with_issues,
    }
