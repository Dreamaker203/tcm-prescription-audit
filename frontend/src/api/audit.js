import client from './client'

/** 单处方审核（三层融合：Rete + 知识图谱 + ML，含 UCB 排序追踪） */
export const auditTrace = (prescription) =>
  client.post('/audit/trace', prescription)

/** 跨处方会话审核 */
export const auditSession = (payload) =>
  client.post('/audit/session', payload)

/** 批量审核 */
export const auditSingle = (prescription) =>
  client.post('/audit', prescription)

/** UCB 动态重排序报告 */
export const getUCBReport = (herbNames, mlPrediction = null) =>
  client.post('/audit/ucb-report', { herb_names: herbNames, ml_prediction: mlPrediction })

/** 健康检查 */
export const healthCheck = () =>
  client.get('/health')

/** 引擎节点统计（含 UCB 统计） */
export const getStats = () =>
  client.get('/stats')
