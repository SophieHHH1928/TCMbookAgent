// API 基础 URL
const API_BASE_URL = window.location.origin;

// 全局状态
let queryHistory = [];

// 页面加载完成后初始化
document.addEventListener('DOMContentLoaded', function() {
    console.log('页面加载完成，初始化系统...');

    // 加载历史记录
    loadHistory();

    // 检查系统状态
    checkSystemStatus();

    // 绑定回车键提交
    document.getElementById('queryInput').addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            submitQuery();
        }
    });

    // 初始化字数统计
    updateCharCount();
});

// 设置查询文本
function setQuery(text) {
    document.getElementById('queryInput').value = text;
    updateCharCount();
    document.getElementById('queryInput').focus();
}

// 更新字数统计
function updateCharCount() {
    const queryInput = document.getElementById('queryInput');
    const charCount = document.getElementById('charCount');
    const currentLength = queryInput.value.length;
    const maxLength = 500;

    charCount.textContent = `${currentLength}/${maxLength}`;

    // 超过450字时变红警告
    if (currentLength > 450) {
        charCount.classList.add('warning');
    } else {
        charCount.classList.remove('warning');
    }

    // 超过500字时截断（配合 maxlength 属性）
    if (currentLength >= maxLength) {
        charCount.textContent = `${maxLength}/${maxLength} (已达上限)`;
    }
}

// 提交查询
async function submitQuery() {
    const queryInput = document.getElementById('queryInput');
    const query = queryInput.value.trim();

    if (!query) {
        alert('请输入问题');
        return;
    }

    // 字数限制检查（500字）
    if (query.length > 500) {
        alert(`问题过长（${query.length}字），请限制在500字以内。当前超出 ${query.length - 500} 字。`);
        return;
    }

    // 禁用提交按钮
    const submitBtn = document.getElementById('submitBtn');
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span class="btn-text">查询中...</span>';

    // 显示加载状态
    showLoading();

    try {
        // 调用 API
        const response = await fetch(`${API_BASE_URL}/ask`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ query: query })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();

        // 显示结果
        displayResult(data, query);

        // 添加到历史记录
        addToHistory(query, data);

    } catch (error) {
        console.error('查询失败:', error);
        displayError(error.message);
    } finally {
        // 恢复提交按钮
        submitBtn.disabled = false;
        submitBtn.innerHTML = '<span class="btn-text">提交问题</span><span class="btn-icon">🔍</span>';
    }
}

// 显示加载状态
function showLoading() {
    const resultContent = document.getElementById('resultContent');
    const loadingState = document.getElementById('loadingState');

    resultContent.style.display = 'none';
    loadingState.style.display = 'flex';

    // 模拟加载步骤
    const steps = [
        '意图识别中...',
        '检索古籍中...',
        '翻译文言文...',
        '生成回答中...'
    ];

    let stepIndex = 0;
    const loadingSteps = document.getElementById('loadingSteps');

    const interval = setInterval(() => {
        if (stepIndex < steps.length) {
            loadingSteps.textContent = steps[stepIndex];
            stepIndex++;
        } else {
            clearInterval(interval);
        }
    }, 800);

    // 保存 interval ID 以便后续清除
    window.loadingInterval = interval;
}

// 隐藏加载状态
function hideLoading() {
    const resultContent = document.getElementById('resultContent');
    const loadingState = document.getElementById('loadingState');

    if (window.loadingInterval) {
        clearInterval(window.loadingInterval);
    }

    loadingState.style.display = 'none';
    resultContent.style.display = 'block';
}

// 显示结果
function displayResult(data, query) {
    hideLoading();

    const resultContent = document.getElementById('resultContent');

    // 转换 Markdown 为 HTML
    const answerHtml = markdownToHtml(data.answer);

    let html = '<div class="answer-content">';

    // 如果有警告信息
    if (data.warning) {
        html += `
            <div class="warning-box">
                <p><strong>⚠️ ${data.warning}</strong></p>
            </div>
        `;
    }

    // 显示意图
    if (data.intent) {
        const intentMap = {
            'formula': '方剂查询',
            'symptom': '症状查询',
            'theory': '理论查询',
            'diagnosis': '辨证查询',
            'general': '一般性问题',
            'sensitive': '敏感内容'
        };
        html += `<p style="color: #7f8c8d; font-size: 0.9rem; margin-bottom: 15px;">
            <strong>问题类型：</strong>${intentMap[data.intent] || data.intent}
        </p>`;
    }

    // 显示回答
    html += answerHtml;

    html += '</div>';

    resultContent.innerHTML = html;
}

