# TCMbookAgent 运维监控方案

## 架构概览

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   TCM Agent     │     │   TCM RAG       │     │   Node Exporter │
│   :8000         │     │   :8001         │     │   :9100         │
└────────┬────────┘     └────────┬────────┘     └────────┬────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────▼─────────────┐
                    │      Prometheus           │
                    │      :9090                │
                    └─────────────┬─────────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         │                        │                        │
┌────────▼────────┐     ┌────────▼────────┐     ┌────────▼────────┐
│     Grafana     │     │      Loki       │     │    Alertmanager │
│    :3000        │     │    :3100        │     │    :9093        │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

## 快速启动

### 1. 启动监控栈

```bash
cd monitoring
docker-compose -f docker-compose.monitoring.yml up -d
```

### 2. 访问界面

| 服务 | 地址 | 默认账号 |
|------|------|---------|
| Prometheus | http://localhost:9090 | - |
| Grafana | http://localhost:3000 | admin/tcm-admin |
| Loki | http://localhost:3100 | - |

### 3. 在应用代码中集成指标

```python
from services.monitoring import init_metrics

# 在 FastAPI 应用启动时初始化
app = FastAPI()
init_metrics(app, books_count=15, chunks_count=30992)
```

## 核心指标说明

### HTTP 请求指标
- `tcm_http_requests_total` - 总请求数（按方法、端点、状态码分类）
- `tcm_http_request_duration_seconds` - 请求延迟分布

### RAG 检索指标
- `tcm_rag_retrieve_total` - 检索请求总数（按检索模式分类）
- `tcm_rag_retrieve_duration_seconds` - 检索延迟
- `tcm_rag_results_count` - 返回结果数量

### Agent 工作流指标
- `tcm_agent_workflow_total` - 工作流执行次数（按意图分类）
- `tcm_agent_workflow_duration_seconds` - 工作流执行时间
- `tcm_agent_translation_duration_seconds` - 翻译步骤耗时

### 业务指标
- `tcm_books_indexed` - 索引书籍数量
- `tcm_chunks_indexed` - 索引文档块数量
- `tcm_cache_hit_rate` - 缓存命中率

### 系统指标
- `tcm_system_cpu_percent` - CPU使用率
- `tcm_system_memory_mb` - 内存使用量(MB)

## 测试基准数据

基于 `results/performance_report_20260509_095138.md`：

| 指标 | 基线值 | 告警阈值 |
|------|--------|---------|
| Agent /health 平均响应 | 7.8ms | >100ms |
| RAG /health 平均响应 | 8.8ms | >100ms |
| RAG 检索平均响应 | 383.9ms | >2000ms |
| Agent /ask 平均响应 | 0.4s | >5s |
| 并发检索 QPS | 2.6-2.8 | <1.0 |
| 并发 Agent QPS | 2.6 | <1.0 |

## 告警规则

| 告警名称 | 条件 | 级别 |
|---------|------|------|
| TCMServiceDown | 服务宕机 >1min | Critical |
| TCMHighErrorRate | 错误率 >10% | Warning |
| TCMHighLatency | P95延迟 >5s | Warning |
| TCMRAGSlow | RAG检索P95 >2s | Warning |
| TCMCpuHigh | CPU >80% | Warning |
| TCMMemoryHigh | 内存 >85% | Warning |

## 日志查询示例

在 Grafana 中查询 Loki 日志：

```logql
# 查询 Agent 服务错误日志
{job="tcm-agent"} |= "ERROR"

# 查询 RAG 检索日志
{job="tcm-rag"} |= "检索"

# 查询特定查询的日志
{job="tcm-agent"} |= "四君子汤"
```