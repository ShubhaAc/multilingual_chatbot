from langgraph.graph import StateGraph, END
from src.state import AgentState
from src.nodes.language_node import detect_language_and_translate
from src.nodes.intent_node import classify_intent
from src.nodes.retrieval_node import retrieve_documents
from src.nodes.generation_node import generate_answer

def build_graph():
    """
    Constructs the state graph for the multilingual chatbot.
    The graph consists of four main nodes:
    1. Language Detection and Translation Node
    2. Intent Classification Node (routes generation to the matching prompt)
    3. Document Retrieval Node
    4. Answer Generation Node

    Returns:
        StateGraph: The constructed state graph.
    """
    graph = StateGraph(AgentState)

    # Add nodes to the graph
    graph.add_node("detect_language", detect_language_and_translate)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("retrieve", retrieve_documents)
    graph.add_node("generate", generate_answer)

    # Define the flow of the graph
    graph.set_entry_point("detect_language")
    graph.add_edge("detect_language", "classify_intent")
    graph.add_edge("classify_intent", "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)

    # Return the compiled graph
    return graph.compile()


# Build the graph at module load time for use in the application
compiled_graph = build_graph()