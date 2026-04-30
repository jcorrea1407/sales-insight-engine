import { NextResponse } from "next/server"

const PYTHON_BACKEND_URL = process.env.PYTHON_BACKEND_URL || "http://localhost:8000"

export async function GET() {
  try {
    const pythonRes = await fetch(`${PYTHON_BACKEND_URL}/api/notify/history?limit=20`, {
      cache: "no-store",
    })

    if (pythonRes.ok) {
      return NextResponse.json(await pythonRes.json())
    }
  } catch {
    console.warn("[ASIE] /api/notify/history: Python backend unreachable")
  }

  return NextResponse.json({ entries: [], total: 0 })
}
