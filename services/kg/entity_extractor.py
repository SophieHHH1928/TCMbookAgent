"""
实体和关系抽取
使用 LLM 从古籍文本中抽取中医实体和关系
"""
import os
import json
import logging
from typing import List, Dict, Tuple
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


# 实体抽取提示词
ENTITY_EXTRACTION_PROMPT = """你是一位中医知识图谱构建专家。请从以下古籍文本中抽取中医实体。

**实体类型：**
1. Formula（方剂）：如"四君子汤"、"六味地黄丸"
2. Herb（药材）：如"人参"、"黄芪"、"当归"
3. Symptom（症状）：如"乏力"、"舌苔厚腻"、"脉浮"
4. Disease（病症）：如"脾虚"、"气虚"、"血虚"
5. Theory（理论）：如"脾主运化"、"气血津液"

**输出格式：**
只输出 JSON，不要有任何其他文字：
{
  "formulas": ["方剂1", "方剂2"],
  "herbs": ["药材1", "药材2"],
  "symptoms": ["症状1", "症状2"],
  "diseases": ["病症1", "病症2"],
  "theories": ["理论1", "理论2"]
}

**文本：**
{text}

**要求：**
- 只抽取明确出现的实体，不要推测
- 实体名称要规范化（如"人参"而不是"参"）
- 如果某类实体不存在，返回空列表
"""


# 关系抽取提示词
RELATION_EXTRACTION_PROMPT = """你是一位中医知识图谱构建专家。请从以下古籍文本中抽取实体之间的关系。

**已识别的实体：**
{entities}

**关系类型：**
1. TREATS：方剂治疗病症（如：四君子汤 TREATS 脾虚）
2. CONTAINS：方剂包含药材（如：四君子汤 CONTAINS 人参）
3. CAUSES：病症导致症状（如：脾虚 CAUSES 乏力）
4. RELATED_TO：理论相关（如：脾主运化 RELATED_TO 气血生化）

**输出格式：**
只输出 JSON，不要有任何其他文字：
{
  "relations": [
    {
      "from": "实体1",
      "from_type": "Formula|Herb|Symptom|Disease|Theory",
      "to": "实体2",
      "to_type": "Formula|Herb|Symptom|Disease|Theory",
      "relation": "TREATS|CONTAINS|CAUSES|RELATED_TO",
      "properties": {"dosage": "剂量（可选）"}
    }
  ]
}

**文本：**
{text}

**要求：**
- 只抽取文本中明确表达的关系
- 关系必须在已识别的实体之间
- 如果是药材剂量，在 properties 中标注
"""


class EntityExtractor:
    """实体抽取器"""

    def __init__(self):
        """初始化"""
        self.client = OpenAI(
            api_key=os.getenv("QWEN_API_KEY"),
            base_url=os.getenv("QWEN_API_BASE")
        )
        self.model = "qwen-max"

    def extract_entities(self, text: str) -> Dict[str, List[str]]:
        """
        从文本中抽取实体

        Args:
            text: 古籍文本

        Returns:
            实体字典
        """
        try:
            prompt = ENTITY_EXTRACTION_PROMPT.format(text=text[:2000])  # 限制长度

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=1000
            )

            result_text = response.choices[0].message.content.strip()
            entities = json.loads(result_text)

            logger.info(f"抽取实体成功: {len(entities.get('formulas', []))} 方剂, "
                       f"{len(entities.get('herbs', []))} 药材, "
                       f"{len(entities.get('diseases', []))} 病症")

            return entities

        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}, 原始响应: {result_text}")
            return {"formulas": [], "herbs": [], "symptoms": [], "diseases": [], "theories": []}
        except Exception as e:
            logger.error(f"实体抽取失败: {e}")
            return {"formulas": [], "herbs": [], "symptoms": [], "diseases": [], "theories": []}

    def extract_relations(self, text: str, entities: Dict[str, List[str]]) -> List[Dict]:
        """
        从文本中抽取关系

        Args:
            text: 古籍文本
            entities: 已识别的实体

        Returns:
            关系列表
        """
        try:
            # 格式化实体列表
            entities_str = json.dumps(entities, ensure_ascii=False, indent=2)
            prompt = RELATION_EXTRACTION_PROMPT.format(
                text=text[:2000],
                entities=entities_str
            )

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=1500
            )

            result_text = response.choices[0].message.content.strip()
            result = json.loads(result_text)
            relations = result.get("relations", [])

            logger.info(f"抽取关系成功: {len(relations)} 条")

            return relations

        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}, 原始响应: {result_text}")
            return []
        except Exception as e:
            logger.error(f"关系抽取失败: {e}")
            return []

    def extract_from_text(self, text: str, book_name: str) -> Tuple[Dict, List]:
        """
        从文本中抽取实体和关系

        Args:
            text: 古籍文本
            book_name: 书名

        Returns:
            (实体字典, 关系列表)
        """
        # 1. 抽取实体
        entities = self.extract_entities(text)

        # 2. 抽取关系
        relations = self.extract_relations(text, entities)

        # 3. 为所有实体添加书籍来源
        for entity_type in entities:
            for entity_name in entities[entity_type]:
                relations.append({
                    "from": entity_name,
                    "from_type": entity_type.rstrip('s').capitalize(),  # formulas -> Formula
                    "to": book_name,
                    "to_type": "Book",
                    "relation": "MENTIONED_IN",
                    "properties": {}
                })

        return entities, relations


