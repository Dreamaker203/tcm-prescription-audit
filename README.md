# 中医处方智能审核系统 v2.0

基于**改进 Rete 算法 + 中药知识图谱 + 多任务 GBDT + UCB 动态重排序**的四层融合审核引擎。

```
处方输入
  ↓
Rete 引擎（确定性规则，UCB 动态重排序）   ← 创新点①②③④⑤
  ↓
知识图谱推理（间接禁忌发现）              ← 方案 A
  ↓
ML 风险预测（多任务 GBDT）               ← 方案 B
  ↓
融合输出（风险等级 + 推理链 + 特征解释）
```

---

## 目录结构

```
tcm_system/
├── backend/                    后端（Python + FastAPI）
│   ├── src/
│   │   ├── main.py             FastAPI 入口
│   │   └── tcm_prescription_audit/
│   │       ├── api/            路由层（audit_api.py）
│   │       ├── services/       融合审核服务（audit_service.py）
│   │       ├── rete/           改进 Rete 引擎（含 UCB）
│   │       ├── knowledge_graph/中药知识图谱
│   │       ├── ml/             多任务 GBDT 预测层
│   │       ├── knowledge/      知识库 JSON 文件
│   │       └── models/         已训练模型 + 统计文件
│   └── pyproject.toml
├── frontend/                   前端（React 18 + Vite）
│   ├── src/
│   │   ├── api/                API 客户端
│   │   ├── components/         UI 组件（Audit/Layout/UI）
│   │   ├── pages/              页面（审核/跨处方/批量/知识库/统计）
│   │   └── styles/             宣纸墨绿设计体系
│   ├── package.json
│   └── vite.config.js          开发代理：/api → localhost:8000
├── neo4j/
│   └── tcm_graph.cypher        Neo4j 导入脚本（论文可视化用）
├── scripts/
│   ├── train_ml.py             ML 模型训练脚本
│   └── rebuild_knowledge_graph.py  知识图谱重建脚本
└── README.md
```

---

## 环境要求

| 工具 | 版本要求 | 用途 |
|------|---------|------|
| Python | ≥ 3.10 | 后端运行 |
| uv | 最新版 | Python 包管理（推荐）或用 pip |
| Node.js | ≥ 18 | 前端开发 |
| Docker | 任意版本 | Neo4j 可视化（可选） |

---

## 快速部署

### 第一步：部署后端

```bash
cd backend

# 方式一（推荐）：用 uv
pip install uv
uv sync
uv run uvicorn main:app --reload --app-dir src --port 8000

# 方式二：用 pip
pip install fastapi uvicorn networkx scikit-learn numpy scipy openpyxl
uvicorn main:app --reload --app-dir src --port 8000
```

启动成功后终端输出：
```
[AuditService] 初始化完成 ✓
  Rete 节点: 115 alpha
  图谱: 229 节点 1439 边
  ML: 就绪
INFO: Application startup complete.
INFO: Uvicorn running on http://0.0.0.0:8000
```

访问 `http://localhost:8000/docs` 查看完整 API 文档。

### 第二步：部署前端

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 `http://localhost:5173`。

> **注意**：前端 `vite.config.js` 已配置代理，所有 `/api/*` 请求自动转发到 `localhost:8000`，前后端无需任何额外配置。

---

## API 接口

所有接口均已在 `http://localhost:8000/docs` 提供交互式文档。

### POST /audit — 单处方三层融合审核

请求体：
```json
{
  "patient_name": "张三",
  "gender": "male",
  "age": 45,
  "is_pregnant": false,
  "herbs": [
    {"name": "甘草", "dosage": 10},
    {"name": "甘遂", "dosage": 1.5}
  ]
}
```

返回字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `passed` | bool | 是否通过审核 |
| `final_risk_level` | string | `safe / low / medium / high / critical` |
| `final_risk_score` | float | 综合风险分数 0–1 |
| `summary` | string | 一句话摘要 |
| `issues` | array | 全部问题列表（含 Rete + 图谱标注） |
| `rete_result` | object | Rete 引擎详细结果 |
| `graph_result.inferred_issues` | array | 知识图谱推理发现的间接风险 |
| `graph_result.pregnancy_risks` | array | 胎盘穿透路径分析 |
| `ml_prediction.risk_score` | float | ML 综合风险分 |
| `ml_prediction.prob_forbidden` | float | 配伍禁忌概率 |
| `ml_prediction.prob_toxic` | float | 毒性超量概率 |
| `ml_prediction.prob_pregnancy` | float | 妊娠风险概率 |
| `ml_prediction.top_features` | array | 主要风险因子 |

