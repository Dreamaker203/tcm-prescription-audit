# 中医处方智能审核系统前端 v0.6

## 技术栈

| 层次 | 技术 | 用途 |
|------|------|------|
| 框架 | React 18 + Vite | 组件化 UI，快速开发构建 |
| 样式 | CSS Modules | 样式局部隔离，避免命名冲突 |
| HTTP | Axios | REST API 封装，统一拦截器 |
| 图表 | Recharts | 统计面板数据可视化 |
| 字体 | Noto Serif SC / Noto Sans SC / JetBrains Mono | 中文衬线+无衬线+等宽 |

## 项目结构

```
src/
├── api/
│   ├── client.js          # Axios 实例，基础 URL + 拦截器
│   └── audit.js           # 所有审核相关接口
├── components/
│   ├── UI/                # 通用组件（Button, Card, Modal, Tag, Toast…）
│   ├── Layout/            # AppShell, Header, Sidebar, PageContainer
│   ├── Audit/             # HerbTable（药材输入）, ResultPanel（审核结果+推理链）
│   └── Batch/             # 批量审核样式
├── pages/
│   ├── AuditPage.jsx      # 单处方审核
│   ├── CrossPage.jsx      # 跨处方审核
│   ├── BatchPage.jsx      # 批量审核
│   ├── HerbsPage.jsx      # 药材知识库
│   └── RulesStatsHelpPage.jsx  # 规则管理 / 统计 / 帮助
├── hooks/
│   └── useToast.js        # 全局消息提示 Hook
├── utils/
│   └── presets.js         # 预设处方数据 / 演示数据
└── styles/
    ├── tokens.css          # 设计变量（颜色、间距、字体）
    └── global.css          # 全局重置 + 基础样式
```

## 快速启动

```bash
# 1. 安装依赖
npm install

# 2. 启动开发服务器（默认 http://localhost:3000）
npm run dev

# 3. 构建生产版本
npm run build
```

## 后端接口对应

| 前端功能 | 接口 | 说明 |
|---------|------|------|
| 单处方审核 | POST /audit/trace | 返回 result + trace + network |
| 跨处方审核 | POST /audit/trace/session | 返回 single_results + cross_result + network |
| 批量审核   | POST /audit | 仅返回 result（无 trace） |
| 引擎统计   | GET /stats | 返回各类节点数量 |
| 健康检查   | GET /health | 返回 {status: "ok"} |

## 设计理念

界面采用「**宣纸 × 墨绿**」视觉语言：
- 背景：F7F3EC 宣纸米色，带极细纸纹噪点
- 侧边栏：1A2B22 深墨绿，呼应传统中医书籍封面
- 标题字体：Noto Serif SC，接近宋体书卷感
- 数据字体：JetBrains Mono，精密仪器感
- 严重等级色彩：朱砂红 / 琥珀橙 / 松绿 / 青金蓝
