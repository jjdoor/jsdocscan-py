"""Tests mirroring the Node.js test suite."""

import pytest
from jsdocscan.core import parse_params, parse_jsdoc_params, find_preceding_jsdoc, scan_content, summarize


# ── parse_params ──────────────────────────────────────────────────────────────

class TestParseParams:
    def test_empty(self):
        assert parse_params('') == {'names': [], 'hasComplex': False}
        assert parse_params('  ') == {'names': [], 'hasComplex': False}

    def test_simple_params(self):
        assert parse_params('a, b, c') == {'names': ['a', 'b', 'c'], 'hasComplex': False}

    def test_strips_default_values(self):
        assert parse_params('a = 1, b = "x"') == {'names': ['a', 'b'], 'hasComplex': False}

    def test_strips_rest_prefix(self):
        assert parse_params('a, ...rest') == {'names': ['a', 'rest'], 'hasComplex': False}

    def test_strips_ts_type_annotation(self):
        assert parse_params('a: string, b: number') == {'names': ['a', 'b'], 'hasComplex': False}

    def test_destructured_object_has_complex(self):
        r = parse_params('{a, b}, c')
        assert r['hasComplex'] is True
        assert r['names'] == ['c']

    def test_destructured_array_has_complex(self):
        r = parse_params('[x, y]')
        assert r['hasComplex'] is True

    def test_generic_type_param_skipped_gracefully(self):
        r = parse_params('fn: (x: string) => void, b')
        assert 'b' in r['names']


# ── parse_jsdoc_params ────────────────────────────────────────────────────────

class TestParseJsdocParams:
    def test_extracts_bare_param_names(self):
        block = '/**\n * @param a The first\n * @param b The second\n */'
        assert parse_jsdoc_params(block) == ['a', 'b']

    def test_extracts_typed_param_names(self):
        block = '/**\n * @param {string} name\n * @param {number} count\n */'
        assert parse_jsdoc_params(block) == ['name', 'count']

    def test_returns_empty_for_no_param(self):
        assert parse_jsdoc_params('/** Just a description */') == []

    def test_ignores_non_standard_tags(self):
        assert parse_jsdoc_params('/** @paramset foo */') == []


# ── find_preceding_jsdoc ──────────────────────────────────────────────────────

class TestFindPrecedingJsdoc:
    def test_finds_jsdoc_immediately_before(self):
        lines = ['/**', ' * foo', ' */', 'export function foo() {}']
        result = find_preceding_jsdoc(lines, 3)
        assert result is not None
        assert 'foo' in result

    def test_finds_jsdoc_with_blank_line(self):
        lines = ['/**', ' */', '', 'export function foo() {}']
        assert find_preceding_jsdoc(lines, 3) is not None

    def test_returns_none_when_no_jsdoc(self):
        lines = ['// just a comment', 'export function foo() {}']
        assert find_preceding_jsdoc(lines, 1) is None

    def test_returns_none_when_only_code_precedes(self):
        lines = ['const x = 1;', 'export function foo() {}']
        assert find_preceding_jsdoc(lines, 1) is None

    def test_returns_none_at_line_0(self):
        assert find_preceding_jsdoc(['export function foo() {}'], 0) is None


# ── scan_content ──────────────────────────────────────────────────────────────

def mk_jsdoc(*params):
    param_lines = '\n'.join(f' * @param {p} desc' for p in params)
    return f'/**\n{param_lines}\n */'


