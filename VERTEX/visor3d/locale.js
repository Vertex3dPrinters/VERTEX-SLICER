import {catalog} from './locale_strings.js';

const query = new URLSearchParams(globalThis.location?.search);
let language = query.get('lang') || '';
export function localeCode(value) {
  const clean = (value || 'es').toLowerCase().replaceAll('_', '-');
  return /^zh-(tw|hant|hk)/.test(clean) ? 'tw' : clean.split('-')[0];
}
export function viewerLocale(reported = '') {
  return language || reported || globalThis.navigator?.language || 'es';
}
export function t(message, values = {}, locale = viewerLocale()) {
  const code = localeCode(locale);
  const label = code === 'es' ? message : catalog[code]?.[message] ?? catalog.en[message] ?? message;
  return label.replace(/\{([a-z]+)\}/g, (original, key) => Object.hasOwn(values, key) ? values[key] : original);
}
export function translateTree(root) {
  const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node; (node = nodes.nextNode());) {
    if (node.parentElement?.closest('style, script')) continue;
    const label = node.data.trim();
    if (label) node.data = node.data.replace(label, t(label));
  }
  for (const element of root.querySelectorAll('[aria-label], [title]')) {
    for (const attribute of ['aria-label', 'title']) {
      if (element.hasAttribute(attribute)) element.setAttribute(attribute, t(element.getAttribute(attribute)));
    }
  }
}
export async function initializeLocale() {
  if (!language) {
    try {
      const response = await fetch('/api/locale', {cache: 'no-store', signal: AbortSignal.timeout(1500)});
      if (response.ok) language = (await response.json()).language || '';
    } catch { /* The browser language works without a local preference. */ }
  }
  document.documentElement.lang = viewerLocale().replaceAll('_', '-');
}
