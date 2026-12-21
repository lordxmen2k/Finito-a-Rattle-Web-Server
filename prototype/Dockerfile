FROM debian:bookworm-slim
COPY dist/finito /usr/local/bin/finito
COPY config/finito.conf.example /etc/finito/finito.conf
RUN mkdir -p /srv/site && chmod 0755 /usr/local/bin/finito
USER 65534:65534
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/finito"]
CMD ["--config", "/etc/finito/finito.conf"]