class TestScanContent:
    def test_clean_file(self):
        content = f'{mk_jsdoc("a", "b")}\nexport function foo(a, b) {{}}'
        assert scan_content(content) == []

    def test_missing_jsdoc(self):
        content = 'export function foo(a) {}'
        r = scan_content(content)
        assert len(r) == 1
        assert r[0]['issue'] == 'missing-jsdoc'
        assert r[0]['name'] == 'foo'
        assert r[0]['line'] == 1

    def test_undocumented_param(self):
        content = '/** @param a desc */\nexport function foo(a, b) {}'
        r = scan_content(content)
        assert len(r) == 1
        assert r[0]['issue'] == 'undocumented-params'
        assert r[0]['missingParams'] == ['b']

    def test_all_params_documented(self):
        content = '/** @param a desc\n * @param b desc */\nexport function foo(a, b) {}'
        assert scan_content(content) == []

    def test_export_const_arrow(self):
        content = 'export const bar = (x, y) => x + y;'
        r = scan_content(content)
        assert r[0]['issue'] == 'missing-jsdoc'
        assert r[0]['name'] == 'bar'

    def test_export_const_function_expr(self):
        content = 'export const baz = function(x) { return x; };'
        r = scan_content(content)
        assert r[0]['issue'] == 'missing-jsdoc'
        assert r[0]['name'] == 'baz'

    def test_export_class_missing_jsdoc(self):
        content = 'export class MyClass {}'
        r = scan_content(content)
        assert r[0]['issue'] == 'missing-jsdoc'
        assert r[0]['kind'] == 'class'

    def test_export_class_with_jsdoc(self):
        content = '/** My class */\nexport class MyClass {}'
        assert scan_content(content) == []

    def test_async_function(self):
        content = 'export async function fetchData(url, opts) {}'
        r = scan_content(content)
        assert r[0]['issue'] == 'missing-jsdoc'
        assert r[0]['name'] == 'fetchData'

    def test_no_params_skips_param_checks(self):
        content = '/** @param a */\nexport function foo(a, b) {}'
        r = scan_content(content, no_params=True)
        assert r == []

    def test_zero_param_function_with_jsdoc(self):
        content = '/** Gets time */\nexport function now() { return Date.now(); }'
        assert scan_content(content) == []

    def test_complex_destructured_params_skipped(self):
        content = '/** @param opts */\nexport function foo({ a, b }) {}'
        assert scan_content(content) == []

    def test_rest_param_extracted(self):
        content = '/** @param a */\nexport function foo(a, ...args) {}'
        r = scan_content(content)
        assert len(r) == 1
        assert r[0]['missingParams'] == ['args']

    def test_default_values_stripped(self):
        content = '/** @param a */\nexport function foo(a, b = 10) {}'
        r = scan_content(content)
        assert r[0]['missingParams'] == ['b']

    def test_non_export_function_ignored(self):
        content = 'function internal(x) {}\nexport function pub(x) {}'
        r = scan_content(content)
        assert len(r) == 1
        assert r[0]['name'] == 'pub'

    def test_multiple_exports(self):
        content = '\n'.join([
            '/** @param a */',
            'export function foo(a) {}',
            'export function bar(b) {}',
            '/** @param x */',
            'export const baz = (x) => x;',
        ])
        r = scan_content(content)
        assert len(r) == 1
        assert r[0]['name'] == 'bar'

    def test_ts_type_annotation_on_param(self):
        content = '/** @param name @param count */\nexport function greet(name: string, count: number) {}'
        assert scan_content(content) == []


# ── summarize ─────────────────────────────────────────────────────────────────

class TestSummarize:
    def test_no_findings(self):
        r = summarize([{'findings': []}, {'findings': []}])
        assert r['ok'] is True
        assert r['errorCount'] == 0
        assert r['warnCount'] == 0

    def test_missing_jsdoc(self):
        r = summarize([{'findings': [{'issue': 'missing-jsdoc'}]}])
        assert r['ok'] is False
        assert r['errorCount'] == 1
        assert r['warnCount'] == 0

    def test_undocumented_params(self):
        r = summarize([{'findings': [{'issue': 'undocumented-params', 'missingParams': ['b']}]}])
        assert r['ok'] is False
        assert r['warnCount'] == 1
        assert r['errorCount'] == 0

    def test_file_with_issues_count(self):
        r = summarize([
            {'findings': [{'issue': 'missing-jsdoc'}]},
            {'findings': []},
        ])
        assert r['fileWithIssues'] == 1
        assert r['fileCount'] == 2
