"use client"

import { useState } from "react"
import { Panel } from "@/components/ui/surface"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { PageHeader, StatusMessage } from "@/components/workspace/app-shell"
import { OrderCard } from "@/components/workspace/order-card"
import type { ApiOrder } from "@/lib/api"
import { useOrders } from "@/lib/queries"

const needsMoneyCheck = (order: ApiOrder) =>
  order.payment?.status === "review" || order.payment?.status === "needs_refund"

const FILTERS = {
  todo: (order: ApiOrder) => needsMoneyCheck(order) || !["delivered", "cancelled"].includes(order.status),
  payment: needsMoneyCheck,
  all: () => true,
} as const

type Filter = keyof typeof FILTERS

export default function OrdersPage() {
  const { data: orders = [], isPending, error } = useOrders()
  const [filter, setFilter] = useState<Filter>("todo")
  const visible = orders.filter(FILTERS[filter])

  return (
    <Panel>
      <PageHeader title="Orders">
        <Tabs value={filter} onValueChange={(value) => setFilter(value as Filter)}>
          <TabsList>
            <TabsTrigger value="todo">To do</TabsTrigger>
            <TabsTrigger value="payment">Check payment</TabsTrigger>
            <TabsTrigger value="all">All</TabsTrigger>
          </TabsList>
        </Tabs>
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {error && <StatusMessage title="Could not load orders" detail={error.message} />}
        {!isPending && !error && visible.length === 0 && <StatusMessage title="No orders here" />}
        <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-3">
          {visible.map((order) => (
            <div key={order.id} className="space-y-1">
              <p className="px-1 text-sm font-medium">{order.customer_name}</p>
              <OrderCard order={order} />
            </div>
          ))}
        </div>
      </div>
    </Panel>
  )
}
