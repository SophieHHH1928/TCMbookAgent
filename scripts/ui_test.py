#!/usr/bin/env python3
"""
TCMbookAgent 前端UI自动化测试 (Playwright)
覆盖：页面加载、交互、响应式布局、错误处理
"""
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright, expect

# 配置
BASE_URL = "http://localhost:8000"
RESULTS_DIR = Path(__file__).parent.parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

# 测试结果
results = {
    "test_time": datetime.now().isoformat(),
    "tests": [],
    "summary": {"total": 0, "passed": 0, "failed": 0}
}

def record(test_id, name, status, detail="", duration=0):
    """记录测试结果"""
    results["tests"].append({
        "id": test_id,
        "name": name,
        "status": status,
        "detail": detail,
        "duration_ms": round(duration * 1000, 2)
    })
    results["summary"]["total"] += 1
    if status == "PASS":
        results["summary"]["passed"] += 1
    else:
        results["summary"]["failed"] += 1
    icon = "✅" if status == "PASS" else "❌"
    print(f"  {icon} {test_id}: {name} ({results['tests'][-1]['duration_ms']}ms)")
    if detail:
        print(f"     → {detail}")


async def test_page_load(page):
    """测试页面加载"""
    print("\n[页面加载测试]")

    # FE-001: 首页加载
    start = time.time()
    try:
        await page.goto(BASE_URL, wait_until="networkidle", timeout=10000)
        title = await page.title()
        content = await page.content()
        has_title = "中医古籍" in content
        duration = time.time() - start
        record("FE-001", "首页加载", "PASS" if has_title else "FAIL",
               f"标题: {title}, 内容长度: {len(content)}", duration)
    except Exception as e:
        record("FE-001", "首页加载", "FAIL", str(e), time.time()-start)
        return False

    # FE-002: 静态资源加载
    start = time.time()
    try:
        # 检查CSS和JS是否加载
        css_loaded = await page.evaluate("""
            () => {
                const links = document.querySelectorAll('link[rel="stylesheet"]');
                return links.length > 0;
            }
        """)
        js_loaded = await page.evaluate("""
            () => {
                const scripts = document.querySelectorAll('script[src]');
                return scripts.length > 0;
            }
        """)
        record("FE-002", "静态资源加载", "PASS" if (css_loaded and js_loaded) else "FAIL",
               f"CSS: {css_loaded}, JS: {js_loaded}", time.time()-start)
    except Exception as e:
        record("FE-002", "静态资源加载", "FAIL", str(e), time.time()-start)

    # FE-004: 标题显示
    start = time.time()
    try:
        title_elem = await page.locator("h1.title").inner_text()
        has_cn_title = "中医古籍" in title_elem
        has_en_subtitle = await page.locator("p.subtitle").is_visible()
        record("FE-004", "标题显示", "PASS" if has_cn_title else "FAIL",
               f"中文标题: {has_cn_title}, 副标题可见: {has_en_subtitle}", time.time()-start)
    except Exception as e:
        record("FE-004", "标题显示", "FAIL", str(e), time.time()-start)

    return True


async def test_input_section(page):
    """测试输入区功能"""
    print("\n[输入区功能测试]")

    # FE-010: 输入框占位符
    start = time.time()
    try:
        textarea = page.locator("#queryInput")
        placeholder = await textarea.get_attribute("placeholder")
        has_placeholder = "四君子汤" in (placeholder or "")
        record("FE-010", "输入框占位符", "PASS" if has_placeholder else "FAIL",
               f"placeholder: {placeholder}", time.time()-start)
    except Exception as e:
        record("FE-010", "输入框占位符", "FAIL", str(e), time.time()-start)

    # FE-011: 字数统计
    start = time.time()
    try:
        textarea = page.locator("#queryInput")
        await textarea.fill("测试文字")
        char_count = await page.locator("#charCount").inner_text()
        has_count = "4/500" in char_count
        record("FE-011", "字数统计", "PASS" if has_count else "FAIL",
               f"显示: {char_count}", time.time()-start)
    except Exception as e:
        record("FE-011", "字数统计", "FAIL", str(e), time.time()-start)

    # FE-013: 快速示例按钮
    start = time.time()
    try:
        # 点击第一个示例按钮
        await page.locator("button.example-btn").first.click()
        textarea_value = await page.locator("#queryInput").input_value()
        has_query = len(textarea_value) > 0
        record("FE-013", "快速示例按钮", "PASS" if has_query else "FAIL",
               f"填充内容: {textarea_value[:20]}...", time.time()-start)
    except Exception as e:
        record("FE-013", "快速示例按钮", "FAIL", str(e), time.time()-start)

    # FE-015: 空提交
    start = time.time()
    try:
        await page.locator("#queryInput").fill("")
        # 监听alert
        alert_msg = None
        page.on("dialog", lambda dialog: asyncio.create_task(handle_dialog(dialog)))
        async def handle_dialog(dialog):
            nonlocal alert_msg
            alert_msg = dialog.message
            await dialog.accept()

        await page.locator("#submitBtn").click()
        await asyncio.sleep(0.5)
        record("FE-015", "空提交校验", "PASS" if alert_msg else "FAIL",
               f"提示: {alert_msg}", time.time()-start)
    except Exception as e:
        record("FE-015", "空提交校验", "FAIL", str(e), time.time()-start)


