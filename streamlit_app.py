import streamlit as st
from db_operations import ResearchDB
from api_interaction import ResearchAPIClient
from evolution_algorithm import ResearchEvolution

# 初始化模块（自动完成）
db = ResearchDB()
api_client = ResearchAPIClient()
evolution = ResearchEvolution()

# 页面样式（自动美化）
st.set_page_config(page_title="专属科研助理", page_icon="🔬", layout="wide")
st.title("🔬 专属科研助理（本地版）")

# ====================== 侧边栏：课题管理 ======================
st.sidebar.title("课题管理")
# 新增课题
with st.sidebar.form("add_topic_form"):
    topic_title = st.text_input("课题标题")
    topic_desc = st.text_area("课题描述")
    topic_tags = st.text_input("领域标签（逗号分隔，如：凝聚态,二维材料）")
    if st.form_submit_button("新增课题"):
        if topic_title:
            topic_id = db.add_topic(topic_title, topic_desc, topic_tags)
            st.sidebar.success(f"课题创建成功！ID：{topic_id}")
        else:
            st.sidebar.error("标题不能为空")

# 选择已有的课题
st.sidebar.subheader("已积累课题")
topics = db.get_topic_by_keyword("")
selected_topic_id = None
if topics:
    topic_options = {f"{t['title']}（评分：{t['current_score']:.1f}）": t["topic_id"] for t in topics}
    selected_topic_name = st.sidebar.selectbox("选择当前课题", list(topic_options.keys()))
    selected_topic_id = topic_options[selected_topic_name]

# 执行知识进化（筛选低价值Idea）
if st.sidebar.button("执行知识进化（筛选/淘汰）"):
    with st.spinner("正在筛选高价值课题/Idea..."):
        res = evolution.run_evolution()
        st.sidebar.success(f"进化完成！淘汰Idea数量：{res['eliminated_idea_count']}")

# ====================== 主界面：交互与可视化 ======================
st.subheader("科研交互")
user_input = st.text_area("输入你的科研需求（如：围绕二维材料声子谱生成新研究idea）", height=100)

if st.button("生成回答"):
    if user_input:
        with st.spinner("调用API并参考历史知识..."):
            # 调用API获取回答
            api_answer = api_client.call_api(user_input, selected_topic_id)
            
            # 显示Markdown回答（自动渲染公式/表格）
            st.markdown("### 科研助理回答")
            st.markdown(api_answer)
            
            # 提取Idea并存库
            if selected_topic_id:
                idea_ids = api_client.extract_ideas_from_response(api_answer, selected_topic_id)
                st.info(f"从回答中提取{len(idea_ids)}个Idea，已存入数据库")
            
            # 用户反馈
            st.subheader("反馈评分")
            feedback_rating = st.slider("本次回答满意度", 1, 5, 3)
            if st.button("提交反馈"):
                if idea_ids:
                    last_idea_id = idea_ids[-1]
                    db.update_idea_scores(last_idea_id, feedback_score=feedback_rating)
                st.success("反馈提交成功，已更新Idea评分！")
    else:
        st.error("请输入科研需求")

# ====================== 主界面：查看积累的Idea ======================
st.subheader("积累的科研Idea")
if selected_topic_id:
    ideas = db.get_ideas_by_topic(selected_topic_id)
    if ideas:
        for idea in ideas:
            with st.expander(f"Idea（评分：{idea['total_score']:.1f}）"):
                st.write(f"内容：{idea['content']}")
                st.write(f"创建时间：{idea['create_time']}")
                # 手动调整评分
                new_score = st.number_input(f"调整评分（当前{idea['total_score']:.1f}）", 0.0, 10.0, idea['total_score'], key=idea['idea_id'])
                if st.button("更新评分", key=f"update_{idea['idea_id']}"):
                    cursor = db.conn.cursor()
                    cursor.execute(
                        "UPDATE research_ideas SET total_score=?, update_time=? WHERE idea_id=?",
                        (new_score, datetime.datetime.now(), idea['idea_id'])
                    )
                    db.conn.commit()
                    st.experimental_rerun()
    else:
        st.info("该课题暂无积累的Idea，生成回答后将自动存入")

# 关闭数据库
db.close()