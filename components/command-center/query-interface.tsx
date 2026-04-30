"use client"

import { useState, useCallback, useRef, useEffect } from "react"
import { motion, AnimatePresence } from "framer-motion"
import { Send, Sparkles, RotateCcw, User } from "lucide-react"
import ReactMarkdown from "react-markdown"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { ToolStatusList } from "./tool-status-chip"
import type { ToolStatus, AgentMessage } from "@/lib/types"

interface ChatMessage {
  id: string
  role: "user" | "assistant"
  content: string
}

const exampleQueries = [
  "Which customers are most likely to churn this quarter?",
  "What are the common complaints from at-risk accounts?",
  "Show me customers with declining sentiment trends",
]

export function QueryInterface() {
  const [query, setQuery] = useState("")
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [activeTools, setActiveTools] = useState<ToolStatus[]>([])
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // Scroll to bottom whenever messages or tool chips change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, activeTools])

  const handleSubmit = useCallback(async () => {
    const trimmed = query.trim()
    if (!trimmed || isLoading) return

    // Add user bubble and clear input immediately
    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: "user", content: trimmed }
    const assistantId = `a-${Date.now()}`
    setMessages(prev => [...prev, userMsg, { id: assistantId, role: "assistant", content: "" }])
    setQuery("")
    setActiveTools([])
    setError(null)
    setIsLoading(true)

    const controller = new AbortController()
    const timeoutId = setTimeout(() => controller.abort(), 120000)

    try {
      const res = await fetch("/api/agent/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: trimmed }),
        signal: controller.signal,
      })

      if (!res.ok) {
        const errorText = await res.text()
        throw new Error(`Failed to process query: ${res.status} ${errorText.slice(0, 100)}`)
      }

      const reader = res.body?.getReader()
      const decoder = new TextDecoder()

      if (!reader) throw new Error("No response stream")

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        const chunk = decoder.decode(value)
        const lines = chunk.split("\n")

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue
          const jsonStr = line.slice(6).trim()
          if (!jsonStr) continue

          try {
            const data: AgentMessage = JSON.parse(jsonStr)

            if (data.type === "tool_status" && data.toolStatus !== null) {
              setActiveTools(prev => {
                const existing = prev.findIndex(t => t.name === data.toolStatus!.name)
                if (existing >= 0) {
                  const updated = [...prev]
                  updated[existing] = data.toolStatus!
                  return updated
                }
                return [...prev, data.toolStatus!]
              })
            } else if (data.type === "content" && data.content) {
              setMessages(prev =>
                prev.map(m =>
                  m.id === assistantId ? { ...m, content: m.content + data.content } : m
                )
              )
            } else if (data.type === "error") {
              setError(data.content ?? "An error occurred")
            }
          } catch {
            // skip malformed SSE lines
          }
        }
      }
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        setError("Request timed out after 120 seconds.")
      } else {
        setError(err instanceof Error ? err.message : "An error occurred")
      }
      // Remove the empty assistant bubble on hard failure
      setMessages(prev => prev.filter(m => m.id !== assistantId || m.content !== ""))
    } finally {
      clearTimeout(timeoutId)
      setIsLoading(false)
    }
  }, [query, isLoading])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleReset = () => {
    setQuery("")
    setMessages([])
    setActiveTools([])
    setError(null)
  }

  return (
    <div className="flex flex-col h-full bg-card rounded-xl border border-border overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-border">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500/20">
            <Sparkles className="h-5 w-5 text-blue-400" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">AI Assistant</h2>
            <p className="text-xs text-muted-foreground">Ask questions about your customers</p>
          </div>
        </div>
        {messages.length > 0 && (
          <Button variant="ghost" size="sm" onClick={handleReset} className="text-muted-foreground">
            <RotateCcw className="h-4 w-4 mr-2" />
            Reset
          </Button>
        )}
      </div>

      {/* Conversation area */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4 min-h-[200px]">
        {/* Empty state */}
        {messages.length === 0 && !isLoading && !error && (
          <div className="h-full flex flex-col items-center justify-center text-center pt-8">
            <p className="text-muted-foreground text-sm mb-4">Try asking a question like:</p>
            <div className="flex flex-wrap gap-2 justify-center max-w-md">
              {exampleQueries.map((example, i) => (
                <button
                  key={i}
                  onClick={() => setQuery(example)}
                  className="text-xs px-3 py-1.5 rounded-full bg-muted hover:bg-muted/80 text-muted-foreground hover:text-foreground transition-colors"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Message bubbles */}
        <AnimatePresence initial={false}>
          {messages.map((msg) => (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.18 }}
              className={`flex items-end gap-2 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              {/* Assistant avatar */}
              {msg.role === "assistant" && (
                <div className="flex-shrink-0 flex h-7 w-7 items-center justify-center rounded-full bg-blue-500/20 mb-0.5">
                  <Sparkles className="h-3.5 w-3.5 text-blue-400" />
                </div>
              )}

              <div
                className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                  msg.role === "user"
                    ? "bg-blue-600 text-white rounded-br-sm"
                    : "bg-muted text-foreground/90 rounded-bl-sm"
                }`}
              >
                {msg.role === "user" ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : msg.content ? (
                  <ReactMarkdown
                    components={{
                      p: ({ children }) => <p className="mb-2 last:mb-0 leading-relaxed">{children}</p>,
                      strong: ({ children }) => <strong className="font-semibold text-foreground">{children}</strong>,
                      ul: ({ children }) => <ul className="list-disc list-inside space-y-0.5 mb-2">{children}</ul>,
                      li: ({ children }) => <li className="text-foreground/90">{children}</li>,
                      h3: ({ children }) => <h3 className="font-semibold text-foreground text-base mt-3 mb-1">{children}</h3>,
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                ) : (
                  /* Typing indicator while assistant bubble is empty */
                  <motion.div
                    className="flex gap-1 items-center py-0.5"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                  >
                    {[0, 1, 2].map((i) => (
                      <motion.span
                        key={i}
                        className="block h-1.5 w-1.5 rounded-full bg-muted-foreground/60"
                        animate={{ y: [0, -4, 0] }}
                        transition={{ duration: 0.6, repeat: Infinity, delay: i * 0.15 }}
                      />
                    ))}
                  </motion.div>
                )}
              </div>

              {/* User avatar */}
              {msg.role === "user" && (
                <div className="flex-shrink-0 flex h-7 w-7 items-center justify-center rounded-full bg-blue-600 mb-0.5">
                  <User className="h-3.5 w-3.5 text-white" />
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>

        {/* Tool status chips — shown inline below the assistant bubble while loading */}
        <AnimatePresence>
          {activeTools.length > 0 && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="pl-9"
            >
              <ToolStatusList tools={activeTools} />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Error message */}
        <AnimatePresence>
          {error && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mx-2 p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm"
            >
              {error}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Scroll anchor */}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="p-4 border-t border-border bg-muted/20">
        <div className="flex gap-3">
          <Textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about customer health, churn risks, or specific accounts..."
            className="flex-1 min-h-[44px] max-h-[120px] resize-none bg-background border-border focus-visible:ring-blue-500/50"
            rows={1}
          />
          <Button
            onClick={handleSubmit}
            disabled={!query.trim() || isLoading}
            className="h-11 px-4 bg-blue-600 hover:bg-blue-700 text-white"
          >
            {isLoading ? (
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
              >
                <Sparkles className="h-4 w-4" />
              </motion.div>
            ) : (
              <Send className="h-4 w-4" />
            )}
          </Button>
        </div>
      </div>
    </div>
  )
}
