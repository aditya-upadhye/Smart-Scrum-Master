# Smart Scrum Master

## Setup Locally

```bash
poetry install
uvicorn main:app --reload
```

*Make sure you add the OPENAI_API_KEY to your environment

## Run with Docker

```bash
docker build -t smart-scrum-master .
docker run -p 8080:8080 smart-scrum-master
```

## API

Check Swagger UI at `/docs` after running the server.

## Smart SCRUM Master UI 

Check Smart SCRUM Master Front-End at `/smartscrum` after running the server.