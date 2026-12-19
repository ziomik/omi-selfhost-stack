FROM python:3.12-slim
COPY server.py /server.py
RUN useradd --uid 10001 fake
USER fake
EXPOSE 8080
CMD ["python", "/server.py"]
