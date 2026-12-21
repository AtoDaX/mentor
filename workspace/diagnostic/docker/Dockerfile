# Dockerfile — сборка Go-сервиса для диагностики.
FROM golang:latest

WORKDIR /app

COPY . .

ENV DB_PASSWORD=SuperSecret123
ENV GIN_MODE=release

RUN apt-get update && apt-get install -y curl git gcc
RUN go build -o server ./cmd/server

EXPOSE 8080

CMD go run ./cmd/server
