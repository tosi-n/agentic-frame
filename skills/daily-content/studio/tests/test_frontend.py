"""Static checks for the dependency-free frontend: DOM hooks, CSP compatibility and safe rendering."""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / 'static'
HTML = (STATIC / 'index.html').read_text()
JS = (STATIC / 'app.js').read_text()
CSS = (STATIC / 'style.css').read_text()


def declared_ids():
    return set(re.findall(r'\bid="([\w-]+)"', HTML + JS)) | set(re.findall(r"\.id\s*=\s*'([\w-]+)'", JS))


class FrontendContractTests(unittest.TestCase):
    def test_every_queried_id_exists(self):
        queried = set(re.findall(r"\$\('#([\w-]+)'\)", JS)) | set(re.findall(r"getElementById\('([\w-]+)'\)", JS))
        dynamic = {q for q in re.findall(r"\$\('#'\s*\+", JS)}
        self.assertTrue(queried, 'expected id queries in app.js')
        missing = sorted(queried - declared_ids())
        self.assertEqual(missing, [], f'app.js queries ids that no markup declares: {missing}')
        self.assertIsNotNone(dynamic)

    def test_data_view_targets_exist(self):
        views = set(re.findall(r'data-view="([\w-]+)"', HTML + JS))
        self.assertTrue({'brief', 'search', 'library', 'production'} <= views)
        for view in views:
            self.assertIn(f'id="{view}-view"', HTML)

    def test_filter_controls_are_inside_the_filters_container(self):
        # Reset, shelf changes and re-render select every control under .filters.
        start = HTML.index('class="filters')
        block = HTML[start:HTML.index('</section>', start)]
        for fid in ('query', 'platform', 'category', 'industry', 'segment', 'format', 'publisher', 'distribution',
                    'advertiser', 'country', 'ad-status', 'freshness', 'account-size', 'sort'):
            self.assertIn(f'id="{fid}"', block, fid)

    def test_csp_compatible_markup(self):
        for name, text in (('index.html', HTML), ('app.js', JS)):
            self.assertNotRegex(text, r'\sstyle="', f'{name}: inline style attributes are blocked by CSP')
            self.assertNotIn("setAttribute('style'", text, name)
            self.assertNotRegex(text, r'<[^>]+\son[a-z]+="', f'{name}: inline event handlers are blocked by CSP')
        self.assertIsNone(re.search(r'<script(?![^>]*\bsrc=)[^>]*>', HTML), 'inline scripts are blocked by CSP')
        self.assertNotRegex(CSS, r'@import|url\(\s*["\']?https?:', 'external CSS/fonts are blocked by CSP')
        self.assertNotRegex(HTML, r'<link[^>]+href="https?:', 'external stylesheets are blocked by CSP')

    def test_untrusted_values_use_escaping_or_text_nodes(self):
        # Interpolated reference/brief fields in HTML templates must be escaped.
        html_lines = [line for line in JS.splitlines() if '<' in line and '`' in line]
        risky = [m for line in html_lines for m in re.findall(
            r'\$\{(?:p|a|j|g|e|r|b|t|job|ad|post)\.(?:title|creator|text|fit|pattern|summary|url|label|caption)\}', line)]
        self.assertEqual(risky, [], f'unescaped interpolation: {risky}')
        self.assertNotIn('eval(', JS)
        self.assertNotIn('new Function', JS)


if __name__ == '__main__':
    unittest.main()