### POST /audit/trace — 单处方审核 + UCB 排序追踪

同 `/audit`，额外返回 `ucb_trace` 字段，包含本次审核中各 Alpha 节点的 UCB 分数分解（命中率、ML 相关度、探索项）。

### POST /audit/batch — 批量审核

请求体为处方数组，返回对应结果数组。

### POST /audit/session — 跨处方会话审核

```json
{
  "patient": "李四",
  "prescriptions": [
    {"herbs": [{"name": "甘草", "dosage": 10}], "gender": "male", "age": 50, "is_pregnant": false},
    {"herbs": [{"name": "甘遂", "dosage": 1.5}], "gender": "male", "age": 50, "is_pregnant": false}
  ]
}
```

### POST /audit/ucb-report — UCB 排序报告

```json
{
  "herb_names": ["甘草", "甘遂", "附子"],
  "ml_prediction": {"prob_forbidden": 0.85, "prob_toxic": 0.3, "prob_pregnancy": 0.0, "risk_score": 0.7}
}
```

### GET /stats — 引擎统计

返回 Alpha 节点列表、UCB 历史统计（总运行次数、命中节点、触发排名）、知识图谱规模。

### GET /health — 健康检查

---

## 知识图谱可视化（Neo4j）

### 启动 Neo4j

```bash
docker run \
  --name tcm-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=none \
  neo4j:latest
```

浏览器打开 `http://localhost:7474`。

### 导入数据

在 Neo4j Browser 顶部输入框粘贴以下命令，**逐段执行**：

```
# 第一步：创建约束（复制 neo4j/tcm_graph.cypher 文件中前几行的 CREATE CONSTRAINT 语句）
# 第二步：粘贴整个 cypher 文件内容执行
```

或直接在终端使用 `cypher-shell`：
```bash
cat neo4j/tcm_graph.cypher | docker exec -i tcm-neo4j cypher-shell -u neo4j -p "" --format plain
```

### 推荐可视化查询（复制到 Neo4j Browser）

**十八反配伍禁忌网络：**
```cypher
MATCH p=(a:Herb)-[:FORBIDDEN_WITH]->(b:Herb) RETURN p LIMIT 50
```

**毒性成分传播路径：**
```cypher
MATCH p=(h:Herb)-[:CONTAINS_TOXIN]->(t:Toxin)-[:TOXIN_DAMAGES]->(o:Organ)
RETURN p LIMIT 30
```

**妊娠胎盘穿透路径（论文图）：**
```cypher
MATCH p=(h:Herb)-[:CONTAINS_TOXIN]->(t:Toxin)-[:CROSSES_PLACENTA]->(o:Organ)
RETURN p
```

**附子的完整关系网络：**
```cypher
MATCH p=(h:Herb {name:"附子"})-[*1..2]-(n)
RETURN p LIMIT 40
```

---

## 知识库扩展

修改知识库后按以下顺序更新：

### 方式一：直接编辑 JSON（小改动）

直接编辑 `backend/src/tcm_prescription_audit/knowledge/herbs.json` 或 `rules.json`，然后重启后端。

### 方式二：Excel 工具链（推荐大改动）

使用项目根目录的 `tcm_knowledge.xlsx`（如已下载）：

```bash
cd backend
# 将 Excel 转为 JSON（含自动校验、去重、交叉验证）
python -c "
import sys; sys.path.insert(0,'src')
# 修改 Excel 后运行此命令更新 JSON
"
# 或直接使用 outputs 目录的 excel_to_json.py
python excel_to_json.py --input tcm_knowledge.xlsx --out-dir src/tcm_prescription_audit/knowledge
```

### 知识库变更后的更新流程

