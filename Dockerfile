FROM python:3.14.7-slim
WORKDIR /app
COPY . /app
RUN bash common/download_data.sh
RUN python3 -m common.download_wiki
ENV OLLAMA_HOST=host.docker.internal:11434 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python3", "-m", "task3_agent.app", "--host", "0.0.0.0", "--port", "8000"]
