"""Chatbot package providing conversational fitness, nutrition, and biometric assistant capabilities."""

from app.chatbot.rag_knowledge import KnowledgeBaseRAG, knowledge_base
from app.chatbot.bot_tools import (
    calculate_biometrics_and_calories,
    search_egyptian_foods,
    find_food_alternatives,
    search_exercises,
    get_training_splits,
)
from app.chatbot.chatbot_engine import ChatbotEngine, default_chatbot_engine

__all__ = [
    "KnowledgeBaseRAG",
    "knowledge_base",
    "calculate_biometrics_and_calories",
    "search_egyptian_foods",
    "find_food_alternatives",
    "search_exercises",
    "get_training_splits",
    "ChatbotEngine",
    "default_chatbot_engine",
]

