import { NextRequest } from "next/server"
import type { AgentMessage, ToolStatus, ToolName } from "@/lib/types"
import { mockCustomers, mockChurnBriefs, getTicketsForCustomer } from "@/lib/mock-data"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

// Simulated delay helper for fallback
const delay = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

// Fallback mock implementation
async function* simulateAgentExecution(query: string): AsyncGenerator<AgentMessage> {
  const lowerQuery = query.toLowerCase()
  
  // Determine which tools to "use" based on query
  const toolsToUse: ToolName[] = []
  
  if (lowerQuery.includes("churn") || lowerQuery.includes("risk") || lowerQuery.includes("customer")) {
    toolsToUse.push("querying_sql")
  }
  if (lowerQuery.includes("sentiment") || lowerQuery.includes("feeling") || lowerQuery.includes("complaint")) {
    toolsToUse.push("analyzing_sentiment")
  }
  if (lowerQuery.includes("transcript") || lowerQuery.includes("call") || lowerQuery.includes("said")) {
    toolsToUse.push("searching_transcripts")
  }
  if (lowerQuery.includes("acme") || lowerQuery.includes("techventure") || lowerQuery.includes("finance")) {
    toolsToUse.push("fetching_customer_data")
  }
  
  // Always include at least one tool
  if (toolsToUse.length === 0) {
    toolsToUse.push("querying_sql")
  }
  
  // Add brief generation at the end
  toolsToUse.push("generating_brief")
  
  // Emit tool status updates
  for (const toolName of toolsToUse) {
    const toolStatus: ToolStatus = {
      name: toolName,
      displayName: getToolDisplayName(toolName),
      status: "running",
      timestamp: Date.now()
    }

    yield { type: "tool_status", toolStatus, content: null }
    await delay(800 + Math.random() * 600)

    yield {
      type: "tool_status",
      toolStatus: { ...toolStatus, status: "complete" },
      content: null
    }
    await delay(200)
  }

  // Generate response based on query
  const response = generateResponse(query)

  // Stream the response in chunks
  const words = response.split(" ")
  let buffer = ""

  for (let i = 0; i < words.length; i++) {
    buffer += words[i] + " "

    if (i % 5 === 4 || i === words.length - 1) {
      yield { type: "content", content: buffer, toolStatus: null }
      buffer = ""
      await delay(50)
    }
  }

  yield { type: "complete", content: null, toolStatus: null }
}

function getToolDisplayName(name: ToolName): string {
  const names: Record<ToolName, string> = {
    querying_sql: "Querying SQL",
    searching_transcripts: "Searching Transcripts",
    analyzing_sentiment: "Analyzing Sentiment",
    generating_brief: "Generating Brief",
    fetching_customer_data: "Fetching Customer Data",
    // Python backend tool names
    get_customer_metrics: "Querying SQL Metrics",
    search_customer_history: "Searching Customer History",
    generate_insights: "Generating Insights"
  }
  return names[name]
}

function generateResponse(query: string): string {
  const lowerQuery = query.toLowerCase()
  
  // Check for specific customer queries
  if (lowerQuery.includes("acme")) {
    const brief = mockChurnBriefs.find(b => b.customer.name.includes("Acme"))
    if (brief) {
      return `### Acme Corporation Analysis

**Current Status:** At Risk (${brief.riskScore}% churn probability)

**Key Findings:**
${brief.triggers.map(t => `- ${t}`).join("\n")}

**Sentiment Trend:** Declining over the past 30 days, primarily driven by platform stability concerns and API limitations.

**Recommended Actions:**
${brief.recommendation}

**Contract Details:** $${(brief.customer.acv / 1000).toFixed(0)}K ACV, renewal in 88 days.`
    }
  }
  
  // Churn/risk queries
  if (lowerQuery.includes("churn") || lowerQuery.includes("risk") || lowerQuery.includes("likely to churn")) {
    const atRisk = mockChurnBriefs.slice(0, 5)
    const totalACV = atRisk.reduce((sum, b) => sum + b.customer.acv, 0)
    
    return `### Churn Risk Analysis

Based on my analysis of customer data, support tickets, and sentiment trends, here are the **top 5 accounts most likely to churn**:

| Rank | Customer | Risk Score | ACV | Key Concern |
|------|----------|------------|-----|-------------|
${atRisk.map((b, i) => `| ${i + 1} | ${b.customer.name} | ${b.riskScore}% | $${(b.customer.acv / 1000).toFixed(0)}K | ${b.triggers[0]} |`).join("\n")}

**Total At-Risk ACV:** $${(totalACV / 1000000).toFixed(2)}M

**Priority Recommendation:** Focus immediate attention on **${atRisk[0].customer.name}** which has the highest risk score (${atRisk[0].riskScore}%) and contract renewal in just 32 days.`
  }
  
  // Complaint queries
  if (lowerQuery.includes("complaint") || lowerQuery.includes("issue") || lowerQuery.includes("problem")) {
    const allTickets = mockCustomers.flatMap(c => getTicketsForCustomer(c.id))
    const complaints = allTickets.filter(t => t.sentiment < -0.3)
    
    return `### Common Complaints Analysis

After analyzing **${allTickets.length} support tickets** across all accounts, I identified **${complaints.length} negative sentiment interactions**. Here are the most common themes:

**Top Issues:**
1. **Platform Stability** - Multiple reports of downtime affecting production environments
2. **Support Response Time** - Customers frustrated with slow ticket resolution
3. **Integration Problems** - Salesforce and other third-party integrations breaking
4. **Compliance Concerns** - Audit trail gaps and regulatory requirements not met
5. **Pricing & Value** - Contract renewal pricing perceived as too high

**Accounts Most Affected:**
- FinanceFirst Bank (3 critical complaints this week)
- TechVenture Labs (security vulnerability unresolved)
- Acme Corporation (production downtime incident)

**Suggested Action:** Prioritize engineering resources on stability and integration fixes. Consider proactive outreach to top complainants.`
  }
  
  // Default response
  return `### Query Analysis

I analyzed your question against our customer database, support tickets, and recent interactions.

**Summary:** Based on current data, there are **${mockChurnBriefs.length} accounts flagged as at-risk** with a combined ACV of **$${(mockChurnBriefs.reduce((s, b) => s + b.customer.acv, 0) / 1000000).toFixed(2)}M**.

**Key Insights:**
- Average sentiment across at-risk accounts is trending downward
- Most common triggers are product issues and pricing concerns
- 3 accounts have contracts expiring within 60 days

Would you like me to dive deeper into any specific account or provide more details on a particular metric?`
}

