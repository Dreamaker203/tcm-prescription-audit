import { useState } from 'react'
import { Tag, SeverityTag, Empty } from '../UI'
import styles from './Audit.module.css'

// ── 风险等级映射（新后端用 safe/low/medium/high/critical）──
const LEVEL_TO_STATUS = {
  safe:     'ok',
  low:      'ok',
  medium:   'warning',
  high:     'warning',
  critical: 'critical',
}
const LEVEL_ICON  = { safe:'✅', low:'✅', medium:'⚠️', high:'⚠️', critical:'🚨' }
const LEVEL_LABEL = { safe:'审核通过', low:'低风险', medium:'中等风险', high:'高风险', critical:'危急风险' }

export function ResultPanel({ result, trace, loading }) {
  if (loading) return (
    <div className={styles.resultLoading}>
      <span className={styles.loadingSpinner} />
      <span>三层引擎推理中…</span>
    </div>
  )
  if (!result) return (
    <Empty icon="🏮" title="填写处方后提交审核" desc="结果将在此处展示" />
  )

  const r      = result
  const lvl    = r.final_risk_level || 'safe'
  const status = LEVEL_TO_STATUS[lvl] || 'ok'
  const statusClass = { ok: styles.statusOk, warning: styles.statusWarn, critical: styles.statusCrit }[status] || ''
  const icon   = LEVEL_ICON[lvl] || '📋'

  // 合并 Rete 问题 + 图谱标注问题
  const reteIssues  = r.rete_result?.issues || r.issues || []
  const graphIssues = r.graph_result?.inferred_issues?.filter(i => i.severity !== 'medium') || []
  const allIssues   = reteIssues

  const rete_total = r.rete_result?.total_issues ?? reteIssues.length

  return (
    <div className={styles.resultWrap}>

      {/* ── 状态栏 ── */}
      <div className={`${styles.statusBar} ${statusClass}`}>
        <span className={styles.statusIcon}>{icon}</span>
        <div style={{ flex:1 }}>
          <div className={`${styles.statusTitle} ${statusClass}`}>
            {LEVEL_LABEL[lvl]} · {r.summary?.split('，综合')[0] || (r.passed ? '处方审核通过' : '发现用药风险')}
          </div>
          <div className={styles.statusSub}>
            {rete_total} 条规则命中 · 风险分 {((r.final_risk_score || 0) * 100).toFixed(0)}% · {new Date().toLocaleTimeString()}
          </div>
        </div>
        <div className={styles.statusMeta}>
          <ScoreBadge score={r.final_risk_score || 0} level={lvl} />
        </div>
      </div>

      {/* ── ML 风险评分卡 ── */}
      {r.ml_prediction && <MLCard ml={r.ml_prediction} />}

      {/* ── Rete 规则问题 ── */}
      <div className={styles.issueList}>
        {!allIssues.length
          ? <div className={styles.passRow}>✓ Rete 规则引擎未发现配伍禁忌或剂量问题</div>
          : allIssues.map((iss, i) => <IssueCard key={i} issue={iss} />)
        }
      </div>

      {/* ── 知识图谱推理问题 ── */}
      {graphIssues.length > 0 && <GraphPanel issues={graphIssues} />}

      {/* ── UCB 动态重排序追踪 ── */}
      {trace?.ranking?.length > 0 && <UCBPanel ucb={trace} />}

    </div>
  )
}

// ── 风险分数徽章 ──────────────────────────────────────────
function ScoreBadge({ score, level }) {
  const color = { safe:'var(--pine)', low:'var(--pine)', medium:'var(--amber)', high:'var(--amber)', critical:'var(--cinnabar)' }[level] || 'var(--ink-faint)'
  return (
    <div style={{ textAlign:'center', lineHeight:1.2 }}>
      <div style={{ fontSize:20, fontWeight:700, color, fontFamily:'var(--font-mono)' }}>
        {(score * 100).toFixed(0)}
      </div>
      <div style={{ fontSize:10, color:'var(--ink-faint)' }}>风险分</div>
    </div>
  )
}

