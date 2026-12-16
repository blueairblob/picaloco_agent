import { reducer, initialStore, LOG_LIMIT } from './store'

test('log keeps the last LOG_LIMIT lines and counts what it dropped', () => {
  let s = initialStore
  for (let i = 0; i < LOG_LIMIT + 2; i++) s = reducer(s, { type: 'event', name: 'log', payload: { line: `l${i}` } })
  expect(s.log).toHaveLength(LOG_LIMIT)
  expect(s.log[0]).toBe('l2')
  expect(s.logStart).toBe(2)
})
