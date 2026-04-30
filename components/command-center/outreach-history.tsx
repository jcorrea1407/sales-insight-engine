"use client"

import { useState, useEffect } from "react"
import { motion, AnimatePresence } from "framer-motion"
import { Mail, MessageSquare, Clock, CheckCircle2, XCircle, History } from "lucide-react"

interface OutreachEntry {
  id: string
  customer_id: string | null
  customer_name: string | null
  account_manager_email: string
  channel: "email" | "slack"
  sent_at: string
  message_id: string | null
  success: boolean
}

interface OutreachHistoryProps {
  refreshTrigger?: number
}

export function OutreachHistory({ refreshTrigger = 0 }: OutreachHistoryProps) {
  const [entries, setEntries] = useState<OutreachEntry[]>([])
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setIsLoading(true)
    fetch("/api/notify/history")
      .then((r) => r.json())
      .then((data) => {
        if (!cancelled) setEntries(data.entries ?? [])
      })
      .catch(() => {
        if (!cancelled) setEntries([])
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false)
      })
    return () => { cancelled = true }
  }, [refreshTrigger])

  return (
    <div className="bg-card border border-border rounded-xl overflow-hidden">
      <div className="flex items-center gap-3 px-5 py-3 border-b border-border">
        <History className="h-4 w-4 text-muted-foreground" />
        <h3 className="text-sm font-semibold text-foreground">Outreach History</h3>
        {entries.length > 0 && (
          <span className="ml-auto text-xs text-muted-foreground">{entries.length} sent</span>
        )}
      </div>

      <div className="max-h-48 overflow-y-auto">
        {isLoading && (
          <div className="flex items-center justify-center py-6">
            <Clock className="h-4 w-4 text-muted-foreground animate-spin" />
          </div>
        )}

        {!isLoading && entries.length === 0 && (
          <p className="text-xs text-muted-foreground text-center py-6">
            No notifications sent yet.
          </p>
        )}

        <AnimatePresence initial={false}>
          {!isLoading && entries.map((entry) => (
            <motion.div
              key={entry.id}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="flex items-center gap-3 px-4 py-2.5 border-b border-border/50 last:border-0 hover:bg-muted/30 transition-colors"
            >
              {entry.channel === "email" ? (
                <Mail className="h-3.5 w-3.5 text-blue-400 flex-shrink-0" />
              ) : (
                <MessageSquare className="h-3.5 w-3.5 text-purple-400 flex-shrink-0" />
              )}

              <div className="flex-1 min-w-0">
                <p className="text-xs font-medium text-foreground truncate">
                  {entry.customer_name ?? entry.account_manager_email}
                </p>
                <p className="text-xs text-muted-foreground truncate">
                  {entry.account_manager_email}
                </p>
              </div>

              <div className="flex items-center gap-1.5 flex-shrink-0">
                {entry.success ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <XCircle className="h-3.5 w-3.5 text-red-400" />
                )}
                <span className="text-xs text-muted-foreground">
                  {new Date(entry.sent_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  )
}
