"""Exercise the real loader logic with a mock ESM module (no network).

Only resource URLs are replaced with data URLs for this test. This does not
exercise the actual Monaco runtime or its Vite-generated workers.
Run: python test/esm_loader.py
"""
import os
from pathlib import Path
from urllib.parse import quote
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
source = (root / 'assets/javascripts/monaco_editor.js').read_text(encoding='utf-8')
base = source[source.index('  var MONACO_VERSION = '):source.index('  // ============================================================\n  // オーバーフローウィジェット')]
loader = source[source.index('  var monacoLoadPromise = '):source.index('  // ============================================================\n  // カスタムテーマ')]
loader = loader.replace("base + '/monaco.css'", 'window.testCssUrl').replace("base + '/monaco.js'", 'window.testModuleUrl')
registrations = ['registerMarkdownOutline', 'registerTextileLanguage', 'registerCustomThemes',
                 'registerMentionCompletion', 'registerMacroCompletion', 'registerWikiLinkCompletion']
stubs = '\n'.join(f'function {name}(instance) {{ window.registrations.push("{name}"); }}' for name in registrations)
script = 'window.registrations = []; window.callbacks = [];\n' + base + stubs + loader
script += '\nwindow.start = () => Promise.all([loadMonaco(m => callbacks.push(m.marker)), loadMonaco(m => callbacks.push(m.marker))]);'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, **({'executable_path': os.environ['CHROMIUM_PATH']} if os.getenv('CHROMIUM_PATH') else {}))
    for scenario in ['ok', 'css_missing', 'module_missing', 'version_mismatch']:
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content('<html><head><link rel="stylesheet" href="data:text/css,/*monaco_editor*/"></head><body><textarea id="body">original</textarea></body></html>')
        version = '0.52.0' if scenario == 'version_mismatch' else '0.58.0'
        module = f'window.moduleLoads = (window.moduleLoads || 0) + 1; export const monaco = {{editor: {{}}, languages: {{}}, marker: "esm"}}; export const version = "{version}";'
        css = 'data:text/css;base64,%%%' if scenario == 'css_missing' else 'data:text/css,body{}'
        js = 'data:text/javascript;base64,%%%' if scenario == 'module_missing' else 'data:text/javascript,' + quote(module)
        page.evaluate('([css,js]) => { window.testCssUrl=css; window.testModuleUrl=js; window.moduleLoads=0; window.cssLoads=0; new MutationObserver(records => { for(const record of records) for(const node of record.addedNodes) if(node.tagName === "LINK" && node.href === css) window.cssLoads++; }).observe(document.head,{childList:true}); }', [css,js])
        page.add_script_tag(content=script)
        page.evaluate('start()')
        page.evaluate('start()')
        assert page.evaluate('cssLoads') == 1, (scenario, page.evaluate('cssLoads'))
        assert page.evaluate('moduleLoads') == (1 if scenario in ['ok','version_mismatch'] else 0)
        assert page.locator('#body').input_value() == 'original'
        assert not errors, errors
        if scenario == 'ok':
            assert page.evaluate('callbacks') == ['esm'] * 4
            assert page.evaluate('registrations') == registrations
            assert page.evaluate('Array.from(document.querySelectorAll("link[rel=stylesheet]")).map(l => l.href)')[0] == css
        else:
            assert page.evaluate('callbacks') == []
            assert page.evaluate('registrations') == []
            assert page.locator('#body').is_visible()
        print('PASS:', scenario)
        page.close()
    browser.close()
