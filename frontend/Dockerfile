FROM alpine:3.23 AS static
WORKDIR /site
COPY index.html .
RUN gzip -k -9 index.html

FROM nginx/nginx-unprivileged:alpine
COPY --from=static /site/ /usr/share/nginx/html/
COPY default.conf /etc/nginx/conf.d/
USER 101
EXPOSE 8080
