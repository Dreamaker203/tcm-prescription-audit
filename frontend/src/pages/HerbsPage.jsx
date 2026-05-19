import { useState } from 'react'
import { Card, Button, Tag, Modal } from '../components/UI'
import { HERBS_DEMO } from '../utils/presets'
import styles from '../components/Herbs/Herbs.module.css'

export default function HerbsPage() {
  const [search, setSearch]   = useState('')
  const [filter, setFilter]   = useState('')
  const [selected, setSelected] = useState(null)

  const herbs = HERBS_DEMO

  const filtered = herbs.filter(h => {
    const q = search.toLowerCase()
    const matchQ = !q || h.name.includes(q) || h.pinyin?.toLowerCase().includes(q) || h.effects?.includes(q) || h.contraindications?.includes(q)
    const matchF = !filter
      || (filter === 'toxic'      && h.is_toxic)
      || (filter === 'pregnancy'  && !h.pregnancy_safe)
      || (filter === 'controlled' && h.max_dosage <= 3)
    return matchQ && matchF
  })

  return (
    <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
      {/* 搜索栏 */}
      <div style={{ display:'flex', gap:10, alignItems:'center' }}>
        <div style={{ position:'relative', flex:1, maxWidth:400 }}>
          <span style={{ position:'absolute', left:10, top:'50%', transform:'translateY(-50%)', color:'var(--ink-faint)', fontSize:14 }}>🔍</span>
          <input
            className={styles.searchInput}
            type="text"
            placeholder="搜索药材名称、功效、禁忌…"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <select className={styles.filterSelect} value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="">全部分类</option>
          <option value="toxic">有毒药材</option>
          <option value="pregnancy">妊娠禁用</option>
          <option value="controlled">严控剂量</option>
        </select>
        <span style={{ fontSize:12, color:'var(--ink-faint)' }}>{filtered.length} / {herbs.length} 味</span>
      </div>

      {/* 药材网格 */}
      <div className={styles.herbGrid}>
        {filtered.map((h, i) => (
          <div key={i} className={styles.herbCard} onClick={() => setSelected(h)}>
            <div className={styles.herbName}>{h.name}</div>
            <div className={styles.herbPinyin}>{h.pinyin}</div>
            <div className={styles.herbMeta}>
              <span className={styles.dosageBadge}>≤ {h.max_dosage}g</span>
              {h.is_toxic      && <span className={styles.toxicBadge}>⚠ 有毒</span>}
              {!h.pregnancy_safe && <Tag type="high" style={{ fontSize:10 }}>孕妇慎用</Tag>}
            </div>
            {h.effects && <div className={styles.herbEffects}>{h.effects.slice(0, 32)}…</div>}
          </div>
        ))}
      </div>

      {/* 药材详情 Modal */}
      <Modal open={!!selected} title={`${selected?.name}${selected?.pinyin ? ` · ${selected.pinyin}` : ''}`} onClose={() => setSelected(null)} width={460}>
        {selected && (
          <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
            <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
              <span className={styles.dosageBadge}>最大剂量 ≤ {selected.max_dosage}g</span>
              {selected.is_toxic && <span className={styles.toxicBadge}>⚠ 有毒</span>}
              {!selected.pregnancy_safe && <Tag type="high">孕妇慎用</Tag>}
              {selected.pregnancy_safe  && <Tag type="ok">妊娠安全</Tag>}
            </div>
            {selected.effects && (
              <div>
                <div style={{ fontSize:12, color:'var(--ink-light)', marginBottom:5, fontWeight:500 }}>功效主治</div>
                <div style={{ fontSize:13, color:'var(--ink-mid)', lineHeight:1.8 }}>{selected.effects}</div>
              </div>
            )}
            {selected.contraindications && (
              <div>
                <div style={{ fontSize:12, color:'var(--ink-light)', marginBottom:5, fontWeight:500 }}>禁忌事项</div>
                <div style={{ fontSize:13, color:'var(--cinnabar)', lineHeight:1.8 }}>{selected.contraindications}</div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
