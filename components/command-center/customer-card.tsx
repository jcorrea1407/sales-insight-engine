"use client"


import { motion, AnimatePresence } from "framer-motion"
import { ChevronDown, ChevronUp, Clock, AlertTriangle, Mail, Building2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { HybridChart } from "./hybrid-chart"
import type { ChurnBrief } from "@/lib/types"
import { formatCurrency, daysUntil } from "@/lib/mock-data"

interface CustomerCardProps {
  brief: ChurnBrief
  onOutreach: (brief: ChurnBrief) => void
  isExpanded?: boolean
  onToggleExpand?: () => void
}

export function CustomerCard({ brief, onOutreach, isExpanded = false, onToggleExpand }: CustomerCardProps) {
  const { customer, riskScore, synthesizedBrief, triggers, recommendation, sentimentTrend } = brief
  const daysToRenewal = daysUntil(customer.contractEndDate)

  const getRiskBadgeVariant = (score: number) => {
    if (score >= 80) return "destructive"
    if (score >= 60) return "default"
    return "secondary"
  }

  const getRiskLabel = (score: number) => {
    if (score >= 80) return "Critical"
    if (score >= 60) return "High"
    return "Medium"
  }

  return (
    <motion.div
      layout
      className="bg-card border border-border rounded-lg overflow-hidden hover:border-border/80 transition-colors"
    >
      {/* Header - Always Visible */}
      <div 
        className="p-4 cursor-pointer"
        onClick={onToggleExpand}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <Building2 className="h-4 w-4 text-muted-foreground flex-shrink-0" />
              <h3 className="font-semibold text-foreground truncate">{customer.name}</h3>
            </div>
            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              <span>{customer.industry}</span>
              <span className="text-border">|</span>
              <span className="font-medium text-foreground">{formatCurrency(customer.acv)}</span>
            </div>
          </div>
          
          <div className="flex items-center gap-2 flex-shrink-0">
            <Badge variant={getRiskBadgeVariant(riskScore)} className="font-mono text-xs">
              {riskScore}% {getRiskLabel(riskScore)}
            </Badge>
            {onToggleExpand && (
              <Button variant="ghost" size="sm" className="h-6 w-6 p-0">
                {isExpanded ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </Button>
            )}
          </div>
        </div>

        {/* Quick Stats Row */}
        <div className="flex items-center gap-4 mt-3">
          <div className="flex items-center gap-1.5 text-xs">
            <Clock className="h-3.5 w-3.5 text-muted-foreground" />
            <span className={daysToRenewal <= 45 ? "text-amber-400 font-medium" : "text-muted-foreground"}>
              {daysToRenewal} days to renewal
            </span>
          </div>
          {triggers.length > 0 && (
            <div className="flex items-center gap-1.5 text-xs">
              <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
              <span className="text-amber-400">{triggers.length} triggers</span>
            </div>
          )}
        </div>

        {/* Mini Sentiment Sparkline (collapsed view) */}
        {!isExpanded && (
          <div className="mt-3 min-w-0 overflow-hidden">
            <HybridChart acv={customer.acv} sentimentTrend={sentimentTrend} compact />
          </div>
        )}
      </div>

      {/* Expanded Content */}
      <AnimatePresence>
        {isExpanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="px-4 pb-4 space-y-4 border-t border-border pt-4">
              {/* Hybrid Chart - Full Version */}
              <div className="p-3 rounded-lg bg-muted/30">
                <HybridChart acv={customer.acv} sentimentTrend={sentimentTrend} />
              </div>

              {/* Synthesized Brief */}
              <div>
                <h4 className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-2">
                  AI-Synthesized Brief
                </h4>
                <p className="text-sm text-foreground/90 leading-relaxed">
                  {synthesizedBrief}
                </p>
              </div>

              {/* Risk Triggers */}
              <div>
                <h4 className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-2">
                  Risk Triggers
                </h4>
                <div className="flex flex-wrap gap-2">
                  {triggers.map((trigger, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md bg-amber-500/10 text-amber-400 border border-amber-500/20"
                    >
                      <AlertTriangle className="h-3 w-3" />
                      {trigger}
                    </span>
                  ))}
                </div>
              </div>

              {/* Recommendation */}
              <div>
                <h4 className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-2">
                  Recommended Action
                </h4>
                <p className="text-sm text-foreground/90 leading-relaxed p-3 rounded-lg bg-blue-500/10 border border-blue-500/20">
                  {recommendation}
                </p>
              </div>

              {/* Account Manager & Action */}
              <div className="flex items-center justify-between pt-2">
                <div className="text-xs text-muted-foreground">
                  <span>Account Manager: </span>
                  <span className="text-foreground font-medium">{customer.accountManager.name}</span>
                </div>
                <Button
                  onClick={(e) => {
                    e.stopPropagation()
                    onOutreach(brief)
                  }}
                  size="sm"
                  className="bg-blue-600 hover:bg-blue-700 text-white"
                >
                  <Mail className="h-4 w-4 mr-2" />
                  Send to Account Manager
                </Button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}
