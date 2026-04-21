import type { Customer, SupportTicket, ChurnBrief, SentimentDataPoint } from "./types"

// Helper to generate sentiment trend data
function generateSentimentTrend(baseValue: number, volatility: number, declining: boolean): SentimentDataPoint[] {
  const points: SentimentDataPoint[] = []
  let value = baseValue
  const now = new Date()
  
  for (let i = 29; i >= 0; i--) {
    const date = new Date(now)
    date.setDate(date.getDate() - i)
    
    const change = (Math.random() - 0.5) * volatility
    const trend = declining ? -0.01 : 0.005
    value = Math.max(-1, Math.min(1, value + change + trend))
    
    points.push({
      date: date.toISOString().split("T")[0],
      sentiment: Math.round(value * 100) / 100
    })
  }
  
  return points
}

export const mockCustomers: Customer[] = [
  {
    id: "cust_001",
    name: "Acme Corporation",
    acv: 285000,
    status: "At Risk",
    accountManager: { name: "Sarah Chen", email: "sarah.chen@company.com", slackId: "U123456" },
    industry: "Manufacturing",
    lastContactDate: "2026-04-10",
    contractEndDate: "2026-07-15"
  },
  {
    id: "cust_002",
    name: "TechVenture Labs",
    acv: 520000,
    status: "At Risk",
    accountManager: { name: "Michael Ross", email: "michael.ross@company.com", slackId: "U234567" },
    industry: "Technology",
    lastContactDate: "2026-04-05",
    contractEndDate: "2026-06-01"
  },
  {
    id: "cust_003",
    name: "Global Logistics Inc",
    acv: 175000,
    status: "At Risk",
    accountManager: { name: "Emily Watson", email: "emily.watson@company.com", slackId: "U345678" },
    industry: "Logistics",
    lastContactDate: "2026-04-12",
    contractEndDate: "2026-08-30"
  },
  {
    id: "cust_004",
    name: "FinanceFirst Bank",
    acv: 890000,
    status: "At Risk",
    accountManager: { name: "David Kim", email: "david.kim@company.com", slackId: "U456789" },
    industry: "Financial Services",
    lastContactDate: "2026-04-08",
    contractEndDate: "2026-05-20"
  },
  {
    id: "cust_005",
    name: "HealthCare Plus",
    acv: 340000,
    status: "At Risk",
    accountManager: { name: "Lisa Park", email: "lisa.park@company.com", slackId: "U567890" },
    industry: "Healthcare",
    lastContactDate: "2026-04-15",
    contractEndDate: "2026-09-10"
  },
  {
    id: "cust_006",
    name: "RetailMax",
    acv: 450000,
    status: "Healthy",
    accountManager: { name: "Sarah Chen", email: "sarah.chen@company.com", slackId: "U123456" },
    industry: "Retail",
    lastContactDate: "2026-04-17",
    contractEndDate: "2026-12-01"
  },
  {
    id: "cust_007",
    name: "EduLearn Systems",
    acv: 125000,
    status: "Healthy",
    accountManager: { name: "Michael Ross", email: "michael.ross@company.com", slackId: "U234567" },
    industry: "Education",
    lastContactDate: "2026-04-16",
    contractEndDate: "2027-01-15"
  },
  {
    id: "cust_008",
    name: "AutoDrive Inc",
    acv: 680000,
    status: "Churned",
    accountManager: { name: "Emily Watson", email: "emily.watson@company.com", slackId: "U345678" },
    industry: "Automotive",
    lastContactDate: "2026-03-20",
    contractEndDate: "2026-04-01"
  }
]

export const mockSupportTickets: SupportTicket[] = [
  // Acme Corporation tickets
  { id: "tkt_001", customerId: "cust_001", sentiment: -0.7, date: "2026-04-15", summary: "Platform downtime affecting production", category: "Bug" },
  { id: "tkt_002", customerId: "cust_001", sentiment: -0.5, date: "2026-04-12", summary: "API rate limits too restrictive", category: "Complaint" },
  { id: "tkt_003", customerId: "cust_001", sentiment: -0.3, date: "2026-04-08", summary: "Need better documentation for v3 API", category: "Feature Request" },
  
  // TechVenture Labs tickets
  { id: "tkt_004", customerId: "cust_002", sentiment: -0.8, date: "2026-04-14", summary: "Critical security vulnerability found", category: "Bug" },
  { id: "tkt_005", customerId: "cust_002", sentiment: -0.6, date: "2026-04-10", summary: "Response time from support too slow", category: "Complaint" },
  { id: "tkt_006", customerId: "cust_002", sentiment: -0.4, date: "2026-04-05", summary: "Integration with Salesforce broken", category: "Bug" },
  
  // Global Logistics tickets
  { id: "tkt_007", customerId: "cust_003", sentiment: -0.4, date: "2026-04-16", summary: "Mobile app crashes on Android", category: "Bug" },
  { id: "tkt_008", customerId: "cust_003", sentiment: 0.2, date: "2026-04-11", summary: "Feature request for bulk import", category: "Feature Request" },
  
  // FinanceFirst Bank tickets
  { id: "tkt_009", customerId: "cust_004", sentiment: -0.9, date: "2026-04-17", summary: "Compliance report generation failing", category: "Bug" },
  { id: "tkt_010", customerId: "cust_004", sentiment: -0.7, date: "2026-04-13", summary: "Audit trail missing for transactions", category: "Complaint" },
  { id: "tkt_011", customerId: "cust_004", sentiment: -0.8, date: "2026-04-09", summary: "Contract renewal pricing concerns", category: "Complaint" },
  
  // HealthCare Plus tickets
  { id: "tkt_012", customerId: "cust_005", sentiment: -0.5, date: "2026-04-14", summary: "HIPAA compliance questions", category: "Question" },
  { id: "tkt_013", customerId: "cust_005", sentiment: -0.3, date: "2026-04-10", summary: "Need custom reporting dashboard", category: "Feature Request" }
]

