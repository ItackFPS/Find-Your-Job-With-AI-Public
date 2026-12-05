// Translation catalogue check (F7.1), run by `npm run i18n:check` and the frontend CI job.
// The app is French-only (#341): src/locales/fr is the only catalogue. Fails when:
//   - a message is not valid ICU;
//   - a key is used nowhere in src/ (a dead string).
// A key counts as used when it appears as a string literal in src/, or starts with the
// static prefix of a template literal such as t(`status.${code}`).
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { IntlMessageFormat } from 'intl-messageformat'

const root = fileURLToPath(new URL('..', import.meta.url))
const localesDir = join(root, 'src', 'locales')
const srcDir = join(root, 'src')

function flatten(tree, prefix = '', out = {}) {
  for (const [k, v] of Object.entries(tree)) {
    if (typeof v === 'string') out[prefix + k] = v
    else flatten(v, `${prefix}${k}.`, out)
  }
  return out
}

function argumentNames(elements, out = new Set()) {
  for (const el of elements) {
    // types: 1 argument, 2 number, 3 date, 4 time, 5 select, 6 plural, 8 tag
    if ([1, 2, 3, 4, 5, 6].includes(el.type)) out.add(el.value)
    if (el.options) for (const opt of Object.values(el.options)) argumentNames(opt.value, out)
    if (el.children) argumentNames(el.children, out)
  }
  return out
}

function parse(message, lng) {
  const ast = new IntlMessageFormat(message, lng, undefined, { ignoreTag: true }).getAst()
  return [...argumentNames(ast)].sort().join(',')
}

const problems = []
const locales = readdirSync(localesDir).filter(d => statSync(join(localesDir, d)).isDirectory())
if (locales.join() !== 'fr') problems.push(`src/locales must hold French only, found: ${locales.join(', ')}`)
const fr = flatten(JSON.parse(readFileSync(join(localesDir, 'fr', 'translation.json'), 'utf8')))
for (const [key, msg] of Object.entries(fr)) {
  try { parse(msg, 'fr') } catch (e) { problems.push(`fr: invalid ICU in ${key}: ${e.message}`) }
}

// Unused keys
function sourceFiles(dir) {
  return readdirSync(dir).flatMap(name => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return name === 'locales' || name === '__tests__' ? [] : sourceFiles(path)
    return /\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : []
  })
}
const literals = new Set()
const prefixes = new Set()
for (const file of sourceFiles(srcDir)) {
  const text = readFileSync(file, 'utf8')
  for (const m of text.matchAll(/''|""|'([^'\n\\]+)'|"([^"\n\\]+)"/g)) if (m[1] ?? m[2]) literals.add(m[1] ?? m[2])
  for (const m of text.matchAll(/`([^`$]*)\$\{/g)) if (m[1].includes('.')) prefixes.add(m[1])
}
const unused = Object.keys(fr).filter(k => !literals.has(k) && ![...prefixes].some(p => k.startsWith(p)))
unused.forEach(k => problems.push(`fr: unused ${k}`))
console.log(`fr: ${Object.keys(fr).length} keys, ${unused.length} unused (scanned ${relative(root, srcDir)})`)

if (problems.length) {
  console.error(`\n${problems.length} problem(s):\n  ${problems.join('\n  ')}`)
  process.exit(1)
}
console.log('i18n check passed')
