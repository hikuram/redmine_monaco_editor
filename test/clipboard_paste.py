"""Regression tests for body clipboard handling (Python + Playwright).

Run: python test/clipboard_paste.py
Set CHROMIUM_PATH to use an installed Chromium instead of Playwright's browser.
Uses real browser HTML parsing and a stub editor/attachment target; no Redmine
server or external network is required.
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

SOURCE = Path(__file__).resolve().parents[1] / 'assets/javascripts/monaco_editor.js'
source = SOURCE.read_text(encoding='utf-8')
# Load the actual helpers and event handler without initializing the editor UI.
helpers = source[source.index('  function escapeMarkdownTableCell('):
                 source.index('  function setupClipboardImagePaste(')]
harness = r'''
window.runPaste = function (plain, html, fmt, withImage = false) {
  const result = {prevented: false, edits: [], images: []};
  const selection = {startLineNumber: 1, startColumn: 1, endLineNumber: 1, endColumn: 1};
  const editor = {
    getSelection: () => selection,
    executeEdits: (source, edits) => result.edits.push({source, text: edits[0].text}),
    setSelection: () => {}, focus: () => {}
  };
  const ctx = {editor, fmt};
  function focusedPasteEditor() { return ctx; }
  function hasAttachmentTarget() { return withImage; }
  function collectClipboardImages() { return withImage ? [{}] : []; }
  function processImageBatch(ctx, images, options) { result.images.push(options); }
''' + helpers + r'''
  const dt = new DataTransfer();
  dt.setData('text/plain', plain);
  if (html) dt.setData('text/html', html);
  const e = new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true});
  const listener = ev => onDocumentPaste(ev);
  document.addEventListener('paste', listener, true);
  try { document.body.dispatchEvent(e); }
  finally { document.removeEventListener('paste', listener, true); }
  result.prevented = e.defaultPrevented;
  return result;
};
'''

TSV = 'A\tB\n1\t2'
TABLE = '<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>'
MD = '| A | B |\n| --- | --- |\n| 1 | 2 |\n\n'
MIXED = 'Before\n\n' + TSV + '\n\nAfter'


def main():
    with sync_playwright() as playwright:
        args = {'headless': True}
        if os.environ.get('CHROMIUM_PATH'):
            args['executable_path'] = os.environ['CHROMIUM_PATH']
        browser = playwright.chromium.launch(**args)
        page = browser.new_page()
        page.set_content('<body></body>')
        page.evaluate(harness)
        count = 0

        def check(name, plain, html='', fmt='markdown', expected=None, with_image=False):
            nonlocal count
            result = page.evaluate('(args) => runPaste(...args)', [plain, html, fmt, with_image])
            if expected is None:
                assert not result['prevented'] and not result['edits'], (name, result)
            else:
                source, text = expected
                assert result['prevented'] and result['edits'] == [{'source': source, 'text': text}], (name, result)
            assert len(result['images']) == int(with_image), (name, result)
            count += 1
            print('PASS:', name)

        check('mixed prose and table (HTML + plain)', MIXED, '<p>Before</p>' + TABLE + '<p>After</p>')
        check('mixed prose and table (plain only)', MIXED)
        check('prose immediately before table', 'Before\n' + TSV)
        check('prose immediately after table', TSV + '\nAfter')
        check('internal blank line', 'A\tB\n\n1\t2')
        check('ragged TSV', 'A\tB\tC\n1\t2')
        check('two separate tables', TSV + '\n\n' + TSV, TABLE + TABLE)
        check('HTML outside text vetoes rectangular plain fallback', TSV, '<p>Before</p>' + TABLE)
        check('multiple HTML tables veto rectangular plain fallback', TSV, TABLE + TABLE)
        check('single HTML table', TSV, TABLE, expected=('paste-html-table', MD))
        check('single HTML table with wrapper', TSV, '<html><body><div>' + TABLE + '</div></body></html>', expected=('paste-html-table', MD))
        check('rectangular TSV', TSV, expected=('paste-tsv-table', MD))
        check('rectangular TSV with non-table HTML', TSV, '<pre>A\tB\n1\t2</pre>', expected=('paste-tsv-table', MD))
        check('outer blank lines and CRLF', '\r\nA\tB\r\n1\t2\r\n\r\n', expected=('paste-tsv-table', MD))
        check('quoted multiline cell', 'A\tB\n"1\n2"\t3', expected=('paste-tsv-table', '| A | B |\n| --- | --- |\n| 1<br>2 | 3 |\n\n'))
        check('unclosed quote', 'A\tB\n"1\t2')
        check('empty cells including explicit empty row', 'A\tB\n1\t\n\t', expected=('paste-tsv-table', '| A | B |\n| --- | --- |\n| 1 |  |\n|  |  |\n\n'))
        check('single row', 'A\tB')
        check('ordinary Markdown', MD)
        check('Markdown without final pipe', '| A | B\n| --- | ---\n| 1 | 2')
        check('ordinary text', 'Before\nAfter')
        check('Textile TSV', TSV, fmt='textile', expected=('paste-tsv-table', '|_. A |_. B |\n| 1 | 2 |\n\n'))
        check('Textile mixed prose', MIXED, fmt='textile')
        check('mixed text and image', MIXED, '<p>Before</p>' + TABLE + '<p>After</p>', expected=('paste-text-with-image', MIXED), with_image=True)
        check('HTML table and image', TSV, TABLE, expected=('paste-html-table', MD), with_image=True)
        print(f'{count} regression checks passed.')
        browser.close()


if __name__ == '__main__':
    main()
