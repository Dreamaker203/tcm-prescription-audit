// ════════════════ RulesPage ════════════════
import { useState } from 'react'
import { Card, CardHeader, CardBody, Tag, SeverityTag, Button } from '../components/UI'

const DEMO_RULES = [
  { name:'十八反_甘草反甘遂', type:'forbidden_combination', herb_a:'甘草', herb_b:'甘遂', priority:80, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
  { name:'十八反_甘草反大戟', type:'forbidden_combination', herb_a:'甘草', herb_b:'大戟', priority:80, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
  { name:'十八反_附子反半夏', type:'forbidden_combination', herb_a:'附子', herb_b:'半夏', priority:80, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
  { name:'十八反_附子反贝母', type:'forbidden_combination', herb_a:'附子', herb_b:'贝母', priority:80, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
  { name:'十九畏_巴豆畏牵牛', type:'forbidden_combination', herb_a:'巴豆', herb_b:'牵牛子',priority:75, severity:'high', source:'《中国药典》2020·十九畏', confidence:1.0 },
  { name:'超剂量审核',         type:'over_dosage',           priority:30, severity:'medium', source:'《中国药典》2020', confidence:1.0 },
  { name:'妊娠禁忌_活血破血', type:'pregnancy_forbidden',   priority:85, severity:'high', source:'《中医妇科学》', confidence:0.9 },
  { name:'妊娠禁忌_毒性药材', type:'pregnancy_forbidden',   priority:90, severity:'high', source:'《中医妇科学》', confidence:1.0 },
  { name:'毒性药材_附子超量', type:'toxic_herb', herb:'附子', max_safe_dosage:15, priority:100, severity:'critical', source:'《中国药典》2020', confidence:1.0 },
  { name:'毒性药材_朱砂超量', type:'toxic_herb', herb:'朱砂', max_safe_dosage:0.5, priority:100, severity:'critical', source:'《中国药典》2020', confidence:1.0 },
  { name:'跨处方_附子半夏',   type:'cross_prescription', herb_a:'附子', herb_b:'半夏', priority:85, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
  { name:'跨处方_甘草甘遂',   type:'cross_prescription', herb_a:'甘草', herb_b:'甘遂', priority:85, severity:'high', source:'《中国药典》2020·十八反', confidence:1.0 },
]

const TYPE_LABELS = {
  forbidden_combination:'配伍禁忌', over_dosage:'超剂量',
  pregnancy_forbidden:'妊娠禁忌', toxic_herb:'毒性药材', cross_prescription:'跨处方'
}

export function RulesPage() {
  const [typeFilter, setTypeFilter] = useState('')
  const [openIdx, setOpenIdx]       = useState(null)

  const list = typeFilter ? DEMO_RULES.filter(r => r.type === typeFilter) : DEMO_RULES

  return (
    <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
      <div style={{ display:'flex', gap:10, alignItems:'center' }}>
        <h2 style={{ fontFamily:'var(--font-serif)', fontSize:16, flex:1 }}>规则管理</h2>
        <select
          style={{ height:32, background:'var(--card)', border:'1px solid var(--card-border)', borderRadius:'var(--radius)', padding:'0 26px 0 8px', fontSize:12, fontFamily:'var(--font-sans)', outline:'none', color:'var(--ink)' }}
          value={typeFilter} onChange={e => setTypeFilter(e.target.value)}
        >
          <option value="">全部类型</option>
          {Object.entries(TYPE_LABELS).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span style={{ fontSize:12, color:'var(--ink-faint)' }}>{list.length} 条规则</span>
      </div>

      {list.map((r, i) => (
        <div key={i} style={{ background:'var(--card)', border:'1px solid var(--card-border)', borderRadius:'var(--radius-lg)', overflow:'hidden', boxShadow:'var(--shadow-sm)' }}>
          <div
            style={{ display:'flex', alignItems:'center', gap:10, padding:'11px 16px', cursor:'pointer' }}
            onClick={() => setOpenIdx(openIdx === i ? null : i)}
          >
            <span style={{ color:'var(--ink-faint)', cursor:'grab', fontSize:14 }}>⠿</span>
            <SeverityTag severity={r.severity} />
            <span style={{ flex:1, fontSize:13, fontWeight:500 }}>{r.name}</span>
            <span style={{ fontSize:10.5, padding:'2px 8px', border:'1px solid var(--card-border)', borderRadius:3, color:'var(--ink-light)', background:'var(--paper)', fontFamily:'var(--font-mono)' }}>{TYPE_LABELS[r.type]||r.type}</span>
            <span style={{ fontFamily:'var(--font-mono)', fontSize:11, color:'var(--ink-faint)', width:30, textAlign:'right' }}>{r.priority}</span>
            <span style={{ color:'var(--ink-faint)', fontSize:11, transition:'transform .2s', transform: openIdx===i ? 'rotate(180deg)' : 'none' }}>▼</span>
          </div>
          {openIdx === i && (
            <div style={{ padding:'13px 16px', background:'var(--paper)', borderTop:'1px solid var(--divider)' }}>
              <div style={{ display:'flex', flexWrap:'wrap', gap:16, fontSize:12, color:'var(--ink-mid)', marginBottom:10 }}>
                {r.herb_a && <span>药材A：<strong>{r.herb_a}</strong></span>}
                {r.herb_b && <span>药材B：<strong>{r.herb_b}</strong></span>}
                {r.herb   && <span>药材：<strong>{r.herb}</strong></span>}
                {r.max_safe_dosage !== undefined && <span>安全上限：<strong style={{ fontFamily:'var(--font-mono)' }}>{r.max_safe_dosage}g</strong></span>}
                <span>优先级：<strong style={{ fontFamily:'var(--font-mono)' }}>{r.priority}</strong></span>
                <span>置信度：<strong style={{ fontFamily:'var(--font-mono)' }}>{((r.confidence||1)*100).toFixed(0)}%</strong></span>
              </div>
              {r.source && <div style={{ fontSize:11, color:'var(--ink-faint)', marginBottom:10 }}>来源：{r.source}</div>}
              <pre style={{ background:'var(--ink)', color:'#a8d8bc', borderRadius:'var(--radius)', padding:'12px 14px', fontFamily:'var(--font-mono)', fontSize:12, lineHeight:1.7, overflowX:'auto', whiteSpace:'pre-wrap' }}>
                {JSON.stringify(r, null, 2)}
              </pre>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

// ════════════════ StatsPage ════════════════
import { useEffect } from 'react'
import { getStats } from '../api/audit'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts'

export function StatsPage({ sessionStats }) {
  const [engineStats, setEngineStats] = useState(null)

  useEffect(() => {
    getStats().then(setEngineStats).catch(() => {})
  }, [])

  const { total=0, ok=0, warn=0, crit=0 } = sessionStats
  const pct = total ? Math.round(ok / total * 100) : 0

  const chartData = engineStats ? [
    { name:'Alpha 节点', value: engineStats.alpha_nodes?.length || 0, color:'#1a5f8a' },
    { name:'Terminal 节点', value: engineStats.terminal_nodes?.length || 0, color:'#2d7a4f' },
    { name:'图谱节点', value: engineStats.kg_stats?.node_types?.herb || 0, color:'#9333ea' },
    { name:'图谱边', value: Math.round((engineStats.kg_stats?.total_edges || 0) / 100), color:'#b7600a', unit:'×100' },
  ] : []

  const ucb = engineStats?.ucb_stats || {}

  return (
    <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
      {/* 会话审核数字卡片 */}
      <div style={{ display:'grid', gridTemplateColumns:'repeat(4,1fr)', gap:14 }}>
        {[
          { label:'本次会话审核总数', value:total, sub:'张处方', color:'var(--ink)' },
          { label:'通过率',           value: total ? pct+'%' : '—', sub:'无问题处方', color:'var(--pine)' },
          { label:'警告处方',         value:warn, sub:'high+medium', color:'var(--amber)' },
          { label:'严重问题',         value:crit, sub:'critical 级别', color:'var(--cinnabar)' },
        ].map((c,i) => (
          <Card key={i}>
            <CardBody>
              <div style={{ fontSize:11, color:'var(--ink-light)', letterSpacing:1, marginBottom:5 }}>{c.label}</div>
              <div style={{ fontFamily:'var(--font-serif)', fontSize:30, fontWeight:700, lineHeight:1.1, color:c.color }}>{c.value}</div>
              <div style={{ fontSize:11, color:'var(--ink-faint)', marginTop:4 }}>{c.sub}</div>
            </CardBody>
          </Card>
        ))}
      </div>

      {/* UCB 动态重排序统计 */}
      {engineStats && (
        <Card>
          <CardHeader icon="⚡" title="UCB 动态重排序统计" />
          <CardBody>
            <div style={{ display:'grid', gridTemplateColumns:'repeat(4,1fr)', gap:14, marginBottom:14 }}>
              {[
                { label:'累计审核次数', value: ucb.total_runs ?? '—', sub:'自启动以来', color:'var(--ink)' },
                { label:'Alpha 节点总数', value: ucb.total_nodes ?? engineStats.alpha_nodes?.length ?? '—', sub:'已注册', color:'var(--sapphire)' },
                { label:'曾触发节点数', value: ucb.ever_fired ?? '—', sub:`/ ${ucb.total_nodes ?? '—'} 个`, color:'var(--pine)' },
                { label:'未触发节点数', value: ucb.never_fired ?? '—', sub:'待探索', color:'var(--ink-light)' },
              ].map((c,i) => (
                <div key={i} style={{ padding:'10px 12px', background:'var(--paper)', borderRadius:'var(--radius)', border:'1px solid var(--divider)' }}>
                  <div style={{ fontSize:10, color:'var(--ink-faint)', letterSpacing:1, marginBottom:4 }}>{c.label}</div>
                  <div style={{ fontFamily:'var(--font-mono)', fontSize:22, fontWeight:700, color:c.color }}>{c.value}</div>
                  <div style={{ fontSize:10, color:'var(--ink-faint)', marginTop:2 }}>{c.sub}</div>
                </div>
              ))}
            </div>
            {ucb.top_fired?.length > 0 && (
              <div>
                <div style={{ fontSize:11, color:'var(--ink-faint)', marginBottom:8 }}>Top 触发规则</div>
                <table style={{ width:'100%', fontSize:12, borderCollapse:'collapse' }}>
                  <thead>
                    <tr style={{ color:'var(--ink-faint)', fontSize:11 }}>
                      {['规则名','激活次数','触发次数','命中率'].map(h => (
                        <th key={h} style={{ textAlign:'left', padding:'4px 8px', borderBottom:'1px solid var(--divider)', fontWeight:500 }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {ucb.top_fired.slice(0,6).map((t,i) => (
                      <tr key={i} style={{ background: i%2===0 ? 'var(--paper)' : 'transparent' }}>
                        <td style={{ padding:'5px 8px', color:'var(--ink)' }}>{t.rule_name}</td>
                        <td style={{ padding:'5px 8px', fontFamily:'var(--font-mono)', color:'var(--ink-mid)' }}>{t.activation_count}</td>
                        <td style={{ padding:'5px 8px', fontFamily:'var(--font-mono)', color:'var(--pine)' }}>{t.fire_count}</td>
                        <td style={{ padding:'5px 8px' }}>
                          <div style={{ display:'flex', alignItems:'center', gap:6 }}>
                            <div style={{ flex:1, height:5, background:'var(--paper-deep)', borderRadius:3, overflow:'hidden' }}>
                              <div style={{ width:`${(t.hit_rate*100).toFixed(0)}%`, height:'100%', background:'var(--pine)', borderRadius:3 }} />
                            </div>
                            <span style={{ fontFamily:'var(--font-mono)', fontSize:11, color:'var(--ink-mid)', width:36, textAlign:'right' }}>{(t.hit_rate*100).toFixed(0)}%</span>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardBody>
        </Card>
      )}

      {/* 引擎节点图 */}
      <Card>
        <CardHeader icon="⚙️" title="系统规模" />
        <CardBody>
          {engineStats ? (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={chartData} barSize={36}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--divider)" />
                <XAxis dataKey="name" tick={{ fontSize:12, fill:'var(--ink-light)' }} />
                <YAxis tick={{ fontSize:12, fill:'var(--ink-light)' }} />
                <Tooltip contentStyle={{ background:'var(--card)', border:'1px solid var(--card-border)', borderRadius:6, fontSize:12 }}
                  formatter={(v, n, p) => [p.payload.unit ? `${v}${p.payload.unit}` : v, n]} />
                <Bar dataKey="value" radius={[4,4,0,0]}>
                  {chartData.map((d,i) => <Cell key={i} fill={d.color} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div style={{ color:'var(--ink-faint)', fontSize:13 }}>后端未连接，无法获取统计数据</div>
          )}
          {engineStats?.kg_stats && (
            <div style={{ display:'flex', gap:16, marginTop:14, flexWrap:'wrap', fontSize:12 }}>
              <span style={{ color:'var(--ink-faint)' }}>知识图谱：</span>
              <span><strong>{engineStats.kg_stats.total_nodes}</strong> 节点</span>
              <span><strong>{engineStats.kg_stats.total_edges}</strong> 条边</span>
              {Object.entries(engineStats.kg_stats.node_types||{}).map(([k,v]) => (
                <span key={k} style={{ color:'var(--ink-mid)' }}>{k}: {v}</span>
              ))}
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  )
}

// ════════════════ HelpPage ════════════════
export function HelpPage() {
  return (
    <div style={{ maxWidth:720 }}>
      <Card>
        <CardHeader icon="📖" title="系统说明" />
        <CardBody>
          <div style={{ display:'flex', flexDirection:'column', gap:18, fontSize:13 }}>
            <Section title="技术栈">
              <div style={{ display:'flex', flexDirection:'column', gap:6, color:'var(--ink-mid)' }}>
                <div><strong>前端：</strong>React 18 + Vite · CSS Modules · Recharts</div>
                <div><strong>后端：</strong>Python · FastAPI · 改进 Rete 算法推理引擎</div>
                <div><strong>知识图谱：</strong>networkx · 229 节点 1439 边 · 4 种推理模式 · Neo4j Cypher 导出</div>
                <div><strong>ML 层：</strong>多任务 GBDT（HistGradientBoosting）· AUC≥0.999 · 42 维特征</div>
                <div><strong>动态重排序：</strong>UCB 算法 · 历史命中率 + ML 信号 + 探索项三路融合</div>
                <div><strong>知识库：</strong>168 味药材 · 115 条规则（十八反/十九畏/毒性/妊娠）· 169 条推理规则</div>
              </div>
            </Section>
            <hr style={{ border:'none', borderTop:'1px solid var(--divider)' }} />
            <Section title="启动服务">
              <pre style={{ background:'var(--ink)', color:'#a8d8bc', borderRadius:'var(--radius)', padding:'12px 14px', fontFamily:'var(--font-mono)', fontSize:12, lineHeight:1.7 }}>
{`# 启动后端
cd src && uv run uvicorn tcm_prescription_audit.api.audit_api:app --reload --app-dir src

# 启动前端
cd tcm-frontend && npm install && npm run dev`}
              </pre>
            </Section>
            <hr style={{ border:'none', borderTop:'1px solid var(--divider)' }} />
            <Section title="API 接口">
              <div style={{ display:'flex', flexDirection:'column', gap:8 }}>
                {[
                  ['POST', '/audit',             '单处方三层融合审核（Rete + 图谱 + ML）'],
                  ['POST', '/audit/trace',       '单处方审核 + UCB 排序追踪'],
                  ['POST', '/audit/batch',       '批量处方审核'],
                  ['POST', '/audit/session',     '跨处方会话审核'],
                  ['POST', '/audit/ucb-report',  'UCB 动态重排序报告'],
                  ['GET',  '/stats',             '引擎统计（含 UCB + 知识图谱数据）'],
                  ['GET',  '/health',            '健康检查'],
                ].map(([method, path, desc]) => (
                  <div key={path} style={{ display:'flex', gap:10, alignItems:'center' }}>
                    <span style={{ padding:'2px 7px', background:method==='GET'?'var(--pine-bg)':'var(--sapphire-bg)', color:method==='GET'?'var(--pine)':'var(--sapphire)', border:`1px solid ${method==='GET'?'var(--pine-bd)':'var(--sapphire-bd)'}`, borderRadius:3, fontSize:10.5, fontFamily:'var(--font-mono)', flexShrink:0 }}>{method}</span>
                    <code style={{ color:'var(--sapphire)', background:'none', border:'none', fontFamily:'var(--font-mono)', fontSize:12 }}>{path}</code>
                    <span style={{ color:'var(--ink-faint)', fontSize:12 }}>{desc}</span>
                  </div>
                ))}
              </div>
            </Section>
            <hr style={{ border:'none', borderTop:'1px solid var(--divider)' }} />
            <Section title="严重等级">
              {[
                ['critical','朱砂红','危急禁忌，立即停止用药'],
                ['high','琥珀橙','严重问题，如十八反配伍禁忌'],
                ['medium','青金蓝','需关注，如轻微超量'],
                ['ok','松绿','处方审核通过'],
              ].map(([s, color, desc]) => (
                <div key={s} style={{ display:'flex', gap:10, alignItems:'center', marginBottom:7 }}>
                  <span style={{ padding:'2px 8px', borderRadius:20, fontSize:11, fontWeight:500,
                    background: s==='critical'?'var(--cinnabar-bg)':s==='high'?'var(--amber-bg)':s==='medium'?'var(--sapphire-bg)':'var(--pine-bg)',
                    color:      s==='critical'?'var(--cinnabar)':s==='high'?'var(--amber)':s==='medium'?'var(--sapphire)':'var(--pine)',
                    border:     `1px solid ${s==='critical'?'var(--cinnabar-bd)':s==='high'?'var(--amber-bd)':s==='medium'?'var(--sapphire-bd)':'var(--pine-bd)'}` }}>
                    {s.toUpperCase()} · {color}
                  </span>
                  <span style={{ color:'var(--ink-mid)', fontSize:12 }}>{desc}</span>
                </div>
              ))}
            </Section>
          </div>
        </CardBody>
      </Card>
    </div>
  )
}

function Section({ title, children }) {
  return (
    <div>
      <div style={{ fontFamily:'var(--font-serif)', fontWeight:600, color:'var(--pine)', marginBottom:8, fontSize:14 }}>{title}</div>
      {children}
    </div>
  )
}
