import { NextResponse } from "next/server"
import { getAtRiskBriefs } from "@/lib/mock-data"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

export async function GET(request: Request) {
  try {
    const { searchParams } = new URL(request.url)
    const usePythonBackend = searchParams.get("use_python") !== "false"
    const limit = parseInt(searchParams.get("limit") || "5")
    const minAcv = parseInt(searchParams.get("min_acv") || "100000")
    
    // Try to use Python backend for proactive insights if enabled
    if (usePythonBackend) {
      try {
        const pythonResponse = await fetch(
          `${PYTHON_BACKEND_URL}/api/churn-risk/proactive?limit=${limit}&min_acv=${minAcv}`,
          {
            method: "GET",
            headers: { "Content-Type": "application/json" },
            cache: "no-store",
          }
        )
        
        if (pythonResponse.ok) {
          const data = await pythonResponse.json()
          
          // Normalize a status value regardless of whether it was already mapped
          // by the Python backend (e.g. "At Risk") or is still raw ("at_risk").
          const normalizeStatus = (s: string | undefined): "Healthy" | "At Risk" | "Churned" => {
            if (s === "at_risk" || s === "At Risk") return "At Risk"
            if (s === "churned" || s === "Churned") return "Churned"
            return "Healthy"
          }

          // Transform Python backend response to match frontend expectations.
          // The backend may return pre-mapped camelCase fields (acv, industry) or raw
          // snake_case fields (annual_contract_value, sector) — we accept both.
          const transformedBriefs = data.briefs.map((brief: any) => {
            const rawCustomer = brief.customer
            let customer
            if (rawCustomer) {
              customer = {
                id: rawCustomer.id || brief.customer_id,
                name: rawCustomer.name || "Unknown Customer",
                acv: Number(rawCustomer.acv) || Number(rawCustomer.annual_contract_value) || 0,
                status: normalizeStatus(rawCustomer.status),
                accountManager: rawCustomer.accountManager ?? (rawCustomer.account_manager ? {
                  name: rawCustomer.account_manager.name || "Unknown",
                  email: rawCustomer.account_manager.email || "",
                  slackId: rawCustomer.account_manager.slack_id || ""
                } : { name: "Unassigned", email: "", slackId: "" }),
                industry: rawCustomer.industry || rawCustomer.sector || "Unknown",
                lastContactDate: rawCustomer.lastContactDate || rawCustomer.last_contact_date || new Date().toISOString().split("T")[0],
                contractEndDate: rawCustomer.contractEndDate || rawCustomer.contract_end_date || new Date(Date.now() + 90 * 24 * 60 * 60 * 1000).toISOString().split("T")[0]
              }
            } else {
              customer = {
                id: brief.customer_id,
                name: "Unknown Customer",
                acv: 0,
                status: "At Risk" as const,
                accountManager: { name: "Unassigned", email: "", slackId: "" },
                industry: "Unknown",
                lastContactDate: new Date().toISOString().split("T")[0],
                contractEndDate: new Date(Date.now() + 90 * 24 * 60 * 60 * 1000).toISOString().split("T")[0]
              }
            }
            return {
              customerId: brief.customer_id || brief.customer?.id,
              customer,
              riskScore: brief.riskScore ?? brief.risk_score ?? 50,
              synthesizedBrief: brief.synthesizedBrief || brief.synthesized_brief || "No analysis available",
              triggers: brief.triggers || [],
              recommendation: brief.recommendation || "Schedule a check-in call",
              sentimentTrend: brief.sentimentTrend?.length
                ? brief.sentimentTrend
                : brief.sentiment_trend?.length
                  ? brief.sentiment_trend
                  : generateMockSentimentTrend(),
              lastUpdated: brief.lastUpdated || brief.last_updated || new Date().toISOString()
            }
          })
          
          return NextResponse.json({
            briefs: transformedBriefs,
            lastUpdated: data.generated_at || new Date().toISOString(),
            source: data.source || "python_backend"
          })
        }
      } catch (pythonError) {
        console.warn("Python backend unavailable, falling back to mock data:", pythonError)
        // Fall through to mock data
      }
    }
    
    // Fallback to mock data
    await new Promise(resolve => setTimeout(resolve, 1200)) // Simulate processing delay
    
    const briefs = getAtRiskBriefs(limit)
    
    return NextResponse.json({
      briefs,
      lastUpdated: new Date().toISOString(),
      source: "mock_data"
    })
    
  } catch (error) {
    console.error("Error in churn-risk route:", error)
    
    // Emergency fallback
    const briefs = getAtRiskBriefs(5)
    
    return NextResponse.json({
      briefs,
      lastUpdated: new Date().toISOString(),
      source: "mock_data_fallback",
      error: error instanceof Error ? error.message : "Unknown error"
    }, { status: 200 }) // Still return 200 to keep frontend working
  }
}

// Helper to generate mock sentiment trend data
function generateMockSentimentTrend() {
  const points = []
  const now = new Date()
  let value = 0.3
  
  for (let i = 29; i >= 0; i--) {
    const date = new Date(now)
    date.setDate(date.getDate() - i)
    
    const change = (Math.random() - 0.5) * 0.15
    const trend = -0.01 // Slightly declining
    value = Math.max(-1, Math.min(1, value + change + trend))
    
    points.push({
      date: date.toISOString().split("T")[0],
      sentiment: Math.round(value * 100) / 100
    })
  }
  
  return points
}
