import { useState } from 'react'
import { Card, CardHeader, CardBody, Button, Tag, SeverityTag, StatusDot, Modal, Empty } from '../components/UI'
import { auditSingle } from '../api/audit'
import { BATCH_DEMO } from '../utils/presets'
import styles from '../components/Batch/Batch.module.css'

export default function BatchPage({ toast }) {
  const [prescriptions, setPrescriptions] = useState([])
  const [results, setResults]   = useState([])
  const [loading, setLoading]   = useState(false)
  const [drag, setDrag]         = useState(false)
  const [detail, setDetail]     = useState(null)

  function loadDemo() {
    setPrescriptions(BATCH_DEMO)
    setResults([])
    toast(`已载入 ${BATCH_DEMO.length} 条示例处方`, 'info')
  }

  function parseCsv(text) {
    const lines = text.trim().split('\n').filter(l => l.trim())
    return lines.slice(1).map(line => {
      const p = line.split(',')
      return {
        patient: p[0]?.trim() || '患者',
        gender:  p[1]?.trim() || 'male',
        age:     parseInt(p[2]) || 40,
        is_pregnant: p[3]?.trim() === 'true',
        herbs: p.slice(4).map(h => {
          const [name, dosage] = h.split(':')
          return { name: name?.trim(), dosage: parseFloat(dosage) || 9, processing: '' }
        }).filter(h => h.name)
      }
    })
  }

  function handleFile(file) {
    const reader = new FileReader()
    reader.onload = e => {
      try {
        const text = e.target.result
        const data = file.name.endsWith('.json') ? JSON.parse(text) : parseCsv(text)
        setPrescriptions(data); setResults([])
        toast(`已载入 ${data.length} 条处方`, 'success')
      } catch (err) { toast('文件解析失败：' + err.message, 'error') }
    }
    reader.readAsText(file, 'utf-8')
  }

  async function runBatch() {
    if (!prescriptions.length) return
    setLoading(true); setResults(new Array(prescriptions.length).fill(null))
    for (let i = 0; i < prescriptions.length; i++) {
      try {
        const r = await auditSingle(prescriptions[i])
        setResults(prev => { const next = [...prev]; next[i] = r; return next })
      } catch {}
    }
    setLoading(false)
    toast(`批量审核完成，共 ${prescriptions.length} 条`, 'success')
  }

  const okCnt   = results.filter(r => r?.status === 'ok').length
  const warnCnt = results.filter(r => r?.status === 'warning').length
  const critCnt = results.filter(r => r?.status === 'critical').length

  return (
    <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
      <div style={{ display:'flex', gap:10, alignItems:'center' }}>
        <h2 style={{ fontFamily:'var(--font-serif)', fontSize:16, flex:1 }}>批量处方审核</h2>
        <Button variant="ghost" size="sm" onClick={loadDemo}>载入示例数据</Button>
        <Button variant="primary" size="sm" disabled={!prescriptions.length || loading} loading={loading} onClick={runBatch}>▶ 批量审核</Button>
      </div>

      {/* 上传区 */}
      <Card>
        <CardHeader icon="📤" title="上传处方文件" />
        <CardBody>
          <div
            className={`${styles.uploadZone} ${drag ? styles.uploadDrag : ''}`}
            onClick={() => document.getElementById('batchFileInput').click()}
            onDragOver={e => { e.preventDefault(); setDrag(true) }}
            onDragLeave={() => setDrag(false)}
            onDrop={e => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if(f) handleFile(f) }}
          >
            <input type="file" id="batchFileInput" accept=".csv,.json" style={{ display:'none' }} onChange={e => { if(e.target.files[0]) handleFile(e.target.files[0]) }} />
            <div style={{ fontSize:36, marginBottom:8 }}>📄</div>
            <div style={{ fontFamily:'var(--font-serif)', fontSize:14, color:'var(--ink-mid)' }}>点击或拖拽上传 CSV / JSON</div>
            <div style={{ fontSize:12, color:'var(--ink-faint)', marginTop:4 }}>CSV 格式：患者,性别,年龄,妊娠,药材1:剂量1,药材2:剂量2…</div>
          </div>
        </CardBody>
      </Card>

      {/* 结果表 */}
      {prescriptions.length > 0 && (
        <Card>
          <CardHeader
            icon="📊" title="处方列表"
            extra={<>
              <Tag type="ok">{okCnt} 通过</Tag>
              <Tag type="high">{warnCnt} 警告</Tag>
              <Tag type="critical">{critCnt} 严重</Tag>
            </>}
          />
          <div style={{ overflowX:'auto' }}>
            <table className={styles.batchTable}>
              <thead>
                <tr>
                  <th style={{ width:36 }}>#</th>
                  <th>患者</th>
                  <th>药材</th>
                  <th style={{ width:80 }}>状态</th>
                  <th style={{ width:160 }}>问题摘要</th>
                  <th style={{ width:70 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {prescriptions.map((p, i) => {
                  const r = results[i]
                  const status = r ? r.status : loading ? 'pending' : 'pending'
                  const issues = r?.total_issues || 0
                  return (
                    <tr key={i} className={issues > 0 ? styles.hasIssue : ''}>
                      <td className={styles.tdIdx}>{i + 1}</td>
                      <td style={{ fontWeight:500 }}>{p.patient}</td>
                      <td style={{ color:'var(--ink-light)', fontSize:12 }}>{p.herbs.map(h => h.name).join('、')}</td>
                      <td>
                        <span style={{ display:'flex', alignItems:'center', gap:5 }}>
                          <StatusDot status={status} />
                          {status === 'pending' ? '待审核' : status === 'ok' ? '通过' : status === 'critical' ? '严重' : '警告'}
                        </span>
                      </td>
                      <td style={{ fontSize:12, color: issues ? 'var(--amber)' : 'var(--ink-faint)' }}>
                        {issues ? `${issues} 个问题` : '—'}
                      </td>
                      <td>
                        <Button variant="ghost" size="sm" disabled={!r} onClick={() => setDetail({ p, r })}>详情</Button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* 详情 Modal */}
      <Modal open={!!detail} title={`${detail?.p?.patient} — 处方详情`} onClose={() => setDetail(null)}>
        {detail && (
          <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
            <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
              {detail.p.herbs.map((h, i) => (
                <span key={i} style={{ padding:'3px 10px', background:'var(--paper-warm)', border:'1px solid var(--paper-deep)', borderRadius:20, fontSize:12 }}>
                  {h.name} {h.dosage}g
                </span>
              ))}
            </div>
            <div style={{ fontSize:12, color:'var(--ink-faint)' }}>
              {detail.p.gender === 'male' ? '男' : '女'} · {detail.p.age}岁 {detail.p.is_pregnant ? '· 妊娠' : ''}
            </div>
            <div style={{ display:'flex', flexDirection:'column', gap:8 }}>
              {detail.r.issues?.length
                ? detail.r.issues.map((iss, i) => (
                    <div key={i} style={{ border:'1px solid var(--card-border)', borderLeft:`3px solid ${iss.severity==='critical'?'var(--cinnabar)':iss.severity==='high'?'var(--amber)':'var(--sapphire)'}`, borderRadius:'var(--radius)', padding:'9px 12px' }}>
                      <div style={{ display:'flex', gap:7, marginBottom:5 }}><SeverityTag severity={iss.severity} /><span style={{ fontSize:13, fontWeight:500 }}>{iss.rule}</span></div>
                      <div style={{ fontSize:12.5, color:'var(--ink-mid)' }}>{iss.reason}</div>
                    </div>
                  ))
                : <div style={{ color:'var(--pine)' }}>✓ 未发现问题</div>
              }
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
