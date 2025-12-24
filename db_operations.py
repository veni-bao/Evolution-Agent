import sqlite3
import datetime
from typing import List, Dict, Optional
import os

# 数据库路径（确保路径无中文/特殊字符，Windows兼容）
DB_PATH = os.path.join(os.path.dirname(__file__), "research_assistant.db")

class ResearchDB:
    def __init__(self):
        # 确保数据库文件所在目录可写
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self.conn = sqlite3.connect(DB_PATH)
        # 启用外键约束（SQLite默认关闭）
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_tables()  # 首次运行自动建表

    def _init_tables(self):
        """初始化数据库表（修复BOOLEAN兼容问题，优化SQL格式）"""
        cursor = self.conn.cursor()
        # 1. 科研课题表（BOOLEAN→INTEGER，0=淘汰/1=保留）
        create_topic_sql = """
        CREATE TABLE IF NOT EXISTS research_topics (
            topic_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            initial_score REAL DEFAULT 5.0,
            current_score REAL DEFAULT 5.0,
            tags TEXT,
            is_valid INTEGER DEFAULT 1
        );
        """
        # 2. 科研想法表（BOOLEAN→INTEGER）
        create_idea_sql = """
        CREATE TABLE IF NOT EXISTS research_ideas (
            idea_id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id INTEGER,
            content TEXT NOT NULL,
            create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            source TEXT DEFAULT 'API',
            user_feedback TEXT DEFAULT 'neutral',
            feedback_score INTEGER DEFAULT 3,
            freshness_score REAL DEFAULT 1.0,
            relevance_score REAL DEFAULT 1.0,
            innovation_score REAL DEFAULT 0.5,
            total_score REAL DEFAULT 5.0,
            is_valid INTEGER DEFAULT 1,
            FOREIGN KEY (topic_id) REFERENCES research_topics(topic_id) ON DELETE CASCADE
        );
        """
        # 3. 交互记录表
        create_log_sql = """
        CREATE TABLE IF NOT EXISTS interaction_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id INTEGER,
            idea_id INTEGER,
            user_input TEXT NOT NULL,
            api_response TEXT NOT NULL,
            interaction_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_rating INTEGER,
            notes TEXT,
            FOREIGN KEY (topic_id) REFERENCES research_topics(topic_id) ON DELETE CASCADE,
            FOREIGN KEY (idea_id) REFERENCES research_ideas(idea_id) ON DELETE CASCADE
        );
        """
        # 执行建表（分三次执行，避免批量执行报错）
        try:
            cursor.execute(create_topic_sql)
            cursor.execute(create_idea_sql)
            cursor.execute(create_log_sql)
            self.conn.commit()
            print("✅ 数据库表初始化成功")
        except sqlite3.Error as e:
            print(f"❌ 建表失败：{str(e)}")
            raise  # 抛出错误便于排查

    # -------------------------- 课题操作 --------------------------
    def add_topic(self, title: str, description: str, tags: str = "") -> int:
        """新增课题，返回课题ID"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO research_topics (title, description, tags) VALUES (?, ?, ?)",
                (title, description, tags)
            )
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.Error as e:
            print(f"新增课题失败：{str(e)}")
            return -1

    def get_topic_by_keyword(self, keyword: str) -> List[Dict]:
        """按关键词检索有效课题"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "SELECT * FROM research_topics WHERE is_valid=1 AND (title LIKE ? OR description LIKE ?)",
                (f"%{keyword}%", f"%{keyword}%")
            )
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"检索课题失败：{str(e)}")
            return []

    def update_topic_score(self, topic_id: int, new_score: float):
        """更新课题评分"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "UPDATE research_topics SET current_score=?, update_time=? WHERE topic_id=?",
                (new_score, datetime.datetime.now(), topic_id)
            )
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"更新课题评分失败：{str(e)}")

    # -------------------------- Idea操作 --------------------------
    def add_idea(self, topic_id: int, content: str, source: str = "API") -> int:
        """新增Idea，返回Idea ID"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO research_ideas (topic_id, content, source) VALUES (?, ?, ?)",
                (topic_id, content, source)
            )
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.Error as e:
            print(f"新增Idea失败：{str(e)}")
            return -1

    def get_ideas_by_topic(self, topic_id: int) -> List[Dict]:
        """按课题ID检索有效Idea"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "SELECT * FROM research_ideas WHERE topic_id=? AND is_valid=1",
                (topic_id,)
            )
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"检索Idea失败：{str(e)}")
            return []

    def update_idea_scores(self, idea_id: int, **kwargs):
        """更新Idea评分（支持feedback_score/freshness_score等）"""
        cursor = self.conn.cursor()
        try:
            # 先获取当前Idea信息
            current_idea = self.get_idea_by_id(idea_id)
            if not current_idea:
                print(f"Idea ID {idea_id} 不存在")
                return
            # 计算总分
            feedback = kwargs.get("feedback_score", current_idea["feedback_score"])
            freshness = kwargs.get("freshness_score", current_idea["freshness_score"])
            relevance = kwargs.get("relevance_score", current_idea["relevance_score"])
            innovation = kwargs.get("innovation_score", current_idea["innovation_score"])
            total_score = feedback + freshness + relevance + innovation
            # 构造更新语句
            update_fields = [f"{k}=?" for k in kwargs.keys()] + ["total_score=?", "update_time=?"]
            update_values = list(kwargs.values()) + [total_score, datetime.datetime.now()]
            cursor.execute(
                f"UPDATE research_ideas SET {','.join(update_fields)} WHERE idea_id=?",
                update_values + [idea_id]
            )
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"更新Idea评分失败：{str(e)}")

    def get_idea_by_id(self, idea_id: int) -> Dict:
        """按ID获取Idea详情"""
        cursor = self.conn.cursor()
        try:
            cursor.execute("SELECT * FROM research_ideas WHERE idea_id=?", (idea_id,))
            columns = [col[0] for col in cursor.description]
            result = cursor.fetchone()
            return dict(zip(columns, result)) if result else {}
        except sqlite3.Error as e:
            print(f"获取Idea详情失败：{str(e)}")
            return {}

    # -------------------------- 交互日志 --------------------------
    def add_interaction_log(self, topic_id: int, user_input: str, api_response: str,
                            idea_id: Optional[int] = None, user_rating: Optional[int] = None, notes: str = ""):
        """新增交互记录"""
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO interaction_logs (topic_id, idea_id, user_input, api_response, user_rating, notes) VALUES (?, ?, ?, ?, ?, ?)",
                (topic_id, idea_id, user_input, api_response, user_rating, notes)
            )
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"新增交互日志失败：{str(e)}")

    def close(self):
        """关闭数据库连接"""
        self.conn.close()

# 测试数据库初始化（可选）
if __name__ == "__main__":
    try:
        db = ResearchDB()
        print("✅ 数据库连接初始化成功")
        db.close()
    except Exception as e:
        print(f"❌ 数据库初始化失败：{str(e)}")