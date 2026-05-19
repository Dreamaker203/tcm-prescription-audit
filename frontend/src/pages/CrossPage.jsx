import { useState } from 'react'
import { Card, CardHeader, CardBody, Button, FormField, Input, Select, Tag, SeverityTag, Empty } from '../components/UI'
import { HerbTable } from '../components/Audit/HerbTable'
import { auditSession } from '../api/audit'
import { CROSS_PRESET } from '../utils/presets'
import styles from '../components/Audit/Audit.module.css'

export default function CrossPage({ toast }) {
  const [patient, setPatient] = useState({ name:'王五', age:50, gender:'male', is_pregnant:false })
  const [herbsA, setHerbsA]   = useState([{ name:'', dosage:'', processing:'' }])
  const [herbsB, setHerbsB]   = useState([{ name:'', dosage:'', processing:'' }])
  const [loading, setLoading] = useState(false)
  const [data, setData]       = useState(null)

  function loadPreset() {
    const p = CROSS_PRESET
    setPatient({ ...patient, ...p.patient })
    setHerbsA(p.herbsA.map(h => ({...h})))
    setHerbsB(p.herbsB.map(h => ({...h})))
    toast(`已载入：${p.label}`, 'info')
  }

  async function submit() {
    const va = herbsA.filter(h => h.name.trim())
    const vb = herbsB.filter(h => h.name.trim())
    if (!va.length || !vb.length) { toast('请输入两张处方的药材', 'error'); return }

    setLoading(true); setData(null)
    const base = { patient: patient.name || '患者', age: Number(patient.age)||50, gender: patient.gender, is_pregnant: patient.is_pregnant }
    const toH = h => ({ name: h.name.trim(), dosage: Number(h.dosage)||0, processing: h.processing||'' })

    try {
      const res = await auditSession({
        patient: base.patient,
        prescriptions: [
          { ...base, herbs: va.map(toH) },
          { ...base, is_pregnant: false, herbs: vb.map(toH) }
        ]
      })
      setData(res)
      // 新后端：overall_passed 从 cross_audit.passed 推导
      const passed = res.cross_audit?.passed && res.individual_results?.every(r => r.rete_result?.passed)
      toast(passed ? '跨处方审核通过' : '发现跨处方问题', passed ? 'success' : 'error')
    } catch (e) {
      toast('审核失败：' + e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.auditGrid}>

      {/* ── 左 ── */}
      <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
        <Card>
          <CardHeader icon="👤" title="患者信息" />
          <CardBody>
            <div className={styles.patientGrid}>
              <FormField label="患者姓名"><Input value={patient.name} onChange={e => setPatient(p => ({...p, name:e.target.value}))} /></FormField>
              <FormField label="年龄"><Input type="number" value={patient.age} onChange={e => setPatient(p => ({...p, age:e.target.value}))} /></FormField>
              <FormField label="性别">
                <Select value={patient.gender} onChange={e => setPatient(p => ({...p, gender:e.target.value}))}>
                  <option value="male">男</option><option value="female">女</option>
                </Select>
              </FormField>
              <FormField label="妊娠">
                <Select value={String(patient.is_pregnant)} onChange={e => setPatient(p => ({...p, is_pregnant:e.target.value==='true'}))}>
                  <option value="false">否</option><option value="true">是</option>
                </Select>
              </FormField>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader icon="📋" title="处方 A" />
          <CardBody noPad>
            <HerbTable herbs={herbsA} onChange={setHerbsA} />
          </CardBody>
        </Card>

        <Card>
          <CardHeader icon="📋" title="处方 B" />
          <CardBody noPad>
            <HerbTable herbs={herbsB} onChange={setHerbsB} />
          </CardBody>
        </Card>

        <div style={{ display:'flex', gap:10 }}>
          <Button variant="ghost" onClick={loadPreset}>载入示例</Button>
          <Button variant="primary" loading={loading} onClick={submit} style={{ flex:1 }}>
            {loading ? '推理中…' : '▶ 跨处方审核'}
          </Button>
        </div>
      </div>

      {/* ── 右 ── */}
      <Card style={{ overflow:'hidden' }}>
        {!data && !loading
          ? <Empty icon="🔗" title="输入两张处方后提交" desc="系统将检测跨处方配伍禁忌" />
          : loading
            ? <div className={styles.resultLoading}><span className={styles.loadingSpinner} /><span>跨处方推理中…</span></div>
            : <CrossResult data={data} />
        }
      </Card>
    </div>
  )
}

function CrossResult({ data }) {
  // 新后端字段：cross_audit, individual_results
  const cr = data.cross_audit
  const icon = cr?.passed ? '✅' : (cr?.status === 'critical' ? '🚨' : '⚠️')
  const statusClass = cr?.passed ? 'statusOk' : (cr?.status === 'critical' ? 'statusCrit' : 'statusWarn')

  return (
    <div>
      {/* 单处方小结 */}
      <div style={{ padding:'14px 18px', borderBottom:'1px solid var(--divider)' }}>
        <div style={{ fontSize:11, color:'var(--ink-light)', letterSpacing:1, marginBottom:10 }}>单处方审核结果</div>
        <div style={{ display:'flex', flexDirection:'column', gap:7 }}>
          {(data.individual_results || []).map((sr, i) => {
            const r = sr.rete_result
            const lvl = r?.status === 'critical' ? 'critical' : r?.passed === false ? 'warning' : 'ok'
            const col = lvl === 'ok' ? 'var(--pine)' : lvl === 'critical' ? 'var(--cinnabar)' : 'var(--amber)'
            return (
              <div key={i} style={{ display:'flex', alignItems:'center', gap:9, padding:'7px 10px', background:'var(--paper)', borderRadius:'var(--radius)', fontSize:12 }}>
                <span style={{ width:8, height:8, borderRadius:'50%', background:col, flexShrink:0, display:'inline-block' }} />
                <span style={{ fontWeight:500 }}>处方{i+1}</span>
                <span style={{ color:'var(--ink-faint)', flex:1 }}>—</span>
                <span style={{ color: col }}>{r?.total_issues > 0 ? `${r.total_issues} 个问题` : '通过'}</span>
              </div>
            )
          })}
        </div>
      </div>

      {/* 跨处方结论 */}
      <div className={`${styles.statusBar} ${styles[statusClass]}`} style={{ borderRadius:0, borderBottom:'1px solid var(--divider)' }}>
        <span className={styles.statusIcon}>{icon}</span>
        <div>
          <div className={`${styles.statusTitle} ${styles[statusClass]}`}>{cr?.summary || '—'}</div>
          <div className={styles.statusSub}>跨处方联合审核 · {cr?.total_issues || 0} 个问题</div>
        </div>
      </div>

      {/* 跨处方问题 */}
      <div style={{ padding:'12px 14px', display:'flex', flexDirection:'column', gap:8 }}>
        {cr?.issues?.length
          ? cr.issues.map((iss, i) => (
              <div key={i} style={{ border:'1px solid var(--card-border)', borderLeft:'3px solid #f43f5e', borderRadius:'var(--radius)', padding:'10px 13px', background:'var(--card)' }}>
                <div style={{ display:'flex', gap:8, alignItems:'center', marginBottom:5 }}>
                  <SeverityTag severity={iss.severity} />
                  <Tag type="cross">跨处方</Tag>
                  <span style={{ fontSize:13, fontWeight:500 }}>{iss.rule || iss.rule_name}</span>
                </div>
                <div style={{ fontSize:12.5, color:'var(--ink-mid)' }}>{iss.reason}</div>
                {iss.suggestion && <div style={{ fontSize:12, color:'var(--ink-faint)', marginTop:4 }}>{iss.suggestion}</div>}
              </div>
            ))
          : <div style={{ color:'var(--pine)', display:'flex', gap:7, padding:'8px 0', fontSize:13 }}>✓ 两张处方合并用药无跨处方配伍禁忌</div>
        }
      </div>
    </div>
  )
}
