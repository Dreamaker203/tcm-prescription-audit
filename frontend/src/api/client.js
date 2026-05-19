import axios from 'axios'

const client = axios.create({
  baseURL: 'http://127.0.0.1:8000',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' }
})

// 响应拦截器：统一错误处理
client.interceptors.response.use(
  res => res.data,
  err => {
    const msg = err.response?.data?.detail || err.message || '网络错误'
    return Promise.reject(new Error(msg))
  }
)

export default client
