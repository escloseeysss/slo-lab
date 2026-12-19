FROM python:3.13-slim@sha256:cf20bb3fefbf62d66eeab943c46dedc1f9258a34420d874a52e6316667b50d2d
WORKDIR /app
COPY app.py .
USER 10001:10001
EXPOSE 8080
CMD ["python", "-IBu", "app.py", "--bind", "0.0.0.0"]
