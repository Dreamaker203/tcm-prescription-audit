import styles from './UI.module.css'

/* ── Tag / Badge ── */
export function Tag({ type = 'default', children, style }) {
  return <span className={`${styles.tag} ${styles[`tag_${type}`]}`} style={style}>{children}</span>
}

/* ── Severity Tag ── */
const SEV_MAP = { critical:'critical', high:'high', medium:'medium', low:'medium', ok:'ok', warning:'high' }
export function SeverityTag({ severity }) {
  const t = SEV_MAP[severity] || 'default'
  const labels = { critical:'严重', high:'警告', medium:'提示', ok:'通过' }
  return <Tag type={t}>{(severity || '').toUpperCase()} {labels[t] || ''}</Tag>
}

/* ── Button ── */
export function Button({ variant = 'ghost', size = 'md', loading, disabled, onClick, children, style, className = '' }) {
  return (
    <button
      className={`${styles.btn} ${styles[`btn_${variant}`]} ${styles[`btn_${size}`]} ${className}`}
      style={style}
      disabled={disabled || loading}
      onClick={onClick}
    >
      {loading && <span className={styles.spinner} />}
      {children}
    </button>
  )
}

/* ── Card ── */
export function Card({ children, style, className = '' }) {
  return <div className={`${styles.card} ${className}`} style={style}>{children}</div>
}
export function CardHeader({ icon, title, extra, children }) {
  return (
    <div className={styles.cardHeader}>
      {icon && <span className={styles.cardIcon}>{icon}</span>}
      {title && <span className={styles.cardTitle}>{title}</span>}
      {children}
      {extra && <div className={styles.cardExtra}>{extra}</div>}
    </div>
  )
}
export function CardBody({ children, style, noPad }) {
  return <div className={noPad ? styles.cardBodyNoPad : styles.cardBody} style={style}>{children}</div>
}

/* ── FormField ── */
export function FormField({ label, hint, children }) {
  return (
    <div className={styles.formField}>
      {label && <label className={styles.formLabel}>{label}</label>}
      {children}
      {hint && <span className={styles.formHint}>{hint}</span>}
    </div>
  )
}
export function Input({ ...props }) {
  return <input className={styles.input} {...props} />
}
export function Select({ children, ...props }) {
  return <select className={styles.select} {...props}>{children}</select>
}

/* ── Divider ── */
export function Divider({ style }) {
  return <hr className={styles.divider} style={style} />
}

/* ── Empty state ── */
export function Empty({ icon = '🏮', title, desc }) {
  return (
    <div className={styles.empty}>
      <div className={styles.emptyIcon}>{icon}</div>
      {title && <div className={styles.emptyTitle}>{title}</div>}
      {desc  && <div className={styles.emptyDesc}>{desc}</div>}
    </div>
  )
}

/* ── Spinner ── */
export function Spinner({ size = 16 }) {
  return <span className={styles.spinnerIcon} style={{ width: size, height: size }} />
}

/* ── Modal ── */
export function Modal({ open, title, onClose, children, width = 540 }) {
  if (!open) return null
  return (
    <div className={styles.modalBackdrop} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={styles.modal} style={{ width }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>{title}</span>
          <button className={styles.modalClose} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>{children}</div>
      </div>
    </div>
  )
}

/* ── Toast container ── */
export function ToastContainer({ toasts }) {
  return (
    <div className={styles.toastContainer}>
      {toasts.map(t => (
        <div key={t.id} className={`${styles.toast} ${styles[`toast_${t.type}`]}`}>
          <span>{t.type === 'success' ? '✓' : t.type === 'error' ? '✕' : 'ℹ'}</span>
          {t.message}
        </div>
      ))}
    </div>
  )
}

/* ── Status indicator ── */
export function StatusDot({ status }) {
  return <span className={`${styles.statusDot} ${styles[`dot_${status}`]}`} />
}
