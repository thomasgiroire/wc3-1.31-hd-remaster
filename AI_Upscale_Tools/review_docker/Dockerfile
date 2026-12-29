FROM python:3.12-slim
WORKDIR /app
COPY server.py /app/server.py
ENV REVIEW_DIR=/app/review
ENV PORT=8787
EXPOSE 8787
CMD ["python", "/app/server.py"]
