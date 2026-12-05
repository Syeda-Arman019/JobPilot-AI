import json, os, sys
from services.agent import run_agent
profile = {"technical_skills": ["python", "flask", "mysql", "html", "css", "javascript"]}
prompt = "Search remote python developer jobs in Pakistan"
result = run_agent(prompt, profile=profile)
print(json.dumps(result, ensure_ascii=False))
