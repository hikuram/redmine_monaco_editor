"""Integration smoke test for the BUILT Monaco bundle and real plugin JS.

Run npm install && npm run build first, then:
    python test/esm_smoke.py
Requires Python Playwright + Chromium (CHROMIUM_PATH optionally overrides).
Serves local assets over HTTP and uses a minimal simulated Redmine form.
Not a real Redmine server, nor a Windows IME test.
"""
import argparse
import html
import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / 'package.json').read_text())['dependencies']['monaco-editor']
BUNDLE = ROOT / 'public_dist' / 'monaco' / VERSION
PAGE = '''<!doctype html><html lang="ja"><head><meta charset="utf-8">
<link rel="stylesheet" href="/plugin/stylesheets/monaco_editor.css">
<link rel="stylesheet" href="/monaco_assets/textgrid/styles/textgrid.css">
<script>window.MONACO_EDITOR_PREFS = {enabled: true, theme: 'github-light', font_size: 14};</script>
<script src="/plugin/javascripts/monaco_editor.js" defer></script></head>
<body><main style="margin: 20px"><form><a class="tab-preview" data-url="/preview">Preview</a>
<textarea class="wiki-edit" id="issue_description" name="issue[description]" data-list-autofill-text-formatting-param="markdown"># Heading

本文

| A | B |
| --- | --- |
| 1 | 2 |</textarea>
</form></main></body></html>'''

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def send_body(self, text, mime='text/html', status=200):
        body = text.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/':
            self.send_body(PAGE)
        elif path == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
        else:
            super().do_GET()
    def do_POST(self):
        if urlparse(self.path).path != '/preview':
            self.send_body('not found', status=404)
            return
        raw = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
        self.send_body('<p id="preview-result">' + html.escape(parse_qs(raw).get('text', [''])[0]) + '</p>')
    def translate_path(self, path):
        path = urlparse(path).path
        for prefix, directory in [('/monaco_assets/', ROOT / 'public_dist'), ('/plugin/', ROOT / 'assets')]:
            if path.startswith(prefix):
                target = (directory / path[len(prefix):]).resolve()
                if target.is_relative_to(directory.resolve()):
                    return str(target)
        return str(ROOT / '__not_found__')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true', help='open the local harness manually (Ctrl+C to stop)')
    args = parser.parse_args()
    if not all((BUNDLE / name).is_file() for name in ['monaco.js', 'monaco.css', 'build-info.json']):
        raise SystemExit('Missing built bundle. Run npm install and npm run build first.')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    url = f'http://127.0.0.1:{server.server_port}/'
    if args.serve:
        print(url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, **({'executable_path': os.environ['CHROMIUM_PATH']} if os.getenv('CHROMIUM_PATH') else {}))
            page = browser.new_page(viewport={'width': 1366, 'height': 900})
            errors, failed, worker_urls, foreign = [], [], [], []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('response', lambda r: failed.append(f'{r.status} {r.url}') if r.status >= 400 else None)
            page.on('requestfailed', lambda r: failed.append(f'{r.failure} {r.url}'))
            page.on('worker', lambda worker: worker_urls.append(worker.url))
            def check_origin(route):
                if route.request.url.startswith(url):
                    route.continue_()
                else:
                    foreign.append(route.request.url)
                    route.abort()
            page.route('**/*', check_origin)
            page.goto(url)
            page.wait_for_selector('#issue_description.monaco-replaced', state='attached', timeout=30000)
            page.wait_for_function('window.monaco && monaco.editor.getEditors().length === 1')
            page.evaluate('window.ed = monaco.editor.getEditors()[0]')
            assert page.evaluate('ed.getModel().getLanguageId()') == 'markdown'
            assert page.evaluate('monaco.languages.getLanguages().some(l => l.id === "bash")')
            assert page.evaluate('monaco.languages.getLanguages().some(l => l.id === "textile")')
            print('PASS: load, Markdown/Textile registrations and fence alias')
            page.evaluate('ed.setValue("first\\nsecond"); ed.focus(); ed.setPosition({lineNumber:2,column:7});')
            page.wait_for_function('document.querySelector("#issue_description").value === "first\\nsecond"')
            page.keyboard.type('!')
            page.wait_for_function('document.querySelector("#issue_description").value.endsWith("second!")')
            page.keyboard.press('Control+z')
            page.wait_for_function('document.querySelector("#issue_description").value.endsWith("second")')
            page.keyboard.press('Control+y')
            if not page.evaluate('ed.getValue().endsWith("second!")'):
                page.keyboard.press('Control+Shift+z')
            page.wait_for_function('document.querySelector("#issue_description").value.endsWith("second!")')
            page.keyboard.press('Control+h')
            page.wait_for_selector('.find-widget', state='visible')
            page.keyboard.press('Escape')
            print('PASS: input, synchronization, undo/redo, replace widget')
            page.evaluate('ed.setValue(""); ed.focus()')
            page.evaluate('''() => {
                const data = new DataTransfer(); data.setData('text/plain', 'A\\tB\\n1\\t2');
                const event = new ClipboardEvent('paste', {clipboardData:data,bubbles:true,cancelable:true});
                (document.activeElement || ed.getDomNode()).dispatchEvent(event);
                if (!event.defaultPrevented) throw new Error('TSV not handled');
            }''')
            page.wait_for_function('document.querySelector("#issue_description").value.includes("| A | B |")')
            page.wait_for_selector('.mte-tb-glyph', state='visible', timeout=10000)
            print('PASS: TSV conversion and table glyph')
            # Use the actual glyph to load TextGrid; no network service needed.
            page.locator('.mte-tb-glyph').first.click()
            page.wait_for_function('performance.getEntriesByType("resource").some(r => r.name.endsWith("/textgrid/src/index.js"))')
            print('PASS: TextGrid ESM loading')
            page.evaluate('''() => { const t=document.createElement('textarea'); t.className='wiki-edit'; t.id='content_text'; t.value='h2. Textile'; t.setAttribute('data-list-autofill-text-formatting-param','textile'); document.querySelector('form').appendChild(t); }''')
            page.wait_for_selector('#content_text.monaco-replaced', state='attached')
            assert page.evaluate('monaco.editor.getEditors().some(e => e.getModel()?.getLanguageId() === "textile")')
            print('PASS: Ajax-style new Textile textarea')
            # Exercise the worker that supports model operations. It is not
            # enough to verify that the constructor of the main editor works.
            page.evaluate('''async () => {
                const model = monaco.editor.createModel('{"x":1}', 'json');
                try { const getWorker = await monaco.json.getWorker(); const client = await getWorker(model.uri); await client.doValidation(model.uri.toString()); }
                finally { model.dispose(); }
            }''')
            assert worker_urls, 'No Web Worker was created'
            assert all(w.startswith(url) or w.startswith('blob:' + url.rstrip('/')) for w in worker_urls), worker_urls
            print('PASS: JSON Web Worker')
            assert not foreign, foreign
            assert not failed, failed
            assert not errors, errors
            print('Smoke checks passed; actual Redmine and Windows IME still require manual testing.')
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

if __name__ == '__main__':
    main()
