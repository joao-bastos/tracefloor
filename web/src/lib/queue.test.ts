import { expect, test } from 'vitest'
import type { Order } from '../api/client'
import { queueOf } from './queue'

const order = (order_id: string, line_id: string, position: number): Order => ({
  order_id,
  line_id,
  position,
  sku_id: 'SKU-CHOC',
  quantity: 10,
  produced: 0,
  status: 'planned',
  cancellable: true,
  reorderable: true,
})

test('keeps only the line asked for, lowest position first', () => {
  const orders = [order('PO-0003', 'L1', 3), order('PO-0002', 'L2', 1), order('PO-0001', 'L1', 1)]
  expect(queueOf(orders, 'L1').map((o) => o.order_id)).toEqual(['PO-0001', 'PO-0003'])
  expect(queueOf(orders, 'L2').map((o) => o.order_id)).toEqual(['PO-0002'])
  expect(queueOf(orders, 'L9')).toEqual([])
})
