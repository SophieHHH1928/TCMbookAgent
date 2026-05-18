# 知识图谱模块使用指南

## 概述

知识图谱模块使用 Neo4j 存储和查询中医实体及其关系，为系统提供结构化的知识支持。

## 架构

```
┌─────────────────────────────────────────────────────────┐
│                   知识图谱层 (Neo4j)                     │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐             │
│  │  方剂    │  │  药材    │  │  病症    │             │
│  │ Formula  │  │  Herb    │  │ Disease  │             │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘             │
│       │             │             │                     │
│       └─────CONTAINS─────┘        │                     │
│       └──────────TREATS───────────┘                     │
└─────────────────────────────────────────────────────────┘
```

## 实体类型

- **Formula**（方剂）：四君子汤、六味地黄丸
- **Herb**（药材）：人参、黄芪、当归
- **Symptom**（症状）：乏力、舌苔厚腻
- **Disease**（病症）：脾虚、气虚、血虚
- **Theory**（理论）：脾主运化、气血津液
- **Book**（古籍）：黄帝内经、伤寒论

## 关系类型

- **TREATS**：方剂 → 病症
- **CONTAINS**：方剂 → 药材（可带剂量）
- **CAUSES**：病症 → 症状
- **RELATED_TO**：理论 ↔ 理论
- **MENTIONED_IN**：实体 → 古籍

## 安装和配置

### 1. 安装 Neo4j

**macOS (Homebrew)**:
```bash
brew install neo4j
```

**Docker**:
```bash
docker run -d \
  --name neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your_password \
  neo4j:latest
```

### 2. 启动 Neo4j

```bash
# Homebrew
neo4j start

# Docker
docker start neo4j
```

### 3. 配置环境变量

编辑 `.env` 文件：
```bash
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password
```

### 4. 安装 Python 依赖

```bash
pip install neo4j>=5.15.0
```

## 构建知识图谱

### 方法 1：规则抽取（快速，推荐测试）

```bash
python scripts/build_kg.py --method rule --max-books 10
```

- 使用规则匹配抽取实体
- 速度快，适合快速测试
- 准确度较低

### 方法 2：LLM 抽取（准确，推荐生产）

```bash
python scripts/build_kg.py --method llm --max-books 50
```

- 使用 Qwen-Max 抽取实体和关系
- 准确度高，但速度较慢
- 需要消耗 API 额度

### 参数说明

- `--method`: 抽取方法（`rule` 或 `llm`）
- `--max-books`: 最大处理书籍数量（测试用）
- `--clear`: 清空现有数据

### 示例

```bash
# 测试：处理 5 本书，使用规则抽取
python scripts/build_kg.py --method rule --max-books 5

# 生产：处理所有书籍，使用 LLM 抽取
python scripts/build_kg.py --method llm

# 重建：清空并重新构建
python scripts/build_kg.py --method llm --clear
```

## 工作流集成

知识图谱已集成到主工作流中：

```
Intent → Retrieve → KG Query → Translate → Explain → Synthesize
                        ↓
                  查询相关实体
                  - 方剂详情
                  - 相关药材
                  - 治疗病症
```

## 查询示例

### Python API

```python
from services.kg.neo4j_client import neo4j_client

# 查询方剂详情
details = neo4j_client.query_formula_details("四君子汤")
print(details)
# {
#   "formula_name": "四君子汤",
#   "herbs": [{"name": "人参", "dosage": "9g"}, ...],
#   "treats": ["脾虚", "气虚"],
#   "books": ["太平惠民和剂局方"]
# }

# 查询相关实体
related = neo4j_client.query_related_entities("人参", max_depth=2)
print(related)
# [
#   {"label": "Formula", "name": "四君子汤", "relationship": "CONTAINS"},
#   {"label": "Disease", "name": "气虚", "relationship": "TREATS"},
#   ...
# ]

# 查询实体间路径
paths = neo4j_client.query_path_between("四君子汤", "脾虚")
print(paths)
```

### Cypher 查询（Neo4j Browser）

访问 http://localhost:7474

```cypher
// 查询所有方剂
MATCH (f:Formula) RETURN f LIMIT 10

// 查询方剂及其药材
MATCH (f:Formula)-[c:CONTAINS]->(h:Herb)
WHERE f.name = '四君子汤'
RETURN f, c, h

// 查询治疗关系
MATCH (f:Formula)-[:TREATS]->(d:Disease)
RETURN f.name AS 方剂, d.name AS 病症

// 统计实体数量
MATCH (n)
RETURN labels(n)[0] AS 类型, count(n) AS 数量
ORDER BY 数量 DESC
```

## 性能优化

### 索引

系统自动创建索引：
```cypher
CREATE INDEX formula_name IF NOT EXISTS FOR (f:Formula) ON (f.name)
CREATE INDEX herb_name IF NOT EXISTS FOR (h:Herb) ON (h.name)
```

### 批量导入

对于大规模数据，使用批量导入：
```python
# 在 build_kg.py 中已实现批量处理
# 每次处理 10 个章节，避免内存溢出
```

## 故障排查

### 问题 1：Neo4j 连接失败

**检查**：
```bash
# 检查 Neo4j 是否运行
neo4j status

# 检查端口
lsof -i :7687
```

**解决**：
```bash
# 重启 Neo4j
neo4j restart

# 检查密码是否正确
# 修改 .env 中的 NEO4J_PASSWORD
```

### 问题 2：构建速度慢

**原因**：LLM 抽取需要调用 API

**解决**：
- 使用 `--method rule` 快速测试
- 使用 `--max-books` 限制数量
- 分批处理，避免超时

### 问题 3：抽取结果不准确

**规则抽取**：
- 调整 `entity_extractor.py` 中的关键词列表
- 添加更多常见实体

**LLM 抽取**：
- 调整提示词（`ENTITY_EXTRACTION_PROMPT`）
- 使用更强的模型（如 qwen-max）

## 监控和维护

### 查看统计信息

```python
from services.kg.neo4j_client import neo4j_client

stats = neo4j_client.get_statistics()
print(stats)
# {
#   'Formula': 150,
#   'Herb': 300,
#   'Disease': 80,
#   'total_relationships': 1200
# }
```

### 备份数据

```bash
# Neo4j 备份
neo4j-admin dump --database=neo4j --to=/path/to/backup.dump

# 恢复
neo4j-admin load --from=/path/to/backup.dump --database=neo4j --force
```

## 最佳实践

1. **测试先行**：先用规则抽取测试 5-10 本书
2. **分批构建**：大规模数据分批处理，避免超时
3. **定期备份**：定期备份 Neo4j 数据库
4. **监控性能**：关注查询响应时间，必要时优化索引
5. **增量更新**：新增古籍时增量构建，无需重建全部

## 扩展功能

### 添加新实体类型

1. 在 `neo4j_client.py` 中添加查询方法
2. 在 `entity_extractor.py` 中添加抽取逻辑
3. 更新提示词

### 添加新关系类型

1. 在 `entity_extractor.py` 的提示词中定义
2. 在 `neo4j_client.py` 中添加查询支持

### 可视化

使用 Neo4j Browser 或第三方工具：
- Neo4j Bloom（官方可视化工具）
- Gephi（开源图可视化）
- D3.js（自定义前端可视化）

## 参考资料

- [Neo4j 官方文档](https://neo4j.com/docs/)
- [Cypher 查询语言](https://neo4j.com/docs/cypher-manual/)
- [Neo4j Python Driver](https://neo4j.com/docs/python-manual/)