# 规则基础的实体抽取（作为备用）
class RuleBasedExtractor:
    """基于规则的实体抽取器（快速但不够准确）"""

    def __init__(self):
        """初始化"""
        # 常见方剂关键词
        self.formula_keywords = ["汤", "丸", "散", "膏", "丹", "饮"]
        # 常见药材
        self.common_herbs = [
            "人参", "黄芪", "当归", "白术", "茯苓", "甘草", "川芎", "熟地",
            "生地", "麦冬", "五味子", "山药", "山茱萸", "泽泻", "牡丹皮",
            "柴胡", "黄芩", "半夏", "陈皮", "枳实", "厚朴", "大黄", "芒硝"
        ]
        # 常见病症
        self.common_diseases = [
            "脾虚", "气虚", "血虚", "阳虚", "阴虚", "肾虚", "肝郁", "痰湿",
            "血瘀", "气滞", "湿热", "风寒", "风热", "暑湿"
        ]

    def extract_formulas(self, text: str) -> List[str]:
        """抽取方剂"""
        formulas = []
        # 简单规则：查找包含方剂关键词的词组
        import re
        for keyword in self.formula_keywords:
            pattern = f"[\\u4e00-\\u9fa5]{{2,8}}{keyword}"
            matches = re.findall(pattern, text)
            formulas.extend(matches)
        return list(set(formulas))

    def extract_herbs(self, text: str) -> List[str]:
        """抽取药材"""
        herbs = []
        for herb in self.common_herbs:
            if herb in text:
                herbs.append(herb)
        return list(set(herbs))

    def extract_diseases(self, text: str) -> List[str]:
        """抽取病症"""
        diseases = []
        for disease in self.common_diseases:
            if disease in text:
                diseases.append(disease)
        return list(set(diseases))

    def extract_from_text(self, text: str, book_name: str) -> Tuple[Dict, List]:
        """
        从文本中抽取实体（规则方法）

        Args:
            text: 古籍文本
            book_name: 书名

        Returns:
            (实体字典, 关系列表)
        """
        entities = {
            "formulas": self.extract_formulas(text),
            "herbs": self.extract_herbs(text),
            "symptoms": [],
            "diseases": self.extract_diseases(text),
            "theories": []
        }

        # 生成 MENTIONED_IN 关系
        relations = []
        for entity_type in entities:
            for entity_name in entities[entity_type]:
                relations.append({
                    "from": entity_name,
                    "from_type": entity_type.rstrip('s').capitalize(),
                    "to": book_name,
                    "to_type": "Book",
                    "relation": "MENTIONED_IN",
                    "properties": {}
                })

        return entities, relations
