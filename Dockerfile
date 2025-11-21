# host_agent/Dockerfile
FROM python:3.10-slim-buster
WORKDIR /app
COPY host_agent/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY host_agent/ ./host_agent/
ENV GEMINI_API_KEY="" 
ENV A2A_CODEGEN_AGENT_URL="http://a2a_codegen_agent:8001"
ENV GIT_AGENT_URL="http://git_agent:8002"
ENV UML_AGENT_URL="http://uml_agent:8003"
ENV CI_CD_AGENT_URL="http://ci_cd_agent:8004"
EXPOSE 8000
CMD ["uvicorn", "host_agent.main:app", "--host", "0.0.0.0", "--port", "8000"]