// Uses skill: asie-frontend
'use client'

import { useState } from 'react'
import { Activity, BarChart3, Shield } from 'lucide-react'
import { ThemeToggle } from '@/components/theme-toggle'
import { QueryInterface } from '@/components/command-center/query-interface'
import { ChurnRiskFeed } from '@/components/command-center/churn-risk-feed'
import { OutreachModal } from '@/components/command-center/outreach-modal'
import { OutreachHistory } from '@/components/command-center/outreach-history'
import type { ChurnBrief } from '@/lib/types'

export default function CommandCenter() {
  const [selectedBrief, setSelectedBrief] = useState<ChurnBrief | null>(null)
  const [isOutreachModalOpen, setIsOutreachModalOpen] = useState(false)
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0)

  const handleOutreach = (brief: ChurnBrief) => {
    setSelectedBrief(brief)
    setIsOutreachModalOpen(true)
  }

  const handleCloseOutreach = () => {
    setIsOutreachModalOpen(false)
    setTimeout(() => setSelectedBrief(null), 200)
  }

  const handleOutreachSuccess = () => {
    setHistoryRefreshKey((k) => k + 1)
  }

  return (
    <div className='min-h-screen bg-background'>
      {/* Header */}
      <header className='sticky top-0 z-40 border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60'>
        <div className='container mx-auto px-4 sm:px-6 lg:px-8'>
          <div className='flex h-16 items-center justify-between'>
            <div className='flex items-center gap-3'>
              <div className='flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600'>
                <Shield className='h-5 w-5 text-white' />
              </div>
              <div>
                <h1 className='text-lg font-semibold text-foreground'>Sales Insight Engine</h1>
                <p className='text-xs text-muted-foreground'>Executive Command Center</p>
              </div>
            </div>

            <div className='flex items-center gap-4'>
              <div className='hidden sm:flex items-center gap-6 text-sm'>
                <div className='flex items-center gap-2'>
                  <Activity className='h-4 w-4 text-emerald-400' />
                  <span className='text-muted-foreground'>System Status:</span>
                  <span className='text-emerald-400 font-medium'>Operational</span>
                </div>
                <div className='flex items-center gap-2'>
                  <BarChart3 className='h-4 w-4 text-blue-400' />
                  <span className='text-muted-foreground'>Last Sync:</span>
                  <span className='text-foreground font-medium'>Just now</span>
                </div>
              </div>
              <ThemeToggle />
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className='container mx-auto px-4 sm:px-6 lg:px-8 py-6'>
        <div className='grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-8rem)]'>
          {/* Left Column: AI Query Interface */}
          <div className='h-full min-h-[500px]'>
            <QueryInterface />
          </div>

          {/* Right Column: Churn Risk Feed + Outreach History */}
          <div className='flex flex-col gap-4 h-full min-h-[500px]'>
            <div className='flex-1 min-h-0'>
              <ChurnRiskFeed onOutreach={handleOutreach} />
            </div>
            <OutreachHistory refreshTrigger={historyRefreshKey} />
          </div>
        </div>
      </main>

      {/* Outreach Modal */}
      <OutreachModal
        brief={selectedBrief}
        isOpen={isOutreachModalOpen}
        onClose={handleCloseOutreach}
        onSuccess={handleOutreachSuccess}
      />
    </div>
  )
}
