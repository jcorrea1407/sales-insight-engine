import { NextRequest, NextResponse } from "next/server"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

interface EmailPayload {
  recipient: string
  subject: string
  message: string
  customerId: string
  briefId?: string
}

export async function POST(request: NextRequest) {
  try {
    const payload: EmailPayload = await request.json()
    
    // Validate required fields
    if (!payload.recipient || !payload.subject || !payload.message) {
      return NextResponse.json(
        { error: "Missing required fields: recipient, subject, or message" },
        { status: 400 }
      )
    }
    
    // Validate email format
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    if (!emailRegex.test(payload.recipient)) {
      return NextResponse.json(
        { error: "Invalid email address" },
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
          channels: ["email"],
          message: payload.message
        })
      })
      
      if (pythonResponse.ok) {
        const data = await pythonResponse.json()
        
        // Transform Python backend response
        if (data.results?.email?.success) {
          return NextResponse.json({
            success: true,
            messageId: data.results.email.message_id || `email_${Date.now()}`,
            message: "Email sent successfully via Python backend",
            backend: "python"
          })
        }
      }
    } catch (pythonError) {
      console.warn("Python backend unavailable for outreach, using mock:", pythonError)
      // Fall through to mock implementation
    }
    
    // Fallback mock implementation
    await new Promise(resolve => setTimeout(resolve, 1000))
    
    // Log the email for demo purposes
    console.log("[ASIE] Email sent (mock):", {
      to: payload.recipient,
      subject: payload.subject,
      customerId: payload.customerId,
      timestamp: new Date().toISOString()
    })
    
    return NextResponse.json({
      success: true,
      messageId: `email_${Date.now()}`,
      message: "Email sent successfully (mock)",
      backend: "mock"
    })
    
  } catch (error) {
    console.error("Error in email outreach:", error)
    return NextResponse.json(
      { error: "Failed to send email", details: error instanceof Error ? error.message : "Unknown error" },
      { status: 500 }
    )
  }
}
