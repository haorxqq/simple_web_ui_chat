FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# 内嵌中文字体：把开源字体放入镜像（示例用 Noto，可换阿里巴巴普惠体等）
# COPY fonts/NotoSansCJK-Regular.ttc /srv/fonts/
# ENV DOCGEN_PDF_FONT=/srv/fonts/NotoSansCJK-Regular.ttc
COPY app ./app
COPY config.example.json .
# 运行时挂载真实配置：-v $(pwd)/config.json:/srv/config.json
ENV DOCGEN_FILES_DIR=/data/files
VOLUME /data/files
EXPOSE 9020
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9020"]
