// Colors live in src/styles/theme.css only. Fails on a hex color anywhere else in src/.
import { globSync, readFileSync } from 'node:fs'

const found = globSync('src/**/*.{ts,tsx,css}')
  .filter((file) => !file.endsWith('theme.css'))
  .flatMap((file) =>
    readFileSync(file, 'utf8')
      .split('\n')
      .flatMap((line, i) => (/#[0-9a-f]{3,8}\b/i.test(line) ? [`${file}:${i + 1}: ${line.trim()}`] : [])),
  )

if (found.length > 0) {
  console.error(`Hex color outside theme.css:\n${found.join('\n')}`)
  process.exit(1)
}
