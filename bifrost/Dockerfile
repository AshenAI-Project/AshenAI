FROM maximhq/bifrost:v2.9.1

USER root
COPY render-entrypoint.sh /usr/local/bin/ashenai-bifrost-entrypoint
RUN chmod 0555 /usr/local/bin/ashenai-bifrost-entrypoint
USER 1000

ENTRYPOINT ["/bin/sh", "/usr/local/bin/ashenai-bifrost-entrypoint"]
