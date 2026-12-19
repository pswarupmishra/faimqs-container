FROM apache/superset:6.1.0
USER root
RUN uv pip install --python /app/.venv/bin/python psycopg2-binary gunicorn rich cachetools && \
    groupadd -g 10001 faiqm-reporting && usermod -a -G faiqm-reporting superset
COPY superset_config.py faiqm_security.py runtime.py demo_catalog.py demo_content.py /app/pythonpath/
COPY --chmod=755 start.sh /app/faiqm-start.sh
ENV SUPERSET_CONFIG_PATH=/app/pythonpath/superset_config.py
USER superset
CMD ["/app/faiqm-start.sh"]
