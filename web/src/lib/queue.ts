import type { Order } from '../api/client'

/** The orders of one line, in the order the line makes them. */
export function queueOf(orders: Order[], lineId: string): Order[] {
  return orders
    .filter((order) => order.line_id === lineId)
    .sort((first, second) => first.position - second.position)
}
