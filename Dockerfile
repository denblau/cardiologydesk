FROM python:3.11
EXPOSE 8000
COPY . /app
WORKDIR /app/maternitydesk
RUN pip3 install -r requirements.txt --no-cache-dir