// 显示错误
function displayError(message) {
    hideLoading();

    const resultContent = document.getElementById('resultContent');
    resultContent.innerHTML = `
        <div class="warning-box" style="border-left-color: #e74c3c;">
            <p><strong>❌ 查询失败</strong></p>
            <p>${message}</p>
            <p style="margin-top: 10px; font-size: 0.9rem;">请检查：</p>
            <ul style="margin-left: 20px; font-size: 0.9rem;">
                <li>网络连接是否正常</li>
                <li>后端服务是否启动</li>
                <li>API 配置是否正确</li>
            </ul>
        </div>
    `;
}

// 简单的 Markdown 转 HTML
function markdownToHtml(markdown) {
    let html = markdown;

    // 标题
    html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
    html = html.replace(/^## (.*$)/gim, '<h2>$1</h2>');
    html = html.replace(/^# (.*$)/gim, '<h1>$1</h1>');

    // 粗体
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // 换行
    html = html.replace(/\n\n/g, '</p><p>');
    html = html.replace(/\n/g, '<br>');

    // 包裹段落
    html = '<p>' + html + '</p>';

    // 清理多余的段落标签
    html = html.replace(/<p><\/p>/g, '');
    html = html.replace(/<p><h/g, '<h');
    html = html.replace(/<\/h([1-6])><\/p>/g, '</h$1>');

    return html;
}

// 添加到历史记录
function addToHistory(query, data) {
    const historyItem = {
        query: query,
        intent: data.intent,
        timestamp: new Date().toLocaleString('zh-CN'),
        answer: data.answer
    };

    queryHistory.unshift(historyItem);

    // 限制历史记录数量
    if (queryHistory.length > 10) {
        queryHistory = queryHistory.slice(0, 10);
    }

    // 保存到 localStorage
    localStorage.setItem('queryHistory', JSON.stringify(queryHistory));

    // 更新显示
    updateHistoryDisplay();
}

// 加载历史记录
function loadHistory() {
    const saved = localStorage.getItem('queryHistory');
    if (saved) {
        try {
            queryHistory = JSON.parse(saved);
            updateHistoryDisplay();
        } catch (e) {
            console.error('加载历史记录失败:', e);
        }
    }
}

// 更新历史记录显示
function updateHistoryDisplay() {
    const historyList = document.getElementById('historyList');

    if (queryHistory.length === 0) {
        historyList.innerHTML = '<p class="empty-text-small">暂无查询记录</p>';
        return;
    }

    let html = '';
    queryHistory.forEach((item, index) => {
        html += `
            <div class="history-item" onclick="loadHistoryItem(${index})">
                <div class="history-query">${escapeHtml(item.query)}</div>
                <div class="history-time">${item.timestamp}</div>
            </div>
        `;
    });

    historyList.innerHTML = html;
}

// 加载历史记录项
function loadHistoryItem(index) {
    const item = queryHistory[index];
    if (item) {
        document.getElementById('queryInput').value = item.query;
        displayResult({ answer: item.answer, intent: item.intent }, item.query);
    }
}

// 清空历史记录
function clearHistory() {
    if (confirm('确定要清空所有历史记录吗？')) {
        queryHistory = [];
        localStorage.removeItem('queryHistory');
        updateHistoryDisplay();
    }
}

// 检查系统状态
async function checkSystemStatus() {
    const serviceStatus = document.getElementById('serviceStatus');
    const bookCount = document.getElementById('bookCount');
    const chunkCount = document.getElementById('chunkCount');

    try {
        // 检查主服务
        const healthResponse = await fetch(`${API_BASE_URL}/health`);
        if (healthResponse.ok) {
            serviceStatus.textContent = '✅ 在线';
            serviceStatus.className = 'status-value online';
        } else {
            throw new Error('服务异常');
        }

        // 获取统计信息
        try {
            console.log('开始获取统计信息...');
            const statsResponse = await fetch(`${API_BASE_URL}/stats`);
            console.log('统计信息响应:', statsResponse);
            if (statsResponse.ok) {
                const stats = await statsResponse.json();
                console.log('统计信息数据:', stats);
                bookCount.textContent = stats.books_count || stats.total_books || '-';
                chunkCount.textContent = stats.chunks_count || stats.total_chunks || '-';
                console.log('更新统计信息:', bookCount.textContent, chunkCount.textContent);
            } else {
                console.error('统计信息请求失败:', statsResponse.status);
            }
        } catch (e) {
            console.warn('无法获取统计信息:', e);
        }

    } catch (error) {
        console.error('系统状态检查失败:', error);
        serviceStatus.textContent = '❌ 离线';
        serviceStatus.className = 'status-value offline';
    }
}

// HTML 转义
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// 定期检查系统状态
setInterval(checkSystemStatus, 60000); // 每分钟检查一次
