import { useState } from 'react'
import { Card, CardHeader, CardBody, Button, FormField, Input, Select } from '../components/UI'
import { HerbTable } from '../components/Audit/HerbTable'
import { ResultPanel } from '../components/Audit/ResultPanel'
import { auditTrace } from '../api/audit'
import { PRESETS } from '../utils/presets'
import styles from '../components/Audit/Audit.module.css'

export default function AuditPage({ toast }) {
  const [patient, setPatient] = useState({ name:'张三', age:45, gender:'male', is_pregnant:false })
  const [herbs, setHerbs]     = useState([{ name:'', dosage:'', processing:'' }])
  const [loading, setLoading] = useState(false)
  const [result, setResult]   = useState(null)
  const [trace, setTrace]     = useState(null)

  function loadPreset(key) {
    const p = PRESETS[key]
    if (!p) return
    setPatient({ ...patient, ...p.patient })
    setHerbs(p.herbs.map(h => ({ ...h })))
    toast(`已载入预设：${p.label}`, 'info')
  }

  async function submit() {
    const validHerbs = herbs.filter(h => h.name.trim())
    if (!validHerbs.length) { toast('请至少输入一味药材', 'error'); return }

    setLoading(true); setResult(null); setTrace(null)
    try {
      const raw = await auditTrace({
        patient_name: patient.name || '患者',
        age:          Number(patient.age) || 45,
        gender:       patient.gender,
        is_pregnant:  patient.is_pregnant,
        herbs:        validHerbs.map(h => ({ name: h.name.trim(), dosage: Number(h.dosage) || 0 }))
      })
      // 新后端直接返回顶层对象（无 result 包装）
      setResult(raw)
      setTrace(raw.ucb_trace || null)
      const lvl = raw.final_risk_level || 'safe'
      const n   = raw.issues?.length || 0
      toast(
        lvl === 'safe' ? '审核通过' :
        lvl === 'critical' ? `发现 ${n} 个危急问题` :
        `发现 ${n} 个问题`,
        lvl === 'safe' ? 'success' : 'error'
      )
    } catch (e) {
      toast('审核失败：' + e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.auditGrid}>

      {/* ── 左：输入区 ── */}
      <div style={{ display:'flex', flexDirection:'column', gap:14 }}>

        {/* 患者信息 */}
        <Card>
          <CardHeader icon="👤" title="患者信息" />
          <CardBody>
            <div className={styles.patientGrid}>
              <FormField label="患者姓名">
                <Input value={patient.name} onChange={e => setPatient(p => ({...p, name:e.target.value}))} placeholder="输入姓名" />
              </FormField>
              <FormField label="年龄">
                <Input type="number" value={patient.age} onChange={e => setPatient(p => ({...p, age:e.target.value}))} min={1} max={120} />
              </FormField>
              <FormField label="性别">
                <Select value={patient.gender} onChange={e => setPatient(p => ({...p, gender:e.target.value}))}>
                  <option value="male">男</option>
                  <option value="female">女</option>
                </Select>
              </FormField>
              <FormField label="妊娠">
                <Select value={String(patient.is_pregnant)} onChange={e => setPatient(p => ({...p, is_pregnant: e.target.value === 'true'}))}>
                  <option value="false">否</option>
                  <option value="true">是</option>
                </Select>
              </FormField>
            </div>
          </CardBody>
        </Card>

        {/* 处方输入 */}
        <Card>
          <CardHeader
            icon="🌿" title="处方药材"
            extra={<Button variant="ghost" size="sm" onClick={() => setHerbs([{name:'',dosage:'',processing:''}])}>清空</Button>}
          />
          <CardBody noPad>
            <HerbTable herbs={herbs} onChange={setHerbs} />
          </CardBody>
        </Card>

        {/* 快速预设 */}
        <Card>
          <CardHeader icon="⚡" title="快速预设" />
          <CardBody>
            <div className={styles.presetChips}>
              {Object.entries(PRESETS).map(([k, p]) => (
                <div key={k} className={styles.presetChip} onClick={() => loadPreset(k)}>{p.label}</div>
              ))}
            </div>
          </CardBody>
        </Card>

        <Button variant="primary" size="lg" loading={loading} onClick={submit} style={{ width:'100%' }}>
          {loading ? '推理中…' : '▶ 提交审核'}
        </Button>
      </div>

      {/* ── 右：结果区 ── */}
      <Card style={{ overflow:'hidden' }}>
        <ResultPanel result={result} trace={trace} loading={loading} />
      </Card>
    </div>
  )
}
