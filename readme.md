(Docker) Quick start
-------------------

Build image and start container (development, binds project directory and sqlite file):

```bash
docker-compose up --build
```

This will:
- Build the image from `Dockerfile`.
- Bind-mount the project into the container so code changes are visible immediately.
- Persist the SQLite database into `./db.sqlite3` on the host.

To run without docker-compose (build image and run container):

```bash
docker build -t cardiologydesk:local .
docker run -p 8000:8000 -v $(pwd)/db.sqlite3:/app/db.sqlite3 cardiologydesk:local
```

Notes:
- The entrypoint script runs `manage.py migrate` on container start.
- For production, consider adding `gunicorn` to `requirements.txt` and setting `DEBUG=0` in the environment.

