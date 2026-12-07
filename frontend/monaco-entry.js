// Monaco 0.58: use the public ESM entry point (all editor features and languages).
// Vite builds every worker as a same-origin module; no CDN or AMD loader.
import * as monaco from 'monaco-editor';
import EditorWorker from 'monaco-editor/editor/editor.worker?worker';
import JsonWorker from 'monaco-editor/languages/features/json/json.worker?worker';
import CssWorker from 'monaco-editor/languages/features/css/css.worker?worker';
import HtmlWorker from 'monaco-editor/languages/features/html/html.worker?worker';
import TsWorker from 'monaco-editor/languages/features/typescript/ts.worker?worker';

// These grammars were loaded through AMD by the previous version. Retain
// explicit fence aliases, including aliases which are not built in to Monaco.
import * as shell from 'monaco-editor/languages/definitions/shell/shell';
import * as yaml from 'monaco-editor/languages/definitions/yaml/yaml';
import * as python from 'monaco-editor/languages/definitions/python/python';
import * as ruby from 'monaco-editor/languages/definitions/ruby/ruby';
import * as typescript from 'monaco-editor/languages/definitions/typescript/typescript';
import * as javascript from 'monaco-editor/languages/definitions/javascript/javascript';
import * as cpp from 'monaco-editor/languages/definitions/cpp/cpp';
import * as go from 'monaco-editor/languages/definitions/go/go';
import * as ini from 'monaco-editor/languages/definitions/ini/ini';

self.MonacoEnvironment = {
  getWorker(_workerId, label) {
    switch (label) {
      case 'json': return new JsonWorker();
      case 'css': case 'scss': case 'less': return new CssWorker();
      case 'html': case 'handlebars': case 'razor': return new HtmlWorker();
      case 'typescript': case 'javascript': return new TsWorker();
      default: return new EditorWorker();
    }
  }
};

const aliases = {
  bash: shell, zsh: shell, console: shell, 'sh-session': shell,
  'shell-session': shell, yml: yaml, py: python, rb: ruby,
  ts: typescript, js: javascript, 'c++': cpp, golang: go,
  conf: ini, cfg: ini
};
const registered = new Set(monaco.languages.getLanguages().map(lang => lang.id));
for (const [alias, grammar] of Object.entries(aliases)) {
  if (registered.has(alias)) continue;
  monaco.languages.register({ id: alias });
  if (grammar.language) monaco.languages.setMonarchTokensProvider(alias, grammar.language);
  if (grammar.conf) monaco.languages.setLanguageConfiguration(alias, grammar.conf);
}

export { monaco };
export const version = __MONACO_BUILD_VERSION__;
