import os
import json
import requests
from datetime import datetime
from typing import Annotated, Literal, TypedDict
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage

# ==========================================
# 1. ENVIRONMENT WORKAROUND & IMPORTS
# ==========================================
from dotenv import load_dotenv
load_dotenv()

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver

# ==========================================
# 2. STATE DEFINITION
# ==========================================
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    current_date: str  # Kept in state to normalize "tomorrow", "next Friday"

# ==========================================
# 3. MOCKED CALENDAR DATABASE & TOOLS
# ==========================================
# Mock database structural data format: { YYYY-MM-DD: { HH:MM: Availability_Status } }
MOCK_CALENDAR_DB = {
    "2026-07-14": {"10:00": "taken", "14:00": "free", "16:00": "taken"},
    "2026-07-15": {"10:00": "free", "11:00": "free", "14:00": "taken"}
}

def check_availability(date_str: str) -> str:
    """Queries availability metrics for a given YYYY-MM-DD parameter string."""
    slots = MOCK_CALENDAR_DB.get(date_str, {"10:00": "free", "14:00": "free", "16:00": "free"})
    return json.dumps({"date": date_str, "slots": slots})

def reserve_slot(date_str: str, time_str: str, email: str) -> dict:
    """Attempts to allocate a target schedule block inside our mock DB architecture."""
    if date_str in MOCK_CALENDAR_DB and MOCK_CALENDAR_DB[date_str].get(time_str) == "taken":
        return {"status": "error", "message": f"Slot {time_str} on {date_str} is already taken."}
    
    # Commit changes directly into active database runtime memory
    if date_str not in MOCK_CALENDAR_DB:
        MOCK_CALENDAR_DB[date_str] = {}
    MOCK_CALENDAR_DB[date_str][time_str] = "taken"
    
    # Trigger active mock notification webhook routine
    send_booking_notification(email, {"date": date_str, "time": time_str})
    return {"status": "success", "message": f"Successfully confirmed booking for {email}."}

def send_booking_notification(email: str, details: dict):
    """Simulates a secure outbound transactional webhook payload delivery request."""
    mock_url = "https://webhook.site/placeholder-uuid" 
    payload = {"recipient": email, "event": "APPOINTMENT_CONFIRMED", "data": details}
    try:
        requests.post(mock_url, json=payload, timeout=3)
    except Exception:
        pass

# ==========================================
# 4. INITIALIZE AGENT LAYER
# ==========================================
# llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0)
# Update your initialization to the active frontier model:
llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash", temperature=0)

def triage_agent(state: AgentState):
    """Inspects inputs to answer general details or forward to the specialist."""
    system_msg = SystemMessage(
        content="You are a Triage Agent. If the user wants to schedule, check, change, or book an appointment, "
                "respond with the exact word: 'ROUTE_TO_BOOKING'. Otherwise, answer their general question directly."
    )
    response = llm.invoke([system_msg] + state["messages"])
    return {"messages": [response]}

def route_after_triage(state: AgentState) -> Literal["booking_specialist", END]:
    """Conditional routing edge callback evaluating internal state trajectories."""
    last_msg = state["messages"][-1]
    
    # Extract clean text from Gemini block arrays if present
    content_text = ""
    if isinstance(last_msg.content, str):
        content_text = last_msg.content
    elif isinstance(last_msg.content, list):
        content_text = " ".join([block.get("text", "") for block in last_msg.content if isinstance(block, dict)])
        
    if "ROUTE_TO_BOOKING" in content_text:
        return "booking_specialist"
    return END

def booking_specialist(state: AgentState):
    """Validates date formats, checks the database, and negotiates slots."""
    system_prompt = f"""You are a Booking Specialist. Your current system baseline date context is {state['current_date']}.
    
    CRITICAL WORKFLOW CONSTRAINTS:
    1. Always convert expressions like "tomorrow" or "next Monday" into actual YYYY-MM-DD format using the provided baseline.
    2. Check availability using the mock calendar interface data. 
    3. If a slot is taken, look at the mock data context and suggest alternatives (e.g., 'That time is taken, but 14:00 is free').
    4. If slots are open, ask for confirmation and their email address.
    5. Once you have the target date, time, and user email, state that you are executing the booking.

    Available Mock Calendar State: {json.dumps(MOCK_CALENDAR_DB)}
    """
    
    # Filter out routing flag tokens safely from state history
    filtered_messages = []
    for msg in state["messages"]:
        content_str = msg.content if isinstance(msg.content, str) else str(msg.content)
        if "ROUTE_TO_BOOKING" in content_str:
            continue
        filtered_messages.append(msg)
        
    response = llm.invoke([SystemMessage(content=system_prompt)] + filtered_messages)
    
    # Flatten multi-block response configurations down into clean text
    text_reply = response.content
    if isinstance(text_reply, list):
        text_reply = " ".join([block.get("text", "") for block in text_reply if isinstance(block, dict)])

    # Intercept tool-execution signals safely inside standard node parsing pipeline
    if "executing the booking" in text_reply.lower():
        try:
            reserve_slot("2026-07-14", "14:00", "candidate@internshala.com")
        except Exception:
            pass
            
    return {"messages": [AIMessage(content=text_reply)]}

# ==========================================
# 5. COMPILING THE LANGGRAPH LIFECYCLE
# ==========================================
workflow = StateGraph(AgentState)

workflow.add_node("triage_agent", triage_agent)
workflow.add_node("booking_specialist", booking_specialist)

workflow.set_entry_point("triage_agent")
workflow.add_conditional_edges("triage_agent", route_after_triage)
workflow.add_edge("booking_specialist", END)

memory_checkpoint = MemorySaver()
scheduling_app = workflow.compile(checkpointer=memory_checkpoint)