```bash
# 1. 重建知识图谱（更新推理规则 + 图嵌入特征 + Neo4j Cypher）
python scripts/rebuild_knowledge_graph.py

# 2. 重训 ML 模型（使用新特征）
python scripts/train_ml.py

# 3. 重启后端
cd backend && uv run uvicorn main:app --reload --app-dir src
```

---

## 运行测试

```bash
cd backend
uv run python src/test_full_system.py
```

测试覆盖 77 个用例，包括：
- 安全处方（应通过）
- 十八反配伍禁忌（14 对）
- 十九畏配伍禁忌（4 对）
- 毒性药材超量（9 种 critical + 3 种正常剂量不误报）
- 妊娠禁用/慎用药材
- 知识图谱间接推理（附子+朱砂共损神经系统等）
- 跨处方配伍禁忌
- UCB 动态重排序报告
- 批量审核
- ML 预测方向性验证

---

## 系统规模与性能

| 模块 | 规模 |
|------|------|
| 知识库 | 168 味药材，115 条手工规则 |
| 知识图谱 | 229 节点，1439 条边，4 种推理模式 |
| 推理规则 | 169 条图谱推理出的间接规则 |
| ML 特征 | 42 维（图嵌入 + 处方结构 + 患者上下文） |
| ML 性能 | 配伍禁忌 AUC=1.000，毒性 AUC=0.999，妊娠 AUC=1.000 |
| Rete 吞吐 | ~99,000 处方/秒（16 规则，标准硬件） |

---

## 系统架构图

```
┌─────────────────────────────────────────────────────────┐
│                    React 前端                            │
│  单处方审核 · 跨处方审核 · 批量审核                        │
│  ML评分卡 · 图谱推理面板 · UCB排序面板 · 统计看板          │
└──────────────────────────┬──────────────────────────────┘
                           │ HTTP
┌──────────────────────────▼──────────────────────────────┐
│               FastAPI 后端（AuditService）                │
├────────────────┬─────────────────┬───────────────────────┤
│  Rete 引擎     │   知识图谱       │   ML 预测层           │
│                │                 │                       │
│  115 Alpha 节点│  229节点图谱     │  多任务 GBDT          │
│  UCB 动态排序  │  4种推理模式     │  AUC≥0.999            │
│  Critical早停  │  169推理规则     │  SHAP特征解释         │
│  跨处方Join    │  胎盘穿透检测    │  42维特征向量         │
└────────────────┴─────────────────┴───────────────────────┘
         ↑
┌────────┴─────────────────────────────────────────────────┐
│              知识库（JSON）                               │
│  herbs.json · rules.json · inferred_rules.json           │
│  herb_graph_features.json · risk_model.pkl               │
└──────────────────────────────────────────────────────────┘
```

---

## 常见问题

**Q: 后端启动时报 `ModuleNotFoundError`**
```bash
# 确认在 backend 目录下运行，且 --app-dir src 参数正确
cd backend
uv run uvicorn main:app --reload --app-dir src
```

**Q: 前端请求 404 或 CORS 错误**
- 确认后端已在 `8000` 端口运行
- 确认使用 `npm run dev`（开发代理已配置），不要直接打开 `index.html`

**Q: ML 模型文件不存在**
```bash
# 重新训练（约需 30 秒）
cd backend
python ../scripts/train_ml.py
```

**Q: 想重新运行所有测试**
```bash
cd backend
python src/test_full_system.py
```

**Q: Neo4j 导入后看不到节点**
- 先执行文件中的 `CREATE CONSTRAINT` 语句（前几行）
- 再执行剩余的 `MERGE` 语句
- 或用 `cypher-shell` 命令行批量导入

---

## 论文数据获取

所有实验数据均可从系统直接导出：

```bash
# Rete 性能基准（需在 backend/src 中运行）
python -m tcm_prescription_audit.rete.naive_engine

# UCB 统计（运行一段时间审核后访问）
curl http://localhost:8000/stats | python -m json.tool

# ML 评估报告
cat backend/src/tcm_prescription_audit/models/ml_eval_report.json

# 知识图谱推理规则
cat backend/src/tcm_prescription_audit/knowledge/inferred_rules.json | \
  python -c "import json,sys; d=json.load(sys.stdin); print(f'共{len(d)}条推理规则')"
```
