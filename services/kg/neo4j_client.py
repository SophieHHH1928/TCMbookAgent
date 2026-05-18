"""
Neo4j 数据库连接和操作
"""
import os
import logging
from typing import List, Dict, Optional
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class Neo4jClient:
    """Neo4j 客户端"""

    def __init__(self):
        """初始化 Neo4j 连接"""
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "password")

        try:
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password)
            )
            logger.info(f"Neo4j 连接成功: {self.uri}")
        except Exception as e:
            logger.error(f"Neo4j 连接失败: {e}")
            self.driver = None

    def close(self):
        """关闭连接"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j 连接已关闭")

    def verify_connection(self) -> bool:
        """验证连接"""
        if not self.driver:
            return False

        try:
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS num")
                return result.single()["num"] == 1
        except Exception as e:
            logger.error(f"Neo4j 连接验证失败: {e}")
            return False

    def create_indexes(self):
        """创建索引以提高查询性能"""
        if not self.driver:
            logger.error("Neo4j 未连接")
            return

        indexes = [
            "CREATE INDEX formula_name IF NOT EXISTS FOR (f:Formula) ON (f.name)",
            "CREATE INDEX herb_name IF NOT EXISTS FOR (h:Herb) ON (h.name)",
            "CREATE INDEX symptom_name IF NOT EXISTS FOR (s:Symptom) ON (s.name)",
            "CREATE INDEX disease_name IF NOT EXISTS FOR (d:Disease) ON (d.name)",
            "CREATE INDEX theory_name IF NOT EXISTS FOR (t:Theory) ON (t.name)",
            "CREATE INDEX book_name IF NOT EXISTS FOR (b:Book) ON (b.name)"
        ]

        with self.driver.session() as session:
            for index_query in indexes:
                try:
                    session.run(index_query)
                    logger.info(f"索引创建成功: {index_query[:50]}...")
                except Exception as e:
                    logger.warning(f"索引创建失败: {e}")

    def clear_all(self):
        """清空所有数据（谨慎使用）"""
        if not self.driver:
            logger.error("Neo4j 未连接")
            return

        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            logger.info("Neo4j 数据已清空")

    def create_node(self, label: str, properties: Dict) -> Optional[int]:
        """
        创建节点

        Args:
            label: 节点标签（Formula, Herb, Symptom, Disease, Theory, Book）
            properties: 节点属性

        Returns:
            节点 ID
        """
        if not self.driver:
            logger.error("Neo4j 未连接")
            return None

        query = f"""
        MERGE (n:{label} {{name: $name}})
        SET n += $properties
        RETURN id(n) AS node_id
        """

        with self.driver.session() as session:
            result = session.run(query, name=properties.get("name"), properties=properties)
            record = result.single()
            return record["node_id"] if record else None

    def create_relationship(
        self,
        from_label: str,
        from_name: str,
        to_label: str,
        to_name: str,
        rel_type: str,
        properties: Optional[Dict] = None
    ) -> bool:
        """
        创建关系

        Args:
            from_label: 起始节点标签
            from_name: 起始节点名称
            to_label: 目标节点标签
            to_name: 目标节点名称
            rel_type: 关系类型（TREATS, CONTAINS, CAUSES, RELATED_TO, MENTIONED_IN）
            properties: 关系属性

        Returns:
            是否成功
        """
        if not self.driver:
            logger.error("Neo4j 未连接")
            return False

        properties = properties or {}

        query = f"""
        MATCH (a:{from_label} {{name: $from_name}})
        MATCH (b:{to_label} {{name: $to_name}})
        MERGE (a)-[r:{rel_type}]->(b)
        SET r += $properties
        RETURN r
        """

        with self.driver.session() as session:
            try:
                result = session.run(
                    query,
                    from_name=from_name,
                    to_name=to_name,
                    properties=properties
                )
                return result.single() is not None
            except Exception as e:
                logger.error(f"创建关系失败: {e}")
                return False

    def query_related_entities(
        self,
        entity_name: str,
        entity_label: Optional[str] = None,
        max_depth: int = 2
    ) -> List[Dict]:
        """
        查询相关实体

        Args:
            entity_name: 实体名称
            entity_label: 实体标签（可选，不指定则搜索所有类型）
            max_depth: 最大深度

        Returns:
            相关实体列表
        """
        if not self.driver:
            logger.error("Neo4j 未连接")
            return []

        if entity_label:
            query = f"""
            MATCH path = (start:{entity_label} {{name: $name}})-[*1..{max_depth}]-(related)
            RETURN DISTINCT
                labels(related)[0] AS label,
                related.name AS name,
                type(relationships(path)[0]) AS relationship,
                length(path) AS distance
            ORDER BY distance, label, name
            LIMIT 50
            """
        else:
            query = f"""
            MATCH path = (start {{name: $name}})-[*1..{max_depth}]-(related)
            RETURN DISTINCT
                labels(related)[0] AS label,
                related.name AS name,
                type(relationships(path)[0]) AS relationship,
                length(path) AS distance
            ORDER BY distance, label, name
            LIMIT 50
            """

        with self.driver.session() as session:
            try:
                result = session.run(query, name=entity_name)
                return [
                    {
                        "label": record["label"],
                        "name": record["name"],
                        "relationship": record["relationship"],
                        "distance": record["distance"]
                    }
                    for record in result
                ]
            except Exception as e:
                logger.error(f"查询相关实体失败: {e}")
                return []

    def query_formula_details(self, formula_name: str) -> Optional[Dict]:
        """
        查询方剂详情（包含药材、治疗病症等）

        Args:
            formula_name: 方剂名称

        Returns:
            方剂详情
        """
        if not self.driver:
            logger.error("Neo4j 未连接")
            return None

        query = """
        MATCH (f:Formula {name: $name})
        OPTIONAL MATCH (f)-[c:CONTAINS]->(h:Herb)
        OPTIONAL MATCH (f)-[:TREATS]->(d:Disease)
        OPTIONAL MATCH (f)-[:MENTIONED_IN]->(b:Book)
        RETURN
            f.name AS formula_name,
            f.description AS description,
            collect(DISTINCT {name: h.name, dosage: c.dosage}) AS herbs,
            collect(DISTINCT d.name) AS treats,
            collect(DISTINCT b.name) AS books
        """

        with self.driver.session() as session:
            try:
                result = session.run(query, name=formula_name)
                record = result.single()
                if record:
                    return {
                        "formula_name": record["formula_name"],
                        "description": record["description"],
                        "herbs": [h for h in record["herbs"] if h["name"]],
                        "treats": [d for d in record["treats"] if d],
                        "books": [b for b in record["books"] if b]
                    }
                return None
            except Exception as e:
                logger.error(f"查询方剂详情失败: {e}")
                return None

    def query_path_between(
        self,
        entity1_name: str,
        entity2_name: str,
        max_depth: int = 4
    ) -> List[Dict]:
        """
        查询两个实体之间的路径

        Args:
            entity1_name: 实体1名称
            entity2_name: 实体2名称
            max_depth: 最大深度

        Returns:
            路径列表
        """
        if not self.driver:
            logger.error("Neo4j 未连接")
            return []

        query = f"""
        MATCH path = shortestPath(
            (a {{name: $name1}})-[*1..{max_depth}]-(b {{name: $name2}})
        )
        RETURN [node in nodes(path) | {{label: labels(node)[0], name: node.name}}] AS nodes,
               [rel in relationships(path) | type(rel)] AS relationships
        LIMIT 5
        """

        with self.driver.session() as session:
            try:
                result = session.run(query, name1=entity1_name, name2=entity2_name)
                return [
                    {
                        "nodes": record["nodes"],
                        "relationships": record["relationships"]
                    }
                    for record in result
                ]
            except Exception as e:
                logger.error(f"查询路径失败: {e}")
                return []

    def get_statistics(self) -> Dict:
        """获取图谱统计信息"""
        if not self.driver:
            logger.error("Neo4j 未连接")
            return

        query = """
        MATCH (n)
        RETURN labels(n)[0] AS label, count(n) AS count
        ORDER BY count DESC
        """

        with self.driver.session() as session:
            try:
                result = session.run(query)
                stats = {record["label"]: record["count"] for record in result}

                # 统计关系数量
                rel_query = "MATCH ()-[r]->() RETURN count(r) AS rel_count"
                rel_result = session.run(rel_query)
                stats["total_relationships"] = rel_result.single()["rel_count"]

                return stats
            except Exception as e:
                logger.error(f"获取统计信息失败: {e}")
                return {}


# 全局客户端实例
neo4j_client = Neo4jClient()
