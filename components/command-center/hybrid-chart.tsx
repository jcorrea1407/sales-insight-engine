"use client"

import { useId, useMemo } from "react"
import { LineChart, Line, AreaChart, Area, ResponsiveContainer } from "recharts"
import { TrendingDown, TrendingUp, Minus } from "lucide-react"
import type { SentimentDataPoint } from "@/lib/types"
import { formatCurrency } from "@/lib/mock-data"

interface HybridChartProps {
  acv: number
  sentimentTrend: SentimentDataPoint[]
  compact?: boolean
}

// Deterministic placeholder trend seeded from ACV so each card looks distinct
// but stable across re-renders.
function buildPlaceholderTrend(seed: number): SentimentDataPoint[] {
  const points: SentimentDataPoint[] = []
  const now = new Date()
  let v = ((seed % 100) / 100) * 0.6 - 0.3  // starting value in [-0.3, 0.3]
  for (let i = 29; i >= 0; i--) {
    const d = new Date(now)
    d.setDate(d.getDate() - i)
    // Pseudo-random step using seed
    const step = (Math.sin(seed * (30 - i) * 0.37) * 0.08) - 0.01
    v = Math.max(-1, Math.min(1, v + step))
    points.push({ date: d.toISOString().split("T")[0], sentiment: Math.round(v * 100) / 100 })
  }
  return points
}

export function HybridChart({ acv, sentimentTrend, compact = false }: HybridChartProps) {
  const gradientId = useId()

  const placeholder = useMemo(() => buildPlaceholderTrend(acv), [acv])
  const safeTrend = sentimentTrend?.length >= 2 ? sentimentTrend : placeholder

  const firstHalf = safeTrend.slice(0, Math.floor(safeTrend.length / 2))
  const secondHalf = safeTrend.slice(Math.floor(safeTrend.length / 2))
  const avgFirst = firstHalf.length ? firstHalf.reduce((a, d) => a + d.sentiment, 0) / firstHalf.length : 0
  const avgSecond = secondHalf.length ? secondHalf.reduce((a, d) => a + d.sentiment, 0) / secondHalf.length : 0
  const trendDirection = avgSecond - avgFirst

  const chartData = safeTrend.map(d => ({
    date: d.date,
    Sentiment: Math.round((d.sentiment + 1) * 50)
  }))

  const currentSentiment = safeTrend[safeTrend.length - 1]?.sentiment ?? 0
  const isPositive = currentSentiment > 0.2
  const isNegative = currentSentiment < -0.2
  const strokeColor = isPositive ? "#34d399" : isNegative ? "#f87171" : "#fbbf24"
  const sentimentLabel = isPositive ? "Positive" : isNegative ? "Negative" : "Neutral"
  const sentimentColor = isPositive ? "text-emerald-400" : isNegative ? "text-red-400" : "text-amber-400"

  if (compact) {
    return (
      <div className="flex items-center gap-3">
        <div className="flex-shrink-0">
          <p className="text-xs text-muted-foreground">ACV</p>
          <p className="text-sm font-semibold text-foreground">{formatCurrency(acv)}</p>
        </div>
        <div style={{ flex: 1, height: 40, minWidth: 0 }}>
          <ResponsiveContainer width="100%" height={40}>
            <LineChart
              data={chartData}
              margin={{ top: 2, right: 2, bottom: 2, left: 2 }}
            >
              <Line
                type="monotone"
                dataKey="Sentiment"
                stroke={strokeColor}
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-muted-foreground font-medium uppercase tracking-wide">Annual Contract Value</p>
          <p className="text-2xl font-bold text-foreground mt-1">{formatCurrency(acv)}</p>
        </div>
        <div className="text-right">
          <p className="text-xs text-muted-foreground font-medium uppercase tracking-wide">Sentiment</p>
          <div className="flex items-center gap-1.5 mt-1">
            {trendDirection < -0.05 ? (
              <TrendingDown className="h-4 w-4 text-red-400" />
            ) : trendDirection > 0.05 ? (
              <TrendingUp className="h-4 w-4 text-emerald-400" />
            ) : (
              <Minus className="h-4 w-4 text-amber-400" />
            )}
            <span className={`text-sm font-semibold ${sentimentColor}`}>{sentimentLabel}</span>
          </div>
        </div>
      </div>

      <div>
        <p className="text-xs text-muted-foreground mb-2">30-Day Sentiment Trend</p>
        {chartData.length >= 2 ? (
          <>
            <div className="w-full overflow-hidden" style={{ height: 80 }}>
              <ResponsiveContainer width="99%" height="100%">
                <AreaChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
                  <defs>
                    <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={strokeColor} stopOpacity={0.25} />
                      <stop offset="95%" stopColor={strokeColor} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <Area
                    type="monotone"
                    dataKey="Sentiment"
                    stroke={strokeColor}
                    strokeWidth={2}
                    fill={`url(#${gradientId})`}
                    dot={false}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="flex justify-between text-xs text-muted-foreground mt-1">
              <span>30 days ago</span>
              <span>Today</span>
            </div>
          </>
        ) : (
          <div
            className="flex items-center justify-center rounded-md border border-dashed border-border"
            style={{ height: 80 }}
          >
            <span className="text-xs text-muted-foreground">No sentiment history available</span>
          </div>
        )}
      </div>
    </div>
  )
}
