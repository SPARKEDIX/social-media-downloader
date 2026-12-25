FROM golang:1.27-alpine AS builder

WORKDIR /app

COPY api/ ./api/
COPY go.mod .

RUN go mod tidy && \
    go build -o /api/health ./api/health/ && \
    go build -o /api/download ./api/download/ && \
    go build -o /api/media ./api/media/

FROM alpine:3.20

WORKDIR /app

COPY --from=builder /api/health /app/api/health
COPY --from=builder /api/download /app/api/download
COPY --from=builder /api/media /app/api/media

COPY public/ ./public/

EXPOSE 8080

# Each API function runs as a separate process on its own port in production.
# For local testing: docker-compose runs extractor + api together.