function streamBackendError(message: string): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream({
    start(controller) {
      const errorFrame: AgentMessage = { type: "content", content: `**Error:** ${message}`, toolStatus: null }
      controller.enqueue(encoder.encode(`data: ${JSON.stringify(errorFrame)}\n\n`))
      const completeFrame: AgentMessage = { type: "complete", content: null, toolStatus: null }
      controller.enqueue(encoder.encode(`data: ${JSON.stringify(completeFrame)}\n\n`))
      controller.close()
    }
  })
  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive"
    }
  })
}

export async function POST(request: NextRequest) {
  let query = ""
  try {
    const body = await request.json()
    const { customer_id, stream = true } = body
    query = body.query ?? ""
    
    if (!query || typeof query !== "string") {
      return new Response(JSON.stringify({ error: "Query is required" }), {
        status: 400,
        headers: { "Content-Type": "application/json" }
      })
    }

    console.log("DEBUG: Frontend Sending Query:", query);

    // Forward the request to the Python backend
    const pythonResponse = await fetch(`${PYTHON_BACKEND_URL}/api/agent/query`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        query,
        customer_id,
        stream
      })
    })

    if (!pythonResponse.ok) {
      const errorText = await pythonResponse.text()
      console.error(`Python backend error (${pythonResponse.status}):`, errorText)
      return streamBackendError(
        `Python backend returned HTTP ${pythonResponse.status}. Check the server logs for details.`
      )
    }

    // If streaming is requested, pipe the response
    if (stream) {
      console.log("DEBUG: Streaming response from Python backend");
      return new Response(pythonResponse.body, {
        headers: {
          "Content-Type": "text/event-stream",
          "Cache-Control": "no-cache",
          "Connection": "keep-alive"
        }
      })
    } else {
      // For non-streaming responses
      const data = await pythonResponse.json()
      console.log("DEBUG: Frontend Received:", data);
      return new Response(JSON.stringify(data), {
        headers: { "Content-Type": "application/json" }
      })
    }
  } catch (error) {
    console.error("Error in agent route:", error)
    const isConnRefused =
      error instanceof Error &&
      (error.message.includes("ECONNREFUSED") || error.message.includes("fetch failed"))
    const msg = isConnRefused
      ? "Python backend is unavailable. Start it with: `python server.py`"
      : `Agent error: ${error instanceof Error ? error.message : "Unknown error"}`
    return streamBackendError(msg)
  }
}

// Fallback mock response when Python backend is unavailable
async function handleMockResponse(query: string): Promise<Response> {
  const encoder = new TextEncoder()
  const stream = new ReadableStream({
    async start(controller) {
      try {
        for await (const message of simulateAgentExecution(query)) {
          const data = `data: ${JSON.stringify(message)}\n\n`
          controller.enqueue(encoder.encode(data))
        }
        controller.close()
      } catch (error) {
        const errorMessage = {
          type: "error",
          content: error instanceof Error ? error.message : "An error occurred"
        }
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(errorMessage)}\n\n`))
        controller.close()
      }
    }
  })

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive"
    }
  })
}
