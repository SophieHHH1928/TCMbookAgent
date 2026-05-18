"""
翻译质量评估脚本
对比不同模型的翻译效果：qwen-turbo vs qwen-max
"""
import os
import sys
import json
import time
from typing import List, Dict
from openai import OpenAI
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# API 配置
QWEN_API_KEY = os.getenv("QWEN_API_KEY")
QWEN_API_BASE = os.getenv("QWEN_API_BASE")

# 测试用例：典型中医古籍片段
TEST_CASES = [
    {
        "id": 1,
        "name": "伤寒论经典条文",
        "text": "太阳之为病，脉浮，头项强痛而恶寒。",
        "expected_keywords": ["太阳病", "脉浮", "头项", "恶寒"]
    },
    {
        "id": 2,
        "name": "方剂组成",
        "text": "四君子汤：人参、白术、茯苓、甘草，治脾胃虚弱。",
        "expected_keywords": ["四君子汤", "人参", "白术", "茯苓", "甘草", "脾胃"]
    },
    {
        "id": 3,
        "name": "脉诊描述",
        "text": "脉浮者，病在表也；脉沉者，病在里也。",
        "expected_keywords": ["脉浮", "表", "脉沉", "里"]
    },
    {
        "id": 4,
        "name": "病因病机",
        "text": "风寒客于皮毛，腠理闭塞，卫气不得泄越，故发热而恶寒。",
        "expected_keywords": ["风寒", "皮毛", "腠理", "卫气", "发热", "恶寒"]
    },
    {
        "id": 5,
        "name": "针灸理论",
        "text": "十二经脉，三百六十五络，其血气皆上于面而走空窍。",
        "expected_keywords": ["十二经脉", "血气", "面", "空窍"]
    }
]

# 翻译提示词
TRANSLATE_SYSTEM_PROMPT = """你是专业的中医古籍翻译专家，精通文言文和现代汉语。

**翻译原则**:
1. **准确性第一**: 准确传达原文含义，不增不减
2. **保留术语**: 保留所有中医专业术语（方剂名、药材名、病症名、脉象等）
3. **现代表达**: 使用现代汉语，流畅易懂
4. **不加解释**: 只翻译，不添加任何解释、注释或额外信息
5. **保持结构**: 保持原文的逻辑结构和层次

现在请翻译以下古籍原文："""


def translate_with_model(text: str, model: str, timeout: int = 30) -> Dict:
    """使用指定模型翻译"""
    start = time.time()
    try:
        client = OpenAI(api_key=QWEN_API_KEY, base_url=QWEN_API_BASE)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": TRANSLATE_SYSTEM_PROMPT},
                {"role": "user", "content": text}
            ],
            temperature=0.3,
            max_tokens=1024,
            timeout=timeout
        )
        translation = response.choices[0].message.content.strip()
        elapsed = time.time() - start

        # 统计 token
        prompt_tokens = response.usage.prompt_tokens if response.usage else 0
        completion_tokens = response.usage.completion_tokens if response.usage else 0

        return {
            "success": True,
            "translation": translation,
            "time": round(elapsed, 2),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "success": False,
            "error": str(e),
            "time": round(elapsed, 2),
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0
        }


def check_keyword_preservation(translation: str, keywords: List[str]) -> Dict:
    """检查关键词保留率"""
    preserved = []
    missing = []
    for kw in keywords:
        if kw in translation:
            preserved.append(kw)
        else:
            missing.append(kw)

    return {
        "preserved": preserved,
        "missing": missing,
        "preservation_rate": len(preserved) / len(keywords) if keywords else 1.0
    }


def evaluate_translation(test_case: Dict, model: str) -> Dict:
    """评估单个测试用例"""
    print(f"\n  [测试 {test_case['id']}] {test_case['name']}")
    print(f"  原文: {test_case['text']}")

    result = translate_with_model(test_case["text"], model)

    if not result["success"]:
        print(f"  ❌ 翻译失败: {result['error']}")
        return {
            "test_id": test_case["id"],
            "model": model,
            "success": False,
            "error": result["error"]
        }

    translation = result["translation"]
    print(f"  译文: {translation}")
    print(f"  耗时: {result['time']}s | Tokens: {result['total_tokens']}")

    # 检查关键词保留
    keyword_check = check_keyword_preservation(translation, test_case["expected_keywords"])
    print(f"  关键词保留: {len(keyword_check['preserved'])}/{len(test_case['expected_keywords'])} "
          f"({keyword_check['preservation_rate']*100:.0f}%)")
    if keyword_check["missing"]:
        print(f"  缺失关键词: {', '.join(keyword_check['missing'])}")

    return {
        "test_id": test_case["id"],
        "model": model,
        "success": True,
        "translation": translation,
        "time": result["time"],
        "tokens": result["total_tokens"],
        "keyword_preservation": keyword_check
    }


