// Core business entities
export interface Customer {
  id: string
  name: string
  acv: number
  status: "Healthy" | "At Risk" | "Churned"
  accountManager: {
    name: string
    email: string
    slackId?: string
  }
  industry: string
  lastContactDate: string
  contractEndDate: string
}

export interface SupportTicket {
  id: string
  customerId: string
  sentiment: number // -1 to 1 scale
  date: string
  summary: string
  category: "Bug" | "Feature Request" | "Complaint" | "Question"
}

export interface ChurnBrief {
  customerId: string
  customer: Customer
  riskScore: number // 0-100
  synthesizedBrief: string
  triggers: string[]
  recommendation: string
  sentimentTrend: SentimentDataPoint[]
  lastUpdated: string
}

export interface SentimentDataPoint {
  date: string
  sentiment: number
}

// Agent/AI related types
export type ToolName =
  | "querying_sql"
  | "searching_transcripts"
  | "analyzing_sentiment"
  | "generating_brief"
  | "fetching_customer_data"
  // Python backend tool names
  | "get_customer_metrics"
  | "search_customer_history"
  | "generate_insights"

export interface ToolStatus {
  name: ToolName
  displayName: string
  status: "idle" | "running" | "complete" | "error"
  timestamp?: number
}

export interface AgentMessage {
  type: "tool_status" | "content" | "complete" | "error"
  toolStatus: ToolStatus | null
  content: string | null
  sources?: string[]
}

export interface AgentResponse {
  answer: string
  toolsUsed: ToolStatus[]
  sources: string[]
}

// Outreach types
export interface OutreachPayload {
  type: "email" | "slack"
  recipient: string
  subject?: string
  message: string
  customerId: string
  briefId?: string
}

export interface OutreachResponse {
  success: boolean
  messageId?: string
  error?: string
}

// API response types
export interface ChurnRiskFeedResponse {
  briefs: ChurnBrief[]
  lastUpdated: string
}
