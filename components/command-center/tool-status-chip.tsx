"use client"

import { motion, AnimatePresence } from "framer-motion"
import { Database, FileSearch, Brain, FileText, Users, Check, Loader2, AlertCircle } from "lucide-react"
import type { ToolStatus, ToolName } from "@/lib/types"

const toolConfig: Record<ToolName, { icon: typeof Database; label: string }> = {
  querying_sql: { icon: Database, label: "Querying SQL" },
  searching_transcripts: { icon: FileSearch, label: "Searching Transcripts" },
  analyzing_sentiment: { icon: Brain, label: "Analyzing Sentiment" },
  generating_brief: { icon: FileText, label: "Generating Brief" },
  fetching_customer_data: { icon: Users, label: "Fetching Customer Data" },
  // Python backend tool names
  get_customer_metrics: { icon: Database, label: "Querying SQL Metrics" },
  search_customer_history: { icon: FileSearch, label: "Searching Customer History" },
  generate_insights: { icon: Brain, label: "Generating Insights" }
}

interface ToolStatusChipProps {
  tool: ToolStatus
}

export function ToolStatusChip({ tool }: ToolStatusChipProps) {
  const config = toolConfig[tool.name]
  const Icon = config.icon

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.9, y: 10 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.9, y: -10 }}
      className={`
        inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-sm font-medium
        transition-colors duration-300
        ${tool.status === "idle" ? "bg-muted text-muted-foreground" : ""}
        ${tool.status === "running" ? "bg-blue-500/20 text-blue-400 border border-blue-500/30" : ""}
        ${tool.status === "complete" ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30" : ""}
        ${tool.status === "error" ? "bg-red-500/20 text-red-400 border border-red-500/30" : ""}
      `}
    >
      <span className="relative flex h-4 w-4 items-center justify-center">
        {tool.status === "running" && (
          <>
            <motion.span
              className="absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"
              animate={{ scale: [1, 1.5, 1], opacity: [0.75, 0, 0.75] }}
              transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
            />
            <Loader2 className="h-4 w-4 animate-spin" />
          </>
        )}
        {tool.status === "complete" && (
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ type: "spring", stiffness: 300, damping: 20 }}
          >
            <Check className="h-4 w-4" />
          </motion.div>
        )}
        {tool.status === "error" && <AlertCircle className="h-4 w-4" />}
        {tool.status === "idle" && <Icon className="h-4 w-4" />}
      </span>
      <span>{config.label}</span>
      {tool.status === "running" && (
        <motion.span
          className="text-xs opacity-70"
          animate={{ opacity: [0.5, 1, 0.5] }}
          transition={{ duration: 1.5, repeat: Infinity }}
        >
          ...
        </motion.span>
      )}
    </motion.div>
  )
}

interface ToolStatusListProps {
  tools: ToolStatus[]
}

export function ToolStatusList({ tools }: ToolStatusListProps) {
  return (
    <div className="flex flex-wrap gap-2">
      <AnimatePresence mode="popLayout">
        {tools.map((tool) => (
          <ToolStatusChip key={tool.name} tool={tool} />
        ))}
      </AnimatePresence>
    </div>
  )
}