def run_evaluation():
    """运行完整评估"""
    print("=" * 70)
    print("中医古籍翻译质量评估")
    print("=" * 70)
    print(f"对比模型: qwen-turbo vs qwen-max")
    print(f"测试用例数: {len(TEST_CASES)}")
    print()

    models = ["qwen-turbo", "qwen-max"]
    all_results = {}

    for model in models:
        print(f"\n{'='*70}")
        print(f"模型: {model}")
        print(f"{'='*70}")

        model_results = []
        total_time = 0
        total_tokens = 0
        total_keyword_rate = 0

        for test_case in TEST_CASES:
            result = evaluate_translation(test_case, model)
            model_results.append(result)

            if result["success"]:
                total_time += result["time"]
                total_tokens += result["tokens"]
                total_keyword_rate += result["keyword_preservation"]["preservation_rate"]

        # 统计
        success_count = sum(1 for r in model_results if r["success"])
        avg_time = total_time / success_count if success_count > 0 else 0
        avg_tokens = total_tokens / success_count if success_count > 0 else 0
        avg_keyword_rate = total_keyword_rate / success_count if success_count > 0 else 0

        print(f"\n{'-'*70}")
        print(f"模型 {model} 统计:")
        print(f"  成功: {success_count}/{len(TEST_CASES)}")
        print(f"  平均耗时: {avg_time:.2f}s")
        print(f"  平均Token: {avg_tokens:.0f}")
        print(f"  平均关键词保留率: {avg_keyword_rate*100:.1f}%")

        # 成本估算（按 DashScope 定价）
        if model == "qwen-turbo":
            cost_per_million = 0.3  # 输入 0.3元/百万token
        elif model == "qwen-plus":
            cost_per_million = 0.8
        elif model == "qwen-max":
            cost_per_million = 2.0
        else:
            cost_per_million = 1.0

        estimated_cost = (total_tokens / 1_000_000) * cost_per_million
        print(f"  总成本估算: ¥{estimated_cost:.6f}")

        all_results[model] = {
            "results": model_results,
            "stats": {
                "success_count": success_count,
                "total_count": len(TEST_CASES),
                "avg_time": round(avg_time, 2),
                "avg_tokens": round(avg_tokens, 0),
                "avg_keyword_rate": round(avg_keyword_rate, 3),
                "total_tokens": total_tokens,
                "estimated_cost": round(estimated_cost, 6)
            }
        }

    # 对比总结
    print(f"\n{'='*70}")
    print("对比总结")
    print(f"{'='*70}")

    turbo_stats = all_results["qwen-turbo"]["stats"]
    max_stats = all_results["qwen-max"]["stats"]

    print(f"\n{'指标':<20} {'qwen-turbo':<15} {'qwen-max':<15} {'差异':<15}")
    print(f"{'-'*65}")
    print(f"{'平均耗时':<20} {turbo_stats['avg_time']:<15.2f}s {max_stats['avg_time']:<15.2f}s "
          f"{max_stats['avg_time']/turbo_stats['avg_time']:.1f}x" if turbo_stats['avg_time'] > 0 else "N/A")
    print(f"{'平均Token':<20} {turbo_stats['avg_tokens']:<15.0f} {max_stats['avg_tokens']:<15.0f}")
    print(f"{'关键词保留率':<20} {turbo_stats['avg_keyword_rate']*100:<15.1f}% {max_stats['avg_keyword_rate']*100:<15.1f}%")
    print(f"{'总成本':<20} ¥{turbo_stats['estimated_cost']:<14.6f} ¥{max_stats['estimated_cost']:<14.6f} "
          f"{max_stats['estimated_cost']/turbo_stats['estimated_cost']:.1f}x" if turbo_stats['estimated_cost'] > 0 else "N/A")

    # 保存结果
    output_file = "results/translation_eval.json"
    os.makedirs("results", exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {output_file}")

    return all_results


if __name__ == "__main__":
    run_evaluation()
