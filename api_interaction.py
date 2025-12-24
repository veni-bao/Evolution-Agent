import requests
from typing import List, Dict
from db_operations import ResearchDB
import os

# ====================== DeepSeek API核心配置（修复URL+优化参数） ======================
# 替换成你的DeepSeek API Key（从DeepSeek控制台获取：https://platform.deepseek.com/）
DEEPSEEK_API_KEY = "sk-6b95ab1c701648b5bb42301fd5a786de"  # 务必替换为实际Key
# 【核心修复】DeepSeek官方正确API地址（必须包含v1/）
API_CONFIG = {
    "url": "https://api.deepseek.com/v1/chat/completions",  # 修正：添加v1/
    "headers": {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    }
}
# DeepSeek模型名（必须与官方一致）
DEEPSEEK_MODEL = "deepseek-chat"  # 不可改其他值（如deepseek-coder需确认权限）
# ============================================================

class ResearchAPIClient:
    def __init__(self):
        self.db = ResearchDB()

    def _retrieve_relevant_knowledge(self, user_input: str) -> str:
        """检索与用户输入相关的历史知识"""
        topics = self.db.get_topic_by_keyword(user_input)
        if not topics:
            return "无参考历史知识"
        
        reference_content = "【参考历史科研积累】\n"
        for topic in topics:
            reference_content += f"课题：{topic['title']}（评分：{topic['current_score']}）\n"
            ideas = self.db.get_ideas_by_topic(topic["topic_id"])
            for idea in ideas:
                reference_content += f"- Idea：{idea['content']}（评分：{idea['total_score']}）\n"
        # 清理特殊字符（避免prompt格式错误）
        reference_content = reference_content.replace("\n\n", "\n").strip()
        return reference_content

    def call_api(self, user_input: str, topic_id: int = None) -> str:
        """调用DeepSeek API（修复URL+优化参数+增加调试）"""
        # 1. 检索相关知识+清理输入（避免特殊字符导致400）
        reference = self._retrieve_relevant_knowledge(user_input)
        clean_user_input = user_input.replace("\n", " ").replace('"', "'").strip()
        
        # 2. 构造合规的Prompt（精简长度，避免参数超限）
        prompt = f"""
        你是我的专属科研助理，基于以下需求与我进行科研讨论：
        需求：{clean_user_input}
        参考历史积累：{reference}
        输出要求：仅返回Markdown格式内容，标注核心价值点，无额外寒暄。
        """
        # 精简Prompt长度（DeepSeek对单次请求长度有限制）
        if len(prompt) > 3000:
            prompt = prompt[:3000] + "\n（内容过长，仅展示核心部分）"

        # 3. 构造DeepSeek合规的Payload（严格对齐官方规范）
        payload = {
            "model": DEEPSEEK_MODEL,  # 必须与官方一致
            "messages": [{"role": "user", "content": prompt}],  # 仅user角色，无多余参数
            "temperature": 0.7,
            "max_tokens": 2000,  # 不超过DeepSeek免费版限制（最大4096）
            "stream": False,  # 非流式（必选，流式会导致解析失败）
            "top_p": 0.9,
            "frequency_penalty": 0.1
        }

        # 调试：打印请求参数（方便排查问题，可注释）
        print("===== DeepSeek API请求参数 =====")
        print(f"URL: {API_CONFIG['url']}")
        print(f"Headers: {API_CONFIG['headers']}")
        print(f"Payload: {payload}")
        print("================================")

        try:
            # 发送请求（超时设为60秒，适配DeepSeek响应速度）
            response = requests.post(
                API_CONFIG["url"],
                headers=API_CONFIG["headers"],
                json=payload,
                timeout=60
            )
            response.raise_for_status()  # 触发HTTP错误捕获

            # 解析响应（DeepSeek与OpenAI格式兼容）
            result = response.json()
            api_answer = result["choices"][0]["message"]["content"].strip()

            # 记录交互日志
            if topic_id:
                self.db.add_interaction_log(topic_id, user_input, api_answer)
            return api_answer

        # 针对性捕获400错误（重点排查参数问题）
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 400:
                error_detail = e.response.json() if e.response.text else "无详细信息"
                return f"API调用失败：400 Bad Request（参数/格式错误）\n详细原因：{error_detail}\n请检查：1.模型名是否为deepseek-chat；2.Prompt是否含非法字符；3.请求参数是否完整"
            elif e.response.status_code == 401:
                return "API调用失败：401未授权（API Key无效/过期）"
            elif e.response.status_code == 429:
                return "API调用失败：429请求超限（DeepSeek免费版QPS限制，稍后重试）"
            else:
                return f"API调用失败：HTTP错误 {e.response.status_code}\n原因：{e.response.text}"
        except requests.exceptions.ConnectionError:
            return "API调用失败：无法连接到DeepSeek服务器（网络/代理问题）"
        except requests.exceptions.Timeout:
            return "API调用失败：请求超时（DeepSeek响应超过60秒）"
        except KeyError as e:
            return f"API返回格式异常：缺少字段 {e}（请确认DeepSeek API版本）"
        except Exception as e:
            return f"API调用失败：{str(e)}"

    def extract_ideas_from_response(self, api_response: str, topic_id: int) -> List[int]:
        """从DeepSeek返回的Markdown中提取Idea"""
        idea_lines = [line.strip("- ").strip() for line in api_response.split("\n") if line.startswith("- ") and len(line) > 5]
        idea_ids = []
        for idea in idea_lines:
            idea_id = self.db.add_idea(topic_id, idea)
            if idea_id != -1:  # 过滤新增失败的Idea
                idea_ids.append(idea_id)
        return idea_ids

# ====================== 保留API测试模块（验证配置） ======================
def test_api_connection():
    """独立测试DeepSeek API"""
    print("===== 开始测试DeepSeek API连接 =====")
    test_prompt = "请回复'API测试成功'，仅返回这几个字"
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [{"role": "user", "content": test_prompt}],
        "temperature": 0.0,
        "max_tokens": 100
    }
    try:
        response = requests.post(
            API_CONFIG["url"],
            headers=API_CONFIG["headers"],
            json=payload,
            timeout=60
        )
        if response.status_code == 200:
            result = response.json()
            answer = result["choices"][0]["message"]["content"].strip()
            print(f"✅ DeepSeek API测试成功！返回：{answer}")
        else:
            print(f"❌ 测试失败：状态码 {response.status_code}，原因：{response.text}")
    except Exception as e:
        print(f"❌ 测试异常：{str(e)}")
    print("===== 测试结束 =====")

if __name__ == "__main__":
    test_api_connection()