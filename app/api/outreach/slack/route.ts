import { NextRequest, NextResponse } from "next/server"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

interface SlackPayload {
  channel: string
  message: string
  customerId: string
  briefId?: string
}

export async function POST(request: NextRequest) {
  try {
    const payload: SlackPayload = await request.json()
    
    // Validate required fields
    if (!payload.channel || !payload.message) {
      return NextResponse.json(
        { error: "Missing required fields: channel or message" },
        { status: 400 }
      )
    }
    
    // Validate channel format
    if (!payload.channel.startsWith("#") && !payload.channel.startsWith("@")) {
      return NextResponse.json(
        { error: "Channel must start with # or @" },
        { status: 400 }
      )
    }
    
    // Try to use Python backend for outreach if available
    try {
      const pythonResponse = await fetch(`${PYTHON_BACKEND_URL}/api/outreach/send`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          brief_id: payload.briefId || `brief_${Date.now()}`,
          channels: ["slack"],
          message: payload.message
        })
      })
      
      if (pythonResponse.ok) {
        const data = await pythonResponse.json()
        
        // Transform Python backend response
        if (data.results?.slack?.success) {
          return NextResponse.json({
            success: true,
            messageId: data.results.slack.message_id || `slack_${Date.now()}`,
            message: "Message posted to Slack successfully via Python backend",
            backend: "python"
          })
        }
      }
    } catch (pythonError) {
      console.warn("Python backend unavailable for outreach, using mock:", pythonError)
      // Fall through to mock implementation
    }
    
    // Fallback mock implementation
    await new Promise(resolve => setTimeout(resolve, 800))
    
    // Log the Slack message for demo purposes
    console.log("[ASIE] Slack message sent (mock):", {
      channel: payload.channel,
      customerId: payload.customerId,
      timestamp: new Date().toISOString()
    })
    
    return NextResponse.json({
      success: true,
      messageId: `slack_${Date.now()}`,
      message: "Message posted to Slack successfully (mock)",
      backend: "mock"
    })
    
  } catch (error) {
    console.error("Error in Slack outreach:", error)
    return NextResponse.json(
      { error: "Failed to send Slack message", details: error instanceof Error ? error.message : "Unknown error" },
      { status: 500 }
    )
  }
}
