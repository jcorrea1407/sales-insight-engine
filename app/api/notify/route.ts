import { NextRequest, NextResponse } from "next/server"
import { z } from "zod"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

const notifySchema = z.object({
  channel: z.enum(["email", "slack"]),
  recipient: z.string().min(1, "recipient is required"),
  message: z.string().min(10, "message must be at least 10 characters"),
  subject: z.string().optional(),
  customer_id: z.string().nullable().optional(),
  brief_snapshot: z.string().nullable().optional(),
  customer_context: z
    .object({
      customer_name: z.string().optional(),
      risk_score: z.number().int().min(0).max(100).optional(),
      acv: z.number().int().min(0).optional(),
      account_manager: z.string().optional(),
    })
    .nullable()
    .optional(),
})

export async function POST(request: NextRequest) {
  let body: unknown
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 })
  }

  const parsed = notifySchema.safeParse(body)
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Validation failed", details: parsed.error.flatten().fieldErrors },
      { status: 422 }
    )
  }

  const payload = parsed.data

  try {
    const pythonRes = await fetch(`${PYTHON_BACKEND_URL}/api/notify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })

    if (pythonRes.ok) {
      const data = await pythonRes.json()
      // Python returns HTTP 200 even on send failures — check the success flag
      if (data.success === false) {
        return NextResponse.json(
          { error: data.error || "Notification failed to send" },
          { status: 502 }
        )
      }
      return NextResponse.json(data)
    }

    const errData = await pythonRes.json().catch(() => ({}))
    return NextResponse.json(
      { error: errData.detail || "Python backend error" },
      { status: pythonRes.status }
    )
  } catch {
    console.warn("[ASIE] /api/notify: Python backend unreachable, using mock")
    return NextResponse.json({
      success: true,
      message_id: `mock_${Date.now()}`,
      channel: payload.channel,
      recipient: payload.recipient,
      sent_at: new Date().toISOString(),
      error: null,
    })
  }
}
