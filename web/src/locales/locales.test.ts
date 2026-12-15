import { expect, test } from 'vitest'
import en from './en/common.json'
import ptBR from './pt-BR/common.json'

type Tree = { [key: string]: string | Tree }

function flatten(tree: Tree, prefix = ''): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const path = prefix + key
    return typeof value === 'string'
      ? { ...all, [path]: value }
      : { ...all, ...flatten(value, `${path}.`) }
  }, {})
}

const english = flatten(en)
const portuguese = flatten(ptBR)

test('both languages have the same keys, none of them empty', () => {
  expect(Object.keys(portuguese).sort()).toEqual(Object.keys(english).sort())
  expect([...Object.values(english), ...Object.values(portuguese)]).not.toContain('')
})

test('both languages use the same variables', () => {
  const variables = (text = '') => (text.match(/{{\w+}}/g) ?? []).sort()
  for (const key of Object.keys(english)) {
    expect(variables(portuguese[key]), key).toEqual(variables(english[key]))
  }
})
