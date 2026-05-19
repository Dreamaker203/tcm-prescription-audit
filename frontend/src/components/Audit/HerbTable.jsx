import { Button } from '../UI'
import styles from './Audit.module.css'

export function HerbTable({ herbs, onChange }) {

  function update(idx, field, val) {
    const next = herbs.map((h, i) => i === idx ? { ...h, [field]: val } : h)
    onChange(next)
  }

  function remove(idx) {
    onChange(herbs.filter((_, i) => i !== idx))
  }

  function add() {
    onChange([...herbs, { name: '', dosage: '', processing: '' }])
  }

  return (
    <div>
      <table className={styles.herbTable}>
        <thead>
          <tr>
            <th style={{ width: 36 }}>#</th>
            <th>药材名称</th>
            <th style={{ width: 90 }}>剂量 (g)</th>
            <th style={{ width: 100 }}>炮制方法</th>
            <th style={{ width: 34 }} />
          </tr>
        </thead>
        <tbody>
          {herbs.map((h, i) => (
            <tr key={i}>
              <td className={styles.rowIdx}>{i + 1}</td>
              <td>
                <input
                  className={styles.herbInput}
                  type="text"
                  placeholder="如：甘草"
                  value={h.name}
                  onChange={e => update(i, 'name', e.target.value)}
                  list="herbSuggest"
                />
              </td>
              <td>
                <input
                  className={`${styles.herbInput} ${styles.right}`}
                  type="number"
                  placeholder="g"
                  min="0.01" step="0.5"
                  value={h.dosage}
                  onChange={e => update(i, 'dosage', e.target.value)}
                />
              </td>
              <td>
                <input
                  className={styles.herbInput}
                  type="text"
                  placeholder="如：先煎"
                  value={h.processing}
                  onChange={e => update(i, 'processing', e.target.value)}
                />
              </td>
              <td>
                <button className={styles.delBtn} onClick={() => remove(i)}>×</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ padding: '8px 12px' }}>
        <Button variant="ghost" size="sm" onClick={add} style={{ width: '100%' }}>
          ＋ 添加药材
        </Button>
      </div>
      {/* 药材名称建议 */}
      <datalist id="herbSuggest">
        {['甘草','附子','甘遂','半夏','人参','黄芪','茯苓','当归','朱砂','麝香','黄连','大黄',
          '川芎','白术','熟地黄','生地黄','白芍','柴胡','黄芩','桂枝','细辛','三棱','莪术',
          '贝母','瓜蒌','白蔹','白及','大戟','芫花','海藻','五灵脂','牵牛子','雄黄'].map(n => (
          <option key={n} value={n} />
        ))}
      </datalist>
    </div>
  )
}
