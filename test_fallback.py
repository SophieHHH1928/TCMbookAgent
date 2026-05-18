"""
测试 API 兜底机制
验证当 OpenAI API 失败时，系统能否自动切换到 Qwen API
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))

from dotenv import load_dotenv
load_dotenv()

def test_embedding_fallback():
    """测试 Embedding 模型的兜底机制"""
    print("\n" + "="*60)
    print("测试 1: Embedding 模型兜底机制")
    print("="*60)

    # 临时修改环境变量，模拟 OpenAI API 失败
    original_openai_key = os.getenv("OPENAI_API_KEY")
    os.environ["OPENAI_API_KEY"] = "invalid_key_for_testing"
    os.environ["EMBEDDING_PROVIDER"] = "openai"

    try:
        from services.rag.app import init_embedding_model

        print("\n模拟 OpenAI API 失败（使用无效的 API Key）...")
        embed_model = init_embedding_model()

        if embed_model:
            print("✓ Embedding 模型初始化成功")
            print(f"  使用的模型: {type(embed_model).__name__}")

            # 测试 embedding
            test_text = "测试文本"
            embedding = embed_model.get_text_embedding(test_text)
            print(f"✓ Embedding 生成成功，维度: {len(embedding)}")
            return True
        else:
            print("✗ Embedding 模型初始化失败")
            return False

    except Exception as e:
        print(f"✗ 测试失败: {e}")
        return False
    finally:
        # 恢复原始环境变量
        if original_openai_key:
            os.environ["OPENAI_API_KEY"] = original_openai_key


def test_intent_fallback():
    """测试意图识别的兜底机制"""
    print("\n" + "="*60)
    print("测试 2: 意图识别兜底机制")
    print("="*60)

    from services.agent.agents.intent import call_intent_model

    # 测试查询
    test_query = "四君子汤治什么病？"

    # 模型配置（按优先级）
    models = [
        {
            "name": "qwen-turbo",
            "api_key": os.getenv("QWEN_API_KEY"),
            "base_url": os.getenv("QWEN_API_BASE"),
            "label": "Qwen"
        },
        {
            "name": "deepseek-chat",
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "base_url": os.getenv("DEEPSEEK_API_BASE"),
            "label": "DeepSeek"
        },
        {
            "name": os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
            "api_key": os.getenv("OPENAI_API_KEY"),
            "base_url": os.getenv("OPENAI_API_BASE"),
            "label": "OpenAI"
        }
    ]

    print(f"\n测试查询: {test_query}")

    success = False
    for idx, model_config in enumerate(models):
        try:
            print(f"\n尝试模型 {idx + 1}: {model_config['label']} ({model_config['name']})")
            result = call_intent_model(
                query=test_query,
                model_name=model_config["name"],
                api_key=model_config["api_key"],
                base_url=model_config["base_url"]
            )
            print(f"✓ {model_config['label']} 调用成功")
            print(f"  意图: {result.get('intent')}")
            print(f"  理由: {result.get('reasoning')}")
            success = True
            break
        except Exception as e:
            print(f"✗ {model_config['label']} 调用失败: {e}")
            continue

    return success


def test_translation_fallback():
    """测试翻译的兜底机制"""
    print("\n" + "="*60)
    print("测试 3: 翻译兜底机制")
    print("="*60)

    from services.agent.agents.translate_improved import translate_text

    # 测试文本
    test_text = "太阳之为病，脉浮，头项强痛而恶寒。"

    print(f"\n测试文本: {test_text}")

    try:
        result = translate_text(test_text)

        if result["success"]:
            print(f"✓ 翻译成功")
            print(f"  使用模型: {result['model_used']}")
            print(f"  降级级别: {result['fallback_level']}")
            print(f"  译文: {result['translated'][:100]}...")
            return True
        else:
            print(f"✗ 翻译失败，返回原文")
            print(f"  使用模型: {result['model_used']}")
            return False

    except Exception as e:
        print(f"✗ 测试失败: {e}")
        return False


def test_explain_fallback():
    """测试解释的兜底机制"""
    print("\n" + "="*60)
    print("测试 4: 解释兜底机制")
    print("="*60)

    from services.agent.agents.explain_improved import call_explain_model

    test_query = "四君子汤为什么能补气？"
    test_context = """【古籍记载】
1. 《医方集解》：四君子汤由人参、白术、茯苓、甘草组成，用于治疗脾胃气虚证。"""

    # 模型配置
    models = [
        {
            "name": "qwen-max",
            "api_key": os.getenv("QWEN_API_KEY"),
            "base_url": os.getenv("QWEN_API_BASE"),
            "label": "Qwen-Max"
        },
        {
            "name": "deepseek-chat",
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "base_url": os.getenv("DEEPSEEK_API_BASE"),
            "label": "DeepSeek"
        },
        {
            "name": os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
            "api_key": os.getenv("OPENAI_API_KEY"),
            "base_url": os.getenv("OPENAI_API_BASE"),
            "label": "OpenAI"
        }
    ]

    print(f"\n测试查询: {test_query}")

    success = False
    for idx, model_config in enumerate(models):
        try:
            print(f"\n尝试模型 {idx + 1}: {model_config['label']} ({model_config['name']})")
            explanation = call_explain_model(
                query=test_query,
                context=test_context,
                model_name=model_config["name"],
                api_key=model_config["api_key"],
                base_url=model_config["base_url"]
            )
            print(f"✓ {model_config['label']} 调用成功")
            print(f"  解释: {explanation[:100]}...")
            success = True
            break
        except Exception as e:
            print(f"✗ {model_config['label']} 调用失败: {e}")
            continue

    return success


def main():
    """运行所有测试"""
    print("\n" + "="*60)
    print("API 兜底机制测试")
    print("="*60)

    results = {
        "embedding": False,
        "intent": False,
        "translation": False,
        "explain": False
    }

    # 运行测试
    try:
        results["embedding"] = test_embedding_fallback()
    except Exception as e:
        print(f"\n✗ Embedding 测试异常: {e}")

    try:
        results["intent"] = test_intent_fallback()
    except Exception as e:
        print(f"\n✗ 意图识别测试异常: {e}")

    try:
        results["translation"] = test_translation_fallback()
    except Exception as e:
        print(f"\n✗ 翻译测试异常: {e}")

    try:
        results["explain"] = test_explain_fallback()
    except Exception as e:
        print(f"\n✗ 解释测试异常: {e}")

    # 汇总结果
    print("\n" + "="*60)
    print("测试结果汇总")
    print("="*60)

    for test_name, passed in results.items():
        status = "✓ 通过" if passed else "✗ 失败"
        print(f"{test_name:15s}: {status}")

    total = len(results)
    passed = sum(results.values())
    print(f"\n总计: {passed}/{total} 通过")

    if passed == total:
        print("\n✓ 所有测试通过！兜底机制工作正常。")
        return 0
    else:
        print(f"\n✗ {total - passed} 个测试失败，请检查配置。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