// ── ML 评分卡 ─────────────────────────────────────────────
function MLCard({ ml }) {
  const [open, setOpen] = useState(false)
  const bars = [
    { label:'配伍禁忌', key:'prob_forbidden',  color:'var(--cinnabar)' },
    { label:'毒性超量', key:'prob_toxic',       color:'var(--amber)' },
    { label:'妊娠风险', key:'prob_pregnancy',   color:'#9333ea' },
  ]
  return (
    <div style={{ borderTop:'1px solid var(--divider)', padding:'10px 14px' }}>
      <div
        style={{ display:'flex', alignItems:'center', gap:8, cursor:'pointer', fontSize:12.5, color:'var(--ink-mid)', marginBottom: open ? 10 : 0 }}
        onClick={() => setOpen(v => !v)}
      >
        <span style={{ fontSize:14 }}>🤖</span>
        <span style={{ fontWeight:500 }}>ML 多任务风险预测</span>
        <span style={{ fontSize:10, padding:'2px 7px', background:'var(--paper-warm)', borderRadius:10, color:'var(--ink-light)', marginLeft:2 }}>
          {ml.risk_level?.toUpperCase()} · 置信度 {((ml.confidence || 0) * 100).toFixed(0)}%
        </span>
        <span style={{ marginLeft:'auto', fontSize:11, color:'var(--ink-faint)', transition:'transform .2s', transform: open ? 'rotate(180deg)' : 'none' }}>▼</span>
      </div>
      {open && (
        <div style={{ display:'flex', flexDirection:'column', gap:7 }}>
          {bars.map(b => (
            <div key={b.key} style={{ display:'flex', alignItems:'center', gap:10, fontSize:12 }}>
              <span style={{ width:56, color:'var(--ink-light)', flexShrink:0 }}>{b.label}</span>
              <div style={{ flex:1, height:6, background:'var(--paper-deep)', borderRadius:3, overflow:'hidden' }}>
                <div style={{ width:`${((ml[b.key] || 0) * 100).toFixed(0)}%`, height:'100%', background: b.color, borderRadius:3, transition:'width .5s' }} />
              </div>
              <span style={{ width:36, textAlign:'right', fontFamily:'var(--font-mono)', color:'var(--ink-mid)' }}>
                {((ml[b.key] || 0) * 100).toFixed(0)}%
              </span>
            </div>
          ))}
          {ml.top_features?.length > 0 && (
            <div style={{ marginTop:6, paddingTop:6, borderTop:'1px solid var(--divider)' }}>
              <div style={{ fontSize:11, color:'var(--ink-faint)', marginBottom:5 }}>主要风险因子</div>
              <div style={{ display:'flex', flexWrap:'wrap', gap:5 }}>
                {ml.top_features.slice(0,5).map((f,i) => (
                  <span key={i} style={{ fontSize:11, padding:'2px 8px', background:'var(--paper-warm)', border:'1px solid var(--paper-deep)', borderRadius:10, color:'var(--ink-mid)' }}>
                    {f.description || f.feature}
                    <span style={{ color: f.direction === 'risk↑' ? 'var(--cinnabar)' : 'var(--pine)', marginLeft:3 }}>
                      {f.direction === 'risk↑' ? '↑' : '↓'}
                    </span>
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ── Issue 卡片（Rete 规则命中）────────────────────────────
function IssueCard({ issue: iss }) {
  const [open, setOpen] = useState(false)
  const sevClass = { critical: styles.issueCardCrit, high: styles.issueCardHigh, medium: styles.issueCardMed }[iss.severity] || ''
  const ruleName = iss.rule || iss.rule_name || ''
  const isGraph  = iss.source_layer === 'graph_reasoning'

  return (
    <div className={`${styles.issueCard} ${sevClass} ${open ? styles.issueOpen : ''}`}>
      <div className={styles.issueHeader} onClick={() => setOpen(v => !v)}>
        <SeverityTag severity={iss.severity} />
        {isGraph && <Tag type="graph">图谱推理</Tag>}
        <span className={styles.issueTitle}>{ruleName}</span>
        <span className={`${styles.issueChevron} ${open ? styles.chevronOpen : ''}`}>▼</span>
      </div>
      {open && (
        <div className={styles.issueDetail}>
          <Row label="问题"  value={iss.reason} />
          {iss.suggestion && <Row label="建议" value={iss.suggestion} />}
          {iss.source     && <Row label="来源" value={iss.source} faint />}
          {iss.reasoning_path?.length > 0 && (
            <Row label="推理路径" value={iss.reasoning_path[0]} mono />
          )}
          <Row label="置信度" value={`${((iss.confidence || 1) * 100).toFixed(0)}%`} mono />
        </div>
      )}
    </div>
  )
}

function Row({ label, value, faint, mono }) {
  return (
    <div className={styles.detailRow}>
      <span className={styles.detailLabel}>{label}：</span>
      <span style={{ color: faint ? 'var(--ink-faint)' : undefined, fontFamily: mono ? 'var(--font-mono)' : undefined, fontSize: mono ? 11.5 : undefined }}>
        {value}
      </span>
    </div>
  )
}

// ── 知识图谱推理问题面板 ──────────────────────────────────
function GraphPanel({ issues }) {
  const [show, setShow] = useState(true)
  return (
    <div style={{ borderTop:'1px solid var(--divider)' }}>
      <div
        style={{ display:'flex', alignItems:'center', gap:8, padding:'11px 14px', cursor:'pointer', fontSize:13, color:'var(--ink-mid)' }}
        onClick={() => setShow(v => !v)}
      >
        <span>🕸️</span>
        <span style={{ fontWeight:500 }}>知识图谱间接推理</span>
        <Tag type="ok">{issues.length} 条</Tag>
        <span style={{ marginLeft:'auto', fontSize:11, color:'var(--ink-faint)', transition:'transform .2s', transform: show ? 'rotate(180deg)' : 'none' }}>▼</span>
      </div>
      {show && (
        <div style={{ padding:'0 14px 12px', display:'flex', flexDirection:'column', gap:7 }}>
          <div style={{ fontSize:11.5, color:'var(--ink-faint)', marginBottom:2 }}>
            以下风险由知识图谱路径推理发现，未在显性规则库中记录
          </div>
          {issues.map((iss, i) => (
            <div key={i} style={{ border:'1px solid var(--sapphire-bd)', borderLeft:'3px solid var(--sapphire)', borderRadius:'var(--radius)', padding:'9px 12px', background:'var(--sapphire-bg)' }}>
              <div style={{ display:'flex', gap:7, alignItems:'center', marginBottom:4 }}>
                <SeverityTag severity={iss.severity} />
                <span style={{ fontSize:12.5, fontWeight:500, color:'var(--ink)' }}>{iss.name}</span>
              </div>
              <div style={{ fontSize:12, color:'var(--ink-mid)', lineHeight:1.6 }}>{iss.source}</div>
              {iss.reasoning_path?.[0] && (
                <div style={{ fontSize:11, color:'var(--ink-faint)', fontFamily:'var(--font-mono)', marginTop:4 }}>
                  路径：{iss.reasoning_path[0]}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── UCB 动态重排序面板 ────────────────────────────────────
function UCBPanel({ ucb }) {
  const [show, setShow] = useState(false)
  const top5 = ucb.ranking?.slice(0, 5) || []
  return (
    <div style={{ borderTop:'1px solid var(--divider)' }}>
      <div
        style={{ display:'flex', alignItems:'center', gap:8, padding:'11px 14px', cursor:'pointer', fontSize:13, color:'var(--ink-mid)' }}
        onClick={() => setShow(v => !v)}
      >
        <span>⚡</span>
        <span style={{ fontWeight:500 }}>UCB 动态重排序</span>
        <span style={{ fontSize:11, color:'var(--ink-faint)' }}>共 {ucb.total_nodes} 个候选节点</span>
        <span style={{ marginLeft:'auto', fontSize:11, color:'var(--ink-faint)', transition:'transform .2s', transform: show ? 'rotate(180deg)' : 'none' }}>▼</span>
      </div>
      {show && (
        <div style={{ padding:'0 14px 12px' }}>
          <div style={{ fontSize:11.5, color:'var(--ink-faint)', marginBottom:8 }}>
            引擎本次审核的规则激活顺序（高分规则优先检查）· 总运行 {ucb.total_runs} 次
          </div>
          <table style={{ width:'100%', fontSize:11.5, borderCollapse:'collapse' }}>
            <thead>
              <tr style={{ color:'var(--ink-faint)', fontSize:11 }}>
                {['排名','规则','严重等级','UCB分','命中率','ML相关'].map(h => (
                  <th key={h} style={{ textAlign:'left', padding:'4px 6px', borderBottom:'1px solid var(--divider)', fontWeight:500 }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {top5.map((r, i) => (
                <tr key={i} style={{ background: i % 2 === 0 ? 'var(--paper)' : 'transparent' }}>
                  <td style={{ padding:'4px 6px', fontFamily:'var(--font-mono)', color:'var(--ink-faint)' }}>{r.rank}</td>
                  <td style={{ padding:'4px 6px', color:'var(--ink)', maxWidth:180, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{r.rule_name}</td>
                  <td style={{ padding:'4px 6px' }}><SeverityTag severity={r.severity} /></td>
                  <td style={{ padding:'4px 6px', fontFamily:'var(--font-mono)', color:'var(--amber)' }}>{r.ucb_score?.toFixed(3)}</td>
                  <td style={{ padding:'4px 6px', fontFamily:'var(--font-mono)' }}>{((r.hit_rate || 0)*100).toFixed(0)}%</td>
                  <td style={{ padding:'4px 6px', fontFamily:'var(--font-mono)' }}>{((r.ml_relevance || 0)*100).toFixed(0)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
