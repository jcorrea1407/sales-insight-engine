"use client"

import { useState, useEffect } from "react"
import { toast } from "sonner"
import { Mail, MessageSquare, Send, Loader2, Check, AlertCircle } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import type { ChurnBrief } from "@/lib/types"

interface OutreachModalProps {
  brief: ChurnBrief | null
  isOpen: boolean
  onClose: () => void
  onSuccess?: () => void
}

type OutreachType = "email" | "slack"
type SendStatus = "idle" | "sending" | "success" | "error"

export function OutreachModal({ brief, isOpen, onClose, onSuccess }: OutreachModalProps) {
  const [outreachType, setOutreachType] = useState<OutreachType>("email")
  const [emailTo, setEmailTo] = useState("")
  const [emailSubject, setEmailSubject] = useState("")
  const [message, setMessage] = useState("")
  const [slackChannel, setSlackChannel] = useState("#sales-insight-engine")
  const [sendStatus, setSendStatus] = useState<SendStatus>("idle")
  const [error, setError] = useState<string | null>(null)

  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTo.trim())

  // Generate draft message when brief changes
  useEffect(() => {
    if (brief) {
      const { customer, riskScore, recommendation } = brief

      setEmailTo(customer.accountManager.email ?? "")
      setEmailSubject(`Action Required: ${customer.name} - ${riskScore}% Churn Risk`)
      
      const draft = `Hi ${customer.accountManager.name.split(" ")[0]},

I wanted to bring an urgent matter to your attention regarding ${customer.name}.

**Risk Assessment:** ${riskScore}% churn probability

**Key Concerns:**
${brief.triggers.map(t => `- ${t}`).join("\n")}

**Recommended Action:**
${recommendation}

This account represents $${(customer.acv / 1000).toFixed(0)}K in ACV with contract renewal in ${Math.ceil((new Date(customer.contractEndDate).getTime() - Date.now()) / (1000 * 60 * 60 * 24))} days.

Please prioritize outreach to this account. Let me know if you need additional context or support.

Best regards`

      setMessage(draft)
    }
  }, [brief])

  // Reset state when modal closes
  useEffect(() => {
    if (!isOpen) {
      setSendStatus("idle")
      setError(null)
      setEmailTo("")
    }
  }, [isOpen])

  const handleSend = async () => {
    if (!brief) return

    setSendStatus("sending")
    setError(null)

    try {
      const recipient = outreachType === "email" ? emailTo.trim() : slackChannel
      const payload = {
        channel: outreachType,
        recipient,
        message: outreachType === "slack" ? `*${emailSubject}*\n\n${message}` : message,
        subject: emailSubject,
        customer_id: brief.customerId,
        brief_snapshot: `${brief.riskScore}% churn risk - ${brief.recommendation}`,
        customer_context: {
          customer_name: brief.customer.name,
          risk_score: brief.riskScore,
          acv: brief.customer.acv,
          account_manager: brief.customer.accountManager.name,
        },
      }

      const res = await fetch("/api/notify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })

      if (!res.ok) {
        const data = await res.json()
        throw new Error(data.error || "Failed to send message")
      }

      setSendStatus("success")
      toast.success(
        outreachType === "email"
          ? `Email sent to ${recipient}`
          : `Slack message sent to ${recipient}`
      )
      onSuccess?.()

      setTimeout(() => {
        onClose()
      }, 1500)
    } catch (err) {
      setSendStatus("error")
      const msg = err instanceof Error ? err.message : "An error occurred"
      setError(msg)
      toast.error(msg)
    }
  }

  if (!brief) return null

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-[600px] bg-card">
        <DialogHeader>
          <DialogTitle className="text-foreground">Send to Account Manager</DialogTitle>
          <DialogDescription>
            Draft a message for {brief.customer.accountManager.name} about {brief.customer.name}
          </DialogDescription>
        </DialogHeader>

        <Tabs value={outreachType} onValueChange={(v) => setOutreachType(v as OutreachType)}>
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="email" className="gap-2">
              <Mail className="h-4 w-4" />
              Email
            </TabsTrigger>
            <TabsTrigger value="slack" className="gap-2">
              <MessageSquare className="h-4 w-4" />
              Slack
            </TabsTrigger>
          </TabsList>

          <TabsContent value="email" className="space-y-4 mt-4">
            <div className="space-y-2">
              <Label htmlFor="email-to">
                To
                {!emailValid && emailTo.length > 0 && (
                  <span className="ml-2 text-xs text-red-400">Invalid email</span>
                )}
                {emailTo.length === 0 && (
                  <span className="ml-2 text-xs text-amber-400">Required</span>
                )}
              </Label>
              <Input
                id="email-to"
                type="email"
                value={emailTo}
                onChange={(e) => setEmailTo(e.target.value)}
                placeholder="account.manager@company.com"
                className={
                  emailTo.length > 0 && !emailValid
                    ? "border-red-500/50 focus-visible:ring-red-500/50"
                    : ""
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="email-subject">Subject</Label>
              <Input
                id="email-subject"
                value={emailSubject}
                onChange={(e) => setEmailSubject(e.target.value)}
                placeholder="Email subject..."
              />
            </div>
          </TabsContent>

          <TabsContent value="slack" className="space-y-4 mt-4">
            <div className="space-y-2">
              <Label htmlFor="slack-channel">Channel</Label>
              <Input
                id="slack-channel"
                value={slackChannel}
                onChange={(e) => setSlackChannel(e.target.value)}
                placeholder="#channel-name"
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Message will also mention @{brief.customer.accountManager.name.toLowerCase().replace(" ", ".")}
            </p>
          </TabsContent>
        </Tabs>

        <div className="space-y-2">
          <Label htmlFor="message">Message</Label>
          <Textarea
            id="message"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Type your message..."
            className="min-h-[200px] font-mono text-sm"
          />
        </div>

        {error && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
            <AlertCircle className="h-4 w-4 flex-shrink-0" />
            {error}
          </div>
        )}

        {sendStatus === "success" && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-sm">
            <Check className="h-4 w-4 flex-shrink-0" />
            Message sent successfully!
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={sendStatus === "sending"}>
            Cancel
          </Button>
          <Button
            onClick={handleSend}
            disabled={
              sendStatus === "sending" ||
              sendStatus === "success" ||
              (outreachType === "email" && !emailValid)
            }
            className="bg-blue-600 hover:bg-blue-700 text-white"
          >
            {sendStatus === "sending" ? (
              <>
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                Sending...
              </>
            ) : sendStatus === "success" ? (
              <>
                <Check className="h-4 w-4 mr-2" />
                Sent!
              </>
            ) : (
              <>
                <Send className="h-4 w-4 mr-2" />
                Send {outreachType === "email" ? "Email" : "to Slack"}
              </>
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
