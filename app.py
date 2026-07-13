import streamlit as st
from datetime import datetime
from langchain_core.messages import HumanMessage
from graph import scheduling_app
from dotenv import load_dotenv
import os

# Load the environment variables from the .env file
load_dotenv()

import streamlit as st
from datetime import datetime
from langchain_core.messages import HumanMessage
from graph import scheduling_app  # Keep this below load_dotenv()

st.set_page_config(page_title="Multi-Agent Scheduler", page_icon="📅")
st.title("📅 Multi-Agent Calendar Assistant")

# Fixed session state thread identifier to allow persistent memory loads
if "thread_id" not in st.session_state:
    st.session_state.thread_id = "session_checkpointer_thread_101"

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

# Display previous conversations from active runtime session
for msg in st.session_state.chat_history:
    with st.chat_message("user" if msg["role"] == "user" else "assistant"):
        st.write(msg["content"])

user_input = st.chat_input("Ask a general question or schedule a slot...")

if user_input:
    # Render user query input immediately
    st.session_state.chat_history.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.write(user_input)
        
    # Execute through compiled state graph infrastructure
    config = {"configurable": {"thread_id": st.session_state.thread_id}}
    
    # Invoke application payload state
    inputs = {
        "messages": [HumanMessage(content=user_input)],
        "current_date": "2026-07-13"  # Set to current date context
    }
    output = scheduling_app.invoke(inputs, config)
    
    # Grab the final message object from the LangGraph execution flow
    last_msg = output["messages"][-1]
    
    # Extract clean string contents
    if isinstance(last_msg.content, str):
        final_reply = last_msg.content
    elif isinstance(last_msg.content, list):
        final_reply = " ".join([block.get("text", "") for block in last_msg.content if isinstance(block, dict)])
    else:
        final_reply = str(last_msg.content)
    
    # Fallback safety in case the chain returned a raw route token to the UI directly
    if "ROUTE_TO_BOOKING" in final_reply:
        final_reply = "Transferring you to our Booking Specialist... How can I assist with your schedule?"

    st.session_state.chat_history.append({"role": "assistant", "content": final_reply})
    with st.chat_message("assistant"):
        st.write(final_reply)
    
    