"""基于 LangGraph 的 Corrective RAG Agent。

把原来"检索 -> 拼 prompt -> 调模型"的直线管道，改造成一张带决策和循环的图：

        retrieve ──> grade ──┬─(资料够)────────────> generate ──> END
                             │
                             └─(资料不够且可重试)──> transform ──> retrieve(回到检索)

对应的 LangGraph 概念：
  - State           贯穿全程的"公文包"，每个节点读它、改它
  - Node            图上的一个步骤，本质是普通函数 (state) -> 要更新的字段
  - Edge            普通边：做完固定去下一个节点
  - Conditional Edge  条件边：grade 的返回值决定下一步走哪条路（Agent 的决策核心）
  - 循环            transform 回到 retrieve 形成 cycle，用 retry_count 设上限防死循环
"""
from __future__ import annotations

from typing import TypedDict

from langchain_openai import ChatOpenAI

from backend.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    DEEPSEEK_SYSTEM_PROMPT,
)
from backend.knowledge.provider import retrieve_knowledge

# 一次问答里，问题改写重试的最大次数（防止图无限循环）
MAX_RETRIES = 1


# ── 第 1 段：State（公文包）+ Model（大模型封装）────────────────────

class AgentState(TypedDict):
    """贯穿整张图的共享状态。每个节点接收它、返回要更新的字段。"""
    tenant_id: str          # 当前租户（多租户隔离，检索时用）
    query: str              # 当前用于检索的问题（transform 节点可能改写它）
    original_query: str     # 用户最初的原始问题（生成答案时始终用它）
    documents: list[str]    # 检索到的知识片段
    retry_count: int        # 已改写重试的次数，用于在条件边里判断上限
    enough: bool            # grade 节点的判断结果：资料够不够回答


def _get_llm(temperature: float = 0.0) -> ChatOpenAI:
    """构造一个指向 DeepSeek 的 LangChain 模型对象。

    DeepSeek 的 API 是 OpenAI 兼容的，所以直接用 langchain_openai 的 ChatOpenAI，
    把 base_url 指向 DeepSeek 即可 —— 和原来手写 AsyncOpenAI 是同一个道理。
    """
    return ChatOpenAI(
        model=DEEPSEEK_MODEL,
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
        temperature=temperature,
    )


# ── 第 2 段：Node（节点）—— 每个都是普通函数 (state) -> dict ──────────

async def retrieve_node(state: AgentState) -> dict:
    """检索节点：拿当前 query 去知识库检索，把结果放进公文包。"""
    docs = await retrieve_knowledge(state["tenant_id"], state["query"])
    return {"documents": docs}


async def grade_node(state: AgentState) -> dict:
    """评估节点（决策节点）：让模型判断"检索到的资料够不够回答问题"。

    这是 Agent 的关键 —— 够不够不是代码写死的，是模型根据当前状态动态判断的。
    """
    docs = state["documents"]
    if not docs:
        # 一条都没检索到，直接判为不够，省一次模型调用
        return {"enough": False}

    context = "\n\n".join(docs)
    llm = _get_llm(temperature=0.0)
    prompt = (
        "你是一个检索质量评估器。下面是用户问题和检索到的资料。\n"
        "请只回答一个词：如果资料足以回答问题，回答 YES；否则回答 NO。\n\n"
        f"用户问题：{state['original_query']}\n\n"
        f"检索到的资料：\n{context}"
    )
    result = await llm.ainvoke(prompt)
    answer = str(result.content).strip().upper()
    return {"enough": answer.startswith("YES")}


async def transform_node(state: AgentState) -> dict:
    """改写节点：资料不够时，把问题改写得更利于检索，然后回到 retrieve 重试。"""
    llm = _get_llm(temperature=0.3)
    prompt = (
        "下面这个问题在知识库里没检索到足够的资料。"
        "请把它改写成一个更利于检索的版本（换用更明确的关键词、更书面的表达），"
        "只输出改写后的问题，不要解释。\n\n"
        f"原问题：{state['query']}"
    )
    result = await llm.ainvoke(prompt)
    new_query = str(result.content).strip()
    return {
        "query": new_query,
        "retry_count": state["retry_count"] + 1,
    }


# ── 第 3 段：Conditional Edge（条件边）—— Agent 的决策逻辑 ────────────

def should_continue(state: AgentState) -> str:
    """grade 之后的岔路口：根据状态决定去 generate 还是 transform。

    返回的字符串必须是下面 add_conditional_edges 里映射表的 key。
    """
    if state["enough"]:
        return "generate"                       # 资料够，去生成答案
    if state["retry_count"] < MAX_RETRIES:
        return "transform"                       # 不够但还能重试，去改写问题
    return "generate"                            # 重试次数用尽，带现有资料硬着头皮答


# ── 第 4 段：组装图（把节点和边连起来，编译成可执行的图）──────────────

def build_agent_graph():
    """把节点和边组装成图并编译。注意：generate 节点不在这里 ——
    它需要流式输出，交给 router 的 SSE 层单独处理（见 build_generate_messages）。
    这里的图负责"检索 + 决策 + 改写"这段非流式的逻辑。"""
    from langgraph.graph import StateGraph, END

    builder = StateGraph(AgentState)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("grade", grade_node)
    builder.add_node("transform", transform_node)

    builder.set_entry_point("retrieve")
    builder.add_edge("retrieve", "grade")

    # 参数1：从哪个节点出发（岔路口在 grade 之后）
    # 参数2：一个函数，它的【返回值】决定走哪条路
    # 参数3：一张"翻译表"（映射字典）
    builder.add_conditional_edges(
        "grade",
        should_continue,
        {
            "generate": END,        # 决定生成 -> 图在这里结束，把状态交回给流式层
            "transform": "transform",
        },
    )
    builder.add_edge("transform", "retrieve")   # 改写完回到检索，形成循环
    return builder.compile()


# 模块加载时编译一次，复用
AGENT_GRAPH = build_agent_graph()


async def run_retrieval_agent(tenant_id: str, query: str) -> list[str]:
    """对外入口：跑一遍"检索+决策+改写"的图，返回最终用于回答的知识片段。

    流式生成答案由 router 负责（复用现有 SSE）。这个函数只解决
    "拿到最合适的资料"这件事 —— 也就是把原来一次性的 retrieve_knowledge，
    升级成一个会自我纠正的 Agent 流程。
    """
    initial: AgentState = {
        "tenant_id": tenant_id,
        "query": query,
        "original_query": query,
        "documents": [],
        "retry_count": 0,
        "enough": False,
    }
    final_state = await AGENT_GRAPH.ainvoke(initial)
    return final_state["documents"]
