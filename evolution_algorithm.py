from db_operations import ResearchDB
from typing import List, Dict

class ResearchEvolution:
    def __init__(self):
        self.db = ResearchDB()
        # 进化规则（可根据需求调整）
        self.TOP_K_RATIO = 0.8  # 保留前80%高价值Idea
        self.MIN_SCORE = 3.0    # 低于3分直接淘汰
        self.FRESHNESS_DECAY = 0.1  # 每次进化，Idea新鲜度减0.1

    def update_idea_freshness(self):
        """自动更新Idea新鲜度"""
        cursor = self.db.conn.cursor()
        cursor.execute(
            "UPDATE research_ideas SET freshness_score = MAX(0, freshness_score - ?) WHERE is_valid=1",
            (self.FRESHNESS_DECAY,)
        )
        self.db.conn.commit()

    def filter_low_value_ideas(self) -> List[int]:
        """自动筛选高价值Idea，淘汰低分的"""
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT idea_id, total_score FROM research_ideas WHERE is_valid=1")
        ideas = [(row[0], row[1]) for row in cursor.fetchall()]
        if not ideas:
            return []
        
        # 按评分排序，保留前80%
        ideas_sorted = sorted(ideas, key=lambda x: x[1], reverse=True)
        keep_count = int(len(ideas_sorted) * self.TOP_K_RATIO)
        keep_ids = [i[0] for i in ideas_sorted[:keep_count]]
        
        # 淘汰低分/未保留的Idea
        eliminate_ids = [i[0] for i in ideas_sorted if i[0] not in keep_ids or i[1] < self.MIN_SCORE]
        for idea_id in eliminate_ids:
            cursor.execute("UPDATE research_ideas SET is_valid=0 WHERE idea_id=?", (idea_id,))
        self.db.conn.commit()
        return eliminate_ids

    def update_topic_scores(self):
        """基于Idea评分，自动更新课题评分"""
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT topic_id FROM research_topics WHERE is_valid=1")
        topic_ids = [row[0] for row in cursor.fetchall()]
        
        for topic_id in topic_ids:
            cursor.execute(
                "SELECT AVG(total_score) FROM research_ideas WHERE topic_id=? AND is_valid=1",
                (topic_id,)
            )
            avg_score = cursor.fetchone()[0] or 0.0
            cursor.execute(
                "UPDATE research_topics SET current_score = current_score * 0.3 + ? * 0.7 WHERE topic_id=?",
                (avg_score, topic_id)
            )
        self.db.conn.commit()

    def run_evolution(self) -> Dict:
        """执行一次进化（筛选+更新评分）"""
        self.update_idea_freshness()
        eliminated_ideas = self.filter_low_value_ideas()
        self.update_topic_scores()
        return {
            "eliminated_idea_count": len(eliminated_ideas),
            "eliminated_idea_ids": eliminated_ideas,
            "message": "进化完成"
        }