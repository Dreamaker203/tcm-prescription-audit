import { useState, useEffect } from 'react'
import { healthCheck } from '../../api/audit'
import styles from './Layout.module.css'

const NAV_ITEMS = [
  { key:'audit',      icon:'📋', label:'单处方审核',  group:'核心功能' },
  { key:'cross',      icon:'🔗', label:'跨处方审核',  group:'核心功能' },
  { key:'batch',      icon:'📦', label:'批量审核',    group:'核心功能' },
  { key:'herbs',      icon:'🌱', label:'药材知识库',  group:'知识与规则' },
  { key:'rules',      icon:'⚖️', label:'规则管理',    group:'知识与规则' },
  { key:'stats',      icon:'📊', label:'统计面板',    group:'系统' },
  { key:'visualizer', icon:'🔬', label:'引擎可视化',  group:'系统' },
  { key:'help',       icon:'❓', label:'帮助文档',    group:'系统' },
]

const PAGE_TITLES = {
  audit:'单处方审核', cross:'跨处方审核', batch:'批量审核',
  herbs:'药材知识库', rules:'规则管理',
  stats:'统计面板', visualizer:'引擎可视化', help:'帮助文档'
}

export function AppShell({ currentPage, onNavigate, children }) {
  const [collapsed, setCollapsed] = useState(false)
  const [apiStatus, setApiStatus] = useState('checking') // checking | online | offline

  useEffect(() => {
    checkHealth()
  }, [])

  async function checkHealth() {
    setApiStatus('checking')
    try {
      await healthCheck()
      setApiStatus('online')
    } catch {
      setApiStatus('offline')
    }
  }

  const groups = [...new Set(NAV_ITEMS.map(n => n.group))]

  return (
    <div className={`${styles.shell} ${collapsed ? styles.collapsed : ''}`}>

      {/* ── Header ── */}
      <header className={styles.header}>
        <div className={styles.headerLogo}>
          <div className={styles.logoIcon}>🌿</div>
          <div className={`${styles.logoText} ${collapsed ? styles.logoHidden : ''}`}>
            <span>中医处方智能审核系统</span>
            <small>TCM AUDIT ENGINE v0.6</small>
          </div>
        </div>

        <button className={styles.toggleBtn} onClick={() => setCollapsed(v => !v)} title="折叠侧边栏">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
            <rect x="1" y="3"   width="14" height="1.5" rx=".75"/>
            <rect x="1" y="7.25" width="14" height="1.5" rx=".75"/>
            <rect x="1" y="11.5" width="14" height="1.5" rx=".75"/>
          </svg>
        </button>

        <div className={styles.breadcrumb}>
          <span className={styles.pageTitle}>{PAGE_TITLES[currentPage]}</span>
        </div>

        <div className={styles.headerRight}>
          <button
            className={`${styles.apiStatus} ${styles[`api_${apiStatus}`]}`}
            onClick={checkHealth}
            title="点击重新检测连接"
          >
            <span className={`${styles.apiDot} ${styles[`dot_${apiStatus}`]}`} />
            <span>{apiStatus === 'online' ? '已连接' : apiStatus === 'offline' ? '离线' : '检测中…'}</span>
          </button>
          <div className={styles.userBadge}>
            <div className={styles.avatar}>医</div>
            <span>审核员</span>
          </div>
        </div>
      </header>

      {/* ── Sidebar ── */}
      <aside className={styles.sidebar}>
        {groups.map(group => (
          <div key={group} className={styles.navGroup}>
            <div className={`${styles.navLabel} ${collapsed ? styles.navLabelHidden : ''}`}>{group}</div>
            {NAV_ITEMS.filter(n => n.group === group).map(item => (
              <button
                key={item.key}
                className={`${styles.navItem} ${currentPage === item.key ? styles.navActive : ''}`}
                onClick={() => onNavigate(item.key)}
                title={collapsed ? item.label : ''}
              >
                <span className={styles.navIcon}>{item.icon}</span>
                <span className={`${styles.navLabel2} ${collapsed ? styles.navLabel2Hidden : ''}`}>{item.label}</span>
              </button>
            ))}
          </div>
        ))}
      </aside>

      {/* ── Main ── */}
      <main className={styles.main}>{children}</main>
    </div>
  )
}

/** 每个页面的滚动容器 */
export function PageContainer({ children }) {
  return <div className={styles.pageContainer}>{children}</div>
}
