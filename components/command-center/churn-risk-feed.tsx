"use client"

import { useState, useEffect } from "react"
import { motion } from "framer-motion"
import { AlertTriangle, RefreshCw, TrendingDown } from "lucide-react"
import { Button } from "@/components/ui/button"
import { CustomerCard } from "./customer-card"
import type { ChurnBrief } from "@/lib/types"

interface ChurnRiskFeedProps {
  onOutreach: (brief: ChurnBrief) => void
}

export function ChurnRiskFeed({ onOutreach }: ChurnRiskFeedProps) {
  const [briefs, setBriefs] = useState<ChurnBrief[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<string | null>(null)

  const fetchBriefs = async () => {
    setIsLoading(true)
    setError(null)

    try {
      // Create an AbortController for timeout
      const controller = new AbortController()
      const timeoutId = setTimeout(() => controller.abort(), 30000) // 30 second timeout
      
      const res = await fetch("/api/churn-risk", {
        signal: controller.signal
      })
      
      clearTimeout(timeoutId)
      
      if (!res.ok) throw new Error("Failed to fetch churn risk data")
      
      const data = await res.json()
      setBriefs(data.briefs)
      setLastUpdated(data.lastUpdated)
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') {
        setError("Request timed out. The analysis is taking longer than expected.")
      } else {
        setError(err instanceof Error ? err.message : "An error occurred")
      }
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    fetchBriefs()
  }, [])

  const totalAtRiskACV = briefs.reduce((sum, b) => sum + b.customer.acv, 0)

  return (
    <div className="flex flex-col h-full bg-card rounded-xl border border-border overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-border">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500/20">
            <AlertTriangle className="h-5 w-5 text-amber-400" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">Churn Risk Feed</h2>
            <p className="text-xs text-muted-foreground">Top 5 at-risk accounts</p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={fetchBriefs}
          disabled={isLoading}
          className="text-muted-foreground"
        >
          <RefreshCw className={`h-4 w-4 mr-2 ${isLoading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {/* Summary Stats */}
      {briefs.length > 0 && (
        <div className="px-5 py-3 border-b border-border bg-muted/30">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <TrendingDown className="h-4 w-4 text-red-400" />
              <span className="text-sm text-muted-foreground">At-Risk ACV:</span>
              <span className="text-sm font-semibold text-red-400">
                ${(totalAtRiskACV / 1000000).toFixed(2)}M
              </span>
            </div>
            {lastUpdated && (
              <span className="text-xs text-muted-foreground">
                Updated {new Date(lastUpdated).toLocaleTimeString()}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Briefs List */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {isLoading && (
          <div className="flex items-center justify-center h-40">
            <div className="flex flex-col items-center gap-3">
              <RefreshCw className="h-6 w-6 text-muted-foreground animate-spin" />
              <p className="text-sm text-muted-foreground">Running agent analysis...</p>
            </div>
          </div>
        )}

        {error && (
          <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
            {error}
          </div>
        )}

        {!isLoading && !error && briefs.length === 0 && (
          <div className="flex items-center justify-center h-40 text-center">
            <div>
              <p className="text-muted-foreground">No at-risk accounts found.</p>
              <p className="text-xs text-muted-foreground mt-1">All customers are healthy!</p>
            </div>
          </div>
        )}

        {!isLoading && !error && briefs.map((brief, index) => (
          <motion.div
            key={brief.customerId}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.1 }}
          >
            <CustomerCard
              brief={brief}
              onOutreach={onOutreach}
              isExpanded={expandedId === brief.customerId}
              onToggleExpand={() => 
                setExpandedId(expandedId === brief.customerId ? null : brief.customerId)
              }
            />
          </motion.div>
        ))}
      </div>
    </div>
  )
}