export const mockChurnBriefs: ChurnBrief[] = [
  {
    customerId: "cust_004",
    customer: mockCustomers.find(c => c.id === "cust_004")!,
    riskScore: 92,
    synthesizedBrief: "FinanceFirst Bank represents our highest-value at-risk account with $890K ACV. They have filed 3 critical tickets in the past week, including compliance failures and missing audit trails. Their contract ends in 32 days. Recent call transcripts show frustration with our response times and concerns about pricing for renewal. The CFO mentioned evaluating competitors in the last QBR.",
    triggers: ["Contract ending in 32 days", "3 critical tickets this week", "Competitor evaluation mentioned", "Pricing concerns raised"],
    recommendation: "Schedule urgent executive call with CFO. Prepare compliance remediation plan and consider renewal incentive package.",
    sentimentTrend: generateSentimentTrend(0.3, 0.15, true),
    lastUpdated: "2026-04-18T08:30:00Z"
  },
  {
    customerId: "cust_002",
    customer: mockCustomers.find(c => c.id === "cust_002")!,
    riskScore: 85,
    synthesizedBrief: "TechVenture Labs ($520K ACV) has reported a critical security vulnerability and expressed frustration with support response times. Their Salesforce integration has been broken for 9 days. Contract renewal is in 44 days. Recent NPS score dropped from 8 to 4. Their technical lead has stopped attending weekly syncs.",
    triggers: ["Security vulnerability unresolved", "Salesforce integration down 9 days", "NPS dropped from 8 to 4", "Technical lead disengaged"],
    recommendation: "Escalate security fix to engineering leadership. Assign dedicated support engineer for integration issue. Re-engage technical lead with roadmap preview.",
    sentimentTrend: generateSentimentTrend(0.5, 0.2, true),
    lastUpdated: "2026-04-18T08:25:00Z"
  },
  {
    customerId: "cust_001",
    customer: mockCustomers.find(c => c.id === "cust_001")!,
    riskScore: 78,
    synthesizedBrief: "Acme Corporation ($285K ACV) experienced platform downtime that affected their production environment. They have also complained about API rate limits being too restrictive for their scale. Contract ends in 88 days. While they haven&apos;t mentioned competitors, their engagement metrics show 40% decrease in platform usage over the past month.",
    triggers: ["Production downtime incident", "API rate limit complaints", "40% decrease in usage", "Documentation gaps identified"],
    recommendation: "Provide incident post-mortem and SLA credit. Review API limits for enterprise tier. Schedule product training session.",
    sentimentTrend: generateSentimentTrend(0.4, 0.12, true),
    lastUpdated: "2026-04-18T08:20:00Z"
  },
  {
    customerId: "cust_005",
    customer: mockCustomers.find(c => c.id === "cust_005")!,
    riskScore: 65,
    synthesizedBrief: "HealthCare Plus ($340K ACV) has raised HIPAA compliance questions and requested custom reporting capabilities. While sentiment is moderately negative, they remain engaged. Contract renewal is in 145 days. Main concern is whether our platform meets their expanding compliance needs as they onboard new hospital networks.",
    triggers: ["HIPAA compliance uncertainty", "Custom reporting needs", "Expansion to new hospital networks"],
    recommendation: "Arrange compliance certification walkthrough. Create custom reporting proposal. Position enterprise features for expansion.",
    sentimentTrend: generateSentimentTrend(0.2, 0.1, true),
    lastUpdated: "2026-04-18T08:15:00Z"
  },
  {
    customerId: "cust_003",
    customer: mockCustomers.find(c => c.id === "cust_003")!,
    riskScore: 58,
    synthesizedBrief: "Global Logistics Inc ($175K ACV) reported mobile app crashes on Android devices. Despite this, they submitted a constructive feature request for bulk import, indicating ongoing investment in the platform. Contract ends in 134 days. Risk is moderate but trending negatively if mobile issues persist.",
    triggers: ["Android app stability issues", "Feature request submitted", "Mobile-dependent workforce"],
    recommendation: "Prioritize Android fix with mobile team. Follow up on bulk import request timeline. Highlight upcoming mobile improvements.",
    sentimentTrend: generateSentimentTrend(0.1, 0.08, true),
    lastUpdated: "2026-04-18T08:10:00Z"
  }
]

// Helper to get customer by ID
export function getCustomerById(id: string): Customer | undefined {
  return mockCustomers.find(c => c.id === id)
}

// Helper to get tickets for a customer
export function getTicketsForCustomer(customerId: string): SupportTicket[] {
  return mockSupportTickets.filter(t => t.customerId === customerId)
}

// Helper to get at-risk customers sorted by risk score
export function getAtRiskBriefs(limit = 5): ChurnBrief[] {
  return mockChurnBriefs
    .sort((a, b) => b.riskScore - a.riskScore)
    .slice(0, limit)
}

// Format currency for display
export function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0
  }).format(amount)
}

// Format date for display
export function formatDate(dateString: string): string {
  return new Date(dateString).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric"
  })
}

// Calculate days until date
export function daysUntil(dateString: string): number {
  const target = new Date(dateString)
  const now = new Date()
  const diff = target.getTime() - now.getTime()
  return Math.ceil(diff / (1000 * 60 * 60 * 24))
}
