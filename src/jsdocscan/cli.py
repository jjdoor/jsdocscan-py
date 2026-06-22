"""CLI entry point for jsdocscan."""

import argparse
import json
import os
import sys

from .core import scan_content, summarize, DEFAULT_EXTENSIONS, SKIP_DIRS

VERSION = '0.1.0'

RED    = '\x1b[31m'
YELLOW = '\x1b[33m'
GREEN  = '\x1b[32m'
DIM    = '\x1b[2m'
RESET  = '\x1b[0m'


def colorize(s: str, c: str) -> str:
    if sys.stdout.isatty():
        return c + s + RESET
    return s


def collect_files(target: str, extensions: set, results: list):
    if not os.path.exists(target):
        return
    if os.path.isfile(target):
        if os.path.splitext(target)[1] in extensions:
            results.append(target)
        return
    if not os.path.isdir(target):
        return
    try:
        entries = sorted(os.listdir(target))
    except PermissionError:
        return
    for e in entries:
        if e in SKIP_DIRS:
            continue
        collect_files(os.path.join(target, e), extensions, results)


def main():
    parser = argparse.ArgumentParser(
        prog='jsdocscan',
        description='Find exported functions/classes missing JSDoc',
        add_help=True,
    )
    parser.add_argument('paths', nargs='*', default=['.'],
                        help='Files or directories to scan (default: .)')
    parser.add_argument('--ext', default=None,
                        help='Comma-separated extensions, e.g. --ext .js,.ts')
    parser.add_argument('--no-params', action='store_true', dest='no_params',
                        help='Skip undocumented-parameter checks')
    parser.add_argument('--json', action='store_true', dest='json_out',
                        help='Output JSON (no color)')
    parser.add_argument('--quiet', '-q', action='store_true',
                        help='Only print summary line')
    parser.add_argument('--version', '-v', action='version', version=VERSION)

    args = parser.parse_args()

    if args.ext:
        extensions = set(e.strip() if e.strip().startswith('.') else '.' + e.strip()
                         for e in args.ext.split(','))
    else:
        extensions = DEFAULT_EXTENSIONS

    files = []
    for p in args.paths:
        collect_files(p, extensions, files)

    if not files:
        if not args.json_out:
            print(colorize('No files found.', DIM))
        sys.exit(0)

    file_results = []
    for f in files:
        try:
            with open(f, 'r', encoding='utf-8', errors='replace') as fh:
                content = fh.read()
        except OSError:
            continue
        findings = scan_content(content, no_params=args.no_params)
        file_results.append({'file': f, 'findings': findings})

    if args.json_out:
        print(json.dumps(file_results, indent=2))
        ok = summarize(file_results)['ok']
        sys.exit(0 if ok else 1)

    if not args.quiet:
        for item in file_results:
            for finding in item['findings']:
                rel = os.path.relpath(item['file'])
                name = finding['name']
                line = finding['line']
                if finding['issue'] == 'missing-jsdoc':
                    print(
                        f"{colorize('✗', RED)} {colorize(rel, DIM)}:{line} "
                        f"{colorize(name, RED)}  {colorize('missing JSDoc', RED)}"
                    )
                else:
                    missing = ', '.join(finding['missingParams'])
                    print(
                        f"{colorize('!', YELLOW)} {colorize(rel, DIM)}:{line} "
                        f"{colorize(name, YELLOW)}  "
                        f"{colorize('undocumented params:', YELLOW)} {missing}"
                    )

    summary = summarize(file_results)
    ok = summary['ok']
    error_count = summary['errorCount']
    warn_count = summary['warnCount']
    file_count = summary['fileCount']
    file_with_issues = summary['fileWithIssues']

    sys.stdout.flush()
    if ok:
        files_word = 'file' if file_count == 1 else 'files'
        print(colorize(f"jsdocscan: {file_count} {files_word} scanned — all clean", GREEN))
    else:
        parts = []
        if error_count:
            errs = 'error' if error_count == 1 else 'errors'
            parts.append(colorize(f"{error_count} {errs}", RED))
        if warn_count:
            warns = 'warning' if warn_count == 1 else 'warnings'
            parts.append(colorize(f"{warn_count} {warns}", YELLOW))
        files_word = 'file' if file_count == 1 else 'files'
        print(f"jsdocscan: {colorize(f'{file_with_issues}/{file_count}', YELLOW)} "
              f"{files_word} with issues — {', '.join(parts)}")

    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