async def test_query_workflow(page):
    """测试完整查询流程"""
    print("\n[查询流程测试]")

    # FE-020: 加载动画
    start = time.time()
    try:
        await page.locator("#queryInput").fill("四君子汤")
        await page.locator("#submitBtn").click()

        # 检查加载状态是否显示
        loading_visible = await page.locator("#loadingState").is_visible()
        await asyncio.sleep(0.5)
        record("FE-020", "加载动画显示", "PASS" if loading_visible else "FAIL",
               f"加载状态可见: {loading_visible}", time.time()-start)
    except Exception as e:
        record("FE-020", "加载动画显示", "FAIL", str(e), time.time()-start)

    # FE-021: 结果显示
    start = time.time()
    try:
        # 等待结果加载（最多30秒）
        await page.locator("#resultContent").wait_for(state="visible", timeout=30000)
        result_html = await page.locator("#resultContent").inner_html()
        has_content = len(result_html) > 100 and "empty-state" not in result_html

        # 检查意图类型显示
        intent_visible = await page.locator("text=问题类型").is_visible()

        record("FE-021", "结果显示", "PASS" if has_content else "FAIL",
               f"内容长度: {len(result_html)}, 意图显示: {intent_visible}", time.time()-start)
    except Exception as e:
        record("FE-021", "结果显示", "FAIL", str(e), time.time()-start)

    # FE-030: 历史记录保存
    start = time.time()
    try:
        history_items = await page.locator(".history-item").count()
        record("FE-030", "历史记录保存", "PASS" if history_items > 0 else "FAIL",
               f"历史记录数: {history_items}", time.time()-start)
    except Exception as e:
        record("FE-030", "历史记录保存", "FAIL", str(e), time.time()-start)


async def test_system_status(page):
    """测试系统状态显示"""
    print("\n[系统状态测试]")

    # FE-040: 状态检查
    start = time.time()
    try:
        await page.goto(BASE_URL, wait_until="networkidle", timeout=10000)
        await asyncio.sleep(2)  # 等待状态加载

        service_status = await page.locator("#serviceStatus").inner_text()
        book_count = await page.locator("#bookCount").inner_text()
        chunk_count = await page.locator("#chunkCount").inner_text()

        has_status = "在线" in service_status or "离线" in service_status
        has_books = book_count != "-"
        has_chunks = chunk_count != "-"

        record("FE-040", "系统状态显示", "PASS" if (has_status and has_books and has_chunks) else "FAIL",
               f"状态: {service_status}, 古籍: {book_count}, 文档: {chunk_count}", time.time()-start)
    except Exception as e:
        record("FE-040", "系统状态显示", "FAIL", str(e), time.time()-start)

    # FE-041: 在线状态
    start = time.time()
    try:
        status_text = await page.locator("#serviceStatus").inner_text()
        is_online = "在线" in status_text or "✅" in status_text
        record("FE-041", "在线状态", "PASS" if is_online else "FAIL",
               f"状态文本: {status_text}", time.time()-start)
    except Exception as e:
        record("FE-041", "在线状态", "FAIL", str(e), time.time()-start)


