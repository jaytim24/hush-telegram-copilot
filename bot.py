import os, re, requests, json
from flask import Flask, request
from groq import Groq
from duckduckgo_search import DDGS

app = Flask(__name__)

# Read secrets from Render environment
TOKEN = os.environ["TELEGRAM_TOKEN"]
GROQ_KEY = os.environ["GROQ_API_KEY"]
client = Groq(api_key=GROQ_KEY)

# ----- THE TOOLS (Web Search) -----
def search_web(query):
    try:
        results = DDGS().text(query, max_results=3)
        return "\n".join([f"- {r['body']}" for r in results])
    except Exception as e:
        return f"Search error: {e}"

tools_map = {"search": search_web}

# ----- THE REACT AGENT ENGINE -----
def process_goal(goal):
    messages = [
        {"role": "system", "content": """You are a coding assistant agent.
Respond EXACTLY in this format:
Thought: (internal reasoning)
Action: search(query) OR Action: FINISH(answer)"""},
        {"role": "user", "content": goal}
    ]
    
    final_answer = "⚠️ I couldn't complete that in time."
    
    for step in range(4):  # Max 4 steps for speed
        reply = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            temperature=0.3
        ).choices[0].message.content
        
        messages.append({"role": "assistant", "content": reply})
        action_match = re.search(r"Action:\s*(\w+)\((.*)\)", reply)
        
        if action_match:
            tool_name, args = action_match.groups()
            if tool_name == "FINISH":
                final_answer = reply
                break
            if tool_name in tools_map:
                result = tools_map[tool_name](args.strip('"'))
                observation = f"Observation: {result}"
                messages.append({"role": "user", "content": observation})
            else:
                messages.append({"role": "user", "content": f"Tool {tool_name} not found."})
        else:
            final_answer = reply
            break
            
    return final_answer

# ----- TELEGRAM WEBHOOK -----
@app.route('/webhook', methods=['POST'])
def webhook():
    data = request.get_json()
    if 'message' in data and 'text' in data['message']:
        chat_id = data['message']['chat']['id']
        text = data['message']['text']
        
        # Send "typing..." indicator so you know it's working
        requests.get(f"https://api.telegram.org/bot{TOKEN}/sendChatAction", 
                     params={"chat_id": chat_id, "action": "typing"})
        
        # Run the agent
        answer = process_goal(text)
        
        # Send reply
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", 
                      json={"chat_id": chat_id, "text": answer})
    return "OK", 200

@app.route('/')
def home():
    return "Copilot is alive!"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
