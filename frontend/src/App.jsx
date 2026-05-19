import { useState } from 'react'
import { AppShell, PageContainer } from './components/Layout'
import { ToastContainer } from './components/UI'
import { useToast } from './hooks/useToast'

import AuditPage    from './pages/AuditPage'
import CrossPage    from './pages/CrossPage'
import BatchPage    from './pages/BatchPage'
import HerbsPage    from './pages/HerbsPage'
import { RulesPage, StatsPage, HelpPage } from './pages/RulesStatsHelpPage'

// 可视化页面（内嵌 iframe 指向独立 HTML）
function VisualizerPage() {
  return (
    <div style={{ flex:1, display:'flex', flexDirection:'column', gap:12, height:'100%' }}>
      <div style={{ background:'var(--card)', border:'1px solid var(--card-border)', borderRadius:'var(--radius-lg)', overflow:'hidden', flex:1, minHeight:560 }}>
        <div style={{ padding:'13px 20px', borderBottom:'1px solid var(--divider)', display:'flex', alignItems:'center', gap:9 }}>
          <span>🔬</span>
          <span style={{ fontFamily:'var(--font-serif)', fontSize:14, fontWeight:600 }}>Rete 引擎节点激活可视化</span>
          <span style={{ fontSize:12, color:'var(--ink-faint)', marginLeft:'auto' }}>
            在单处方/跨处方页面完成审核后，节点激活结果会在此展示
          </span>
        </div>
        <div style={{ padding:20, color:'var(--ink-faint)', fontSize:13 }}>
          <p style={{ marginBottom:10 }}>可视化功能已集成在审核结果面板的「规则推理链」中。</p>
          <p>如需独立的网络拓扑图，请打开 <code>rete_visualizer_v2.html</code>（需同时启动后端）。</p>
        </div>
      </div>
    </div>
  )
}

// 全局会话统计
function useSessionStats() {
  const [stats, setStats] = useState({ total:0, ok:0, warn:0, crit:0 })

  function record(result) {
    if (!result) return
    setStats(prev => ({
      total: prev.total + 1,
      ok:    prev.ok   + (result.status === 'ok'       ? 1 : 0),
      warn:  prev.warn + (result.status === 'warning'   ? 1 : 0),
      crit:  prev.crit + (result.status === 'critical'  ? 1 : 0),
    }))
  }

  return { stats, record }
}

export default function App() {
  const [page, setPage]         = useState('audit')
  const { toasts, toast }       = useToast()
  const { stats, record }       = useSessionStats()

  const pages = {
    audit:      <AuditPage  toast={toast} onResult={record} />,
    cross:      <CrossPage  toast={toast} />,
    batch:      <BatchPage  toast={toast} />,
    herbs:      <HerbsPage />,
    rules:      <RulesPage />,
    stats:      <StatsPage sessionStats={stats} />,
    visualizer: <VisualizerPage />,
    help:       <HelpPage />,
  }

  return (
    <>
      <AppShell currentPage={page} onNavigate={setPage}>
        <PageContainer>
          {pages[page] || pages.audit}
        </PageContainer>
      </AppShell>
      <ToastContainer toasts={toasts} />
    </>
  )
}