async def test_responsive_layout(page):
    """测试响应式布局"""
    print("\n[响应式布局测试]")

    viewports = [
        ("桌面端", 1920, 1080),
        ("笔记本", 1440, 900),
        ("平板", 768, 1024),
        ("手机", 375, 667),
    ]

    for name, width, height in viewports:
        start = time.time()
        try:
            await page.set_viewport_size({"width": width, "height": height})
            await page.goto(BASE_URL, wait_until="networkidle", timeout=10000)
            await asyncio.sleep(1)

            # 检查关键元素是否可见
            header_visible = await page.locator("header.header").is_visible()
            input_visible = await page.locator("#queryInput").is_visible()
            submit_visible = await page.locator("#submitBtn").is_visible()

            all_visible = header_visible and input_visible and submit_visible
            record(f"FE-003-{name}", f"响应式布局 - {name}({width}x{height})",
                   "PASS" if all_visible else "FAIL",
                   f"Header: {header_visible}, Input: {input_visible}, Submit: {submit_visible}",
                   time.time()-start)
        except Exception as e:
            record(f"FE-003-{name}", f"响应式布局 - {name}", "FAIL", str(e), time.time()-start)


async def test_error_handling(page):
    """测试错误处理"""
    print("\n[错误处理测试]")

    # FE-024: 服务离线错误
    start = time.time()
    try:
        # 先正常查询一次确保页面工作
        await page.goto(BASE_URL, wait_until="networkidle", timeout=10000)
        await page.locator("#queryInput").fill("测试")
        await page.locator("#submitBtn").click()

        # 等待结果或错误
        await asyncio.sleep(3)
        result_html = await page.locator("#resultContent").inner_html()

        # 检查是否有错误显示或正常结果
        has_error = "查询失败" in result_html or "error" in result_html.lower()
        has_result = len(result_html) > 200

        record("FE-024", "错误处理", "PASS" if (has_error or has_result) else "FAIL",
               f"有错误提示: {has_error}, 有结果: {has_result}", time.time()-start)
    except Exception as e:
        record("FE-024", "错误处理", "FAIL", str(e), time.time()-start)


async def run_all_tests():
    """运行所有UI测试"""
    print("="*60)
    print("TCMbookAgent 前端UI自动化测试 (Playwright)")
    print("="*60)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080}
        )
        page = await context.new_page()

        try:
            # 1. 页面加载测试
            loaded = await test_page_load(page)
            if not loaded:
                print("\n❌ 页面加载失败，跳过后续测试")
                return

            # 2. 输入区功能
            await test_input_section(page)

            # 3. 查询流程
            await test_query_workflow(page)

            # 4. 系统状态
            await test_system_status(page)

            # 5. 响应式布局
            await test_responsive_layout(page)

            # 6. 错误处理
            await test_error_handling(page)

        finally:
            await context.close()
            await browser.close()


def generate_report():
    """生成UI测试报告"""
    report_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = RESULTS_DIR / f"ui_test_report_{report_time}.md"

    total = results["summary"]["total"]
    passed = results["summary"]["passed"]
    failed = results["summary"]["failed"]
    pass_rate = (passed / total * 100) if total > 0 else 0

    report = f"""# TCMbookAgent 前端UI自动化测试报告

**测试时间**: {results['test_time']}
**测试工具**: Playwright (Chromium Headless)
**执行环境**: 本地开发环境 (macOS)

## 摘要

| 指标 | 数值 |
|------|------|
| 总测试数 | {total} |
| 通过 | {passed} ✅ |
| 失败 | {failed} ❌ |
| 通过率 | {pass_rate:.1f}% |

## 详细结果

| 编号 | 测试项 | 状态 | 耗时 | 详情 |
|------|--------|------|------|------|
"""

    for r in results["tests"]:
        icon = "✅" if r["status"] == "PASS" else "❌"
        report += f"| {r['id']} | {r['name']} | {icon} {r['status']} | {r['duration_ms']}ms | {r['detail']} |\n"

    report += f"""

## 原始数据

```json
{json.dumps(results, ensure_ascii=False, indent=2)}
```

---
*报告由Playwright UI自动化测试生成*
"""

    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)

    print(f"\n📄 UI测试报告已保存: {report_path}")
    return report_path


async def main():
    await run_all_tests()

    # 生成报告
    report_path = generate_report()

    # 打印摘要
    print("\n" + "="*60)
    print("UI测试摘要")
    print("="*60)
    print(f"总测试数: {results['summary']['total']}")
    print(f"通过: {results['summary']['passed']} ✅")
    print(f"失败: {results['summary']['failed']} ❌")
    print(f"通过率: {(results['summary']['passed']/results['summary']['total']*100):.1f}%")

    return report_path


if __name__ == "__main__":
    asyncio.run(main())
