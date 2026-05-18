const { createApp } = Vue;

createApp({
    data() {
        return {
            queryData: {
                user_id: 'default_user',
                question: ''
            },
            loading: false,
            progressMessage: '准备中...',
            result: null,
            error: null,
            healthStatus: false,
            historyRecords: [],
            exampleQuestions: [
                '太阳病是什么？',
                '头痛发热恶寒是什么病症？',
                '伤寒论的基本理论',
                '中医诊断方法',
                '阴阳五行学说',
                '经络循行路线',
                '脉诊的要点',
                '舌诊的观察',
                '六经辨证',
                '中医养生原则'
            ],
            apiBaseUrl: 'http://localhost:8090'
        };
    },
    mounted() {
        console.log('=== TCM Vue 应用已挂载 ===');
        console.log('API基础URL:', this.apiBaseUrl);
        
        // 初始化时检查健康状态
        this.checkHealth();
    },
    methods: {
        async checkHealth() {
            try {
                const response = await axios.get(`${this.apiBaseUrl}/health`);
                this.healthStatus = response.data.status === 'healthy';
                console.log('🟢 系统健康检查通过');
            } catch (error) {
                this.healthStatus = false;
                console.log('🔴 系统健康检查失败:', error.message);
            }
        },

        async submitQuery() {
            if (!this.queryData.question.trim()) {
                this.showError('请输入问题内容');
                return;
            }

            this.loading = true;
            this.error = null;
            this.result = null;

            try {
                console.log('🔍 提交查询:', this.queryData);
                
                const response = await axios.post(`${this.apiBaseUrl}/query`, {
                    user_id: this.queryData.user_id || 'default_user',
                    question: this.queryData.question.trim()
                });

                if (response.data.success) {
                    this.result = response.data;
                    console.log('✅ 查询成功:', this.result);
                    
                    // 添加到历史记录
                    this.addToHistory(this.queryData.question, response.data);
                    
                    // 重新检查健康状态
                    this.checkHealth();
                } else {
                    this.showError(response.data.error || '查询失败');
                }

            } catch (error) {
                console.error('❌ 查询失败:', error);
                
                let errorMessage = '查询失败，请稍后重试';
                
                if (error.response) {
                    if (error.response.status === 503) {
                        errorMessage = 'TCM系统未初始化，请稍后重试';
                    } else if (error.response.status === 400) {
                        errorMessage = '请求参数错误，请检查输入';
                    } else if (error.response.status >= 500) {
                        errorMessage = '服务器内部错误，请联系管理员';
                    }
                } else if (error.request) {
                    errorMessage = '无法连接到服务器，请检查网络连接';
                }
                
                this.showError(errorMessage);
            } finally {
                this.loading = false;
            }
        },

        // 添加到历史记录
        addToHistory(question, result) {
            const record = {
                id: Date.now(),
                question: question,
                result: result,
                timestamp: new Date().toLocaleString('zh-CN')
            };
            
            this.historyRecords.unshift(record);
            
            // 保持最多50条历史记录
            if (this.historyRecords.length > 50) {
                this.historyRecords = this.historyRecords.slice(0, 50);
            }
        },

        // 查看历史记录详情
        viewHistoryRecord(record) {
            this.result = record.result;
            this.queryData.question = record.question;
            this.error = null;
        },

        // 清空历史记录
        clearHistory() {
            this.historyRecords = [];
        },

        clearQuery() {
            this.queryData.question = '';
            this.result = null;
            this.error = null;
        },

        selectQuestion(question) {
            this.queryData.question = question;
        },

        showError(message) {
            this.error = message;
            console.error('❌ 错误:', message);
        },

        // 生成分析报告
        generateReport() {
            if (!this.result || !this.result.data) {
                this.showError('没有可用的分析结果');
                return;
            }

            const reportContent = this.createReportContent();
            this.downloadFile(reportContent, 'TCM_分析报告.txt', 'text/plain');
        },

        // 生成知识总结
        generateKnowledgeSummary() {
            if (!this.result || !this.result.data) {
                this.showError('没有可用的分析结果');
                return;
            }

            const summaryContent = this.createKnowledgeSummary();
            this.downloadFile(summaryContent, 'TCM_知识总结.md', 'text/markdown');
        },

        // 创建报告内容
        createReportContent() {
            const data = this.result.data;
            const timestamp = new Date().toLocaleString('zh-CN');
            
            let content = `TCM智能解读系统 - 分析报告\n`;
            content += `生成时间: ${timestamp}\n`;
            content += `用户问题: ${this.result.user_question || this.queryData.question}\n`;
            content += `=========================================================================\n\n`;
            
            // 问题分析
            if (data.intent_analysis) {
                content += `1. 问题分析\n`;
                content += `   意图类型: ${data.intent_analysis.intent_type}\n`;
                content += `   置信度: ${(data.intent_analysis.confidence * 100).toFixed(1)}%\n`;
                content += `   关键词: ${data.intent_analysis.keywords?.join(', ') || '无'}\n\n`;
            }
            
            // 古籍检索
            if (data.search_results && data.search_results.search_summary) {
                content += `2. 古籍检索结果\n`;
                content += `   总结: ${data.search_results.search_summary}\n\n`;
                
                if (data.search_results.retrieved_docs) {
                    content += `   相关文献:\n`;
                    data.search_results.retrieved_docs.slice(0, 3).forEach((doc, index) => {
                        content += `   ${index + 1}. 来源: ${doc.source} - ${doc.article}\n`;
                        content += `      内容: ${doc.content.substring(0, 200)}...\n\n`;
                    });
                }
            }
            
            // 智能解读
            if (data.interpretation && data.interpretation.final_explanation) {
                content += `3. 智能解读\n`;
                content += `   ${data.interpretation.final_explanation}\n\n`;
            }
            
            // 学习建议
            if (data.interpretation && data.interpretation.learning_suggestions) {
                content += `4. 学习建议\n`;
                data.interpretation.learning_suggestions.forEach((suggestion, index) => {
                    content += `   ${index + 1}. ${suggestion}\n`;
                });
                content += `\n`;
            }
            
            content += `=========================================================================\n`;
            content += `本报告由TCM智能解读系统生成，仅供参考学习使用。\n`;
            content += `如需具体医疗建议，请咨询专业中医师。\n`;
            
            return content;
        },

        // 创建知识总结内容
        createKnowledgeSummary() {
            const data = this.result.data;
            const timestamp = new Date().toLocaleString('zh-CN');
            
            let content = `# TCM智能解读系统 - 知识总结\n\n`;
            content += `**生成时间**: ${timestamp}\n\n`;
            content += `**用户问题**: ${this.result.user_question || this.queryData.question}\n\n`;
            content += `---\n\n`;
            
            // 核心概念
            if (data.interpretation && data.interpretation.final_explanation) {
                content += `## 🎯 核心概念\n\n`;
                content += `${data.interpretation.final_explanation}\n\n`;
            }
            
            // 关键知识点
            if (data.search_results && data.search_results.retrieved_docs) {
                content += `## 📚 关键知识点\n\n`;
                data.search_results.retrieved_docs.slice(0, 3).forEach((doc, index) => {
                    content += `### ${index + 1}. ${doc.article}\n`;
                    content += `**来源**: ${doc.source}\n\n`;
                    content += `${doc.content}\n\n`;
                });
            }
            
            // 学习要点
            if (data.interpretation && data.interpretation.learning_suggestions) {
                content += `## 💡 学习要点\n\n`;
                data.interpretation.learning_suggestions.forEach((suggestion, index) => {
                    content += `${index + 1}. ${suggestion}\n\n`;
                });
            }
            
            content += `---\n\n`;
            content += `> **免责声明**: 本知识总结由AI系统生成，仅供学习参考。如需具体医疗建议，请咨询专业中医师。\n`;
            
            return content;
        },

        // 下载文件
        downloadFile(content, filename, mimeType) {
            const blob = new Blob([content], { type: mimeType });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        },

        // 获取示例问题列表
        async fetchExampleQuestions() {
            try {
                const response = await axios.get(`${this.apiBaseUrl}/examples`);
                if (response.data.success && response.data.data) {
                    this.exampleQuestions = response.data.data;
                }
            } catch (error) {
                console.warn('⚠️ 无法获取示例问题，使用默认列表');
            }
        },

        // 重新连接检查
        async reconnect() {
            await this.checkHealth();
            
            if (this.healthStatus) {
                await this.fetchExampleQuestions();
            }
        }
    },
    
    // 定时检查健康状态
    created() {
        // 每30秒检查一次健康状态
        this.healthCheckInterval = setInterval(() => {
            if (!this.loading) {
                this.checkHealth();
            }
        }, 30000);
    },
    
    // 清理定时器
    beforeUnmount() {
        if (this.healthCheckInterval) {
            clearInterval(this.healthCheckInterval);
        }
    }
}).mount('#app');