# Serveur SCEP de MicroMDM, compilé depuis les sources (pas d'image officielle publiée)
FROM golang:1.23-alpine AS build
RUN go install github.com/micromdm/scep/v2/cmd/scepserver@latest

FROM alpine:3.20
COPY --from=build /go/bin/scepserver /usr/bin/scepserver
EXPOSE 8080
VOLUME ["/depot"]
ENTRYPOINT ["scepserver"]
