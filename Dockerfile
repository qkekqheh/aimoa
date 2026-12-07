FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ttaemachum ./ttaemachum
# 기록(기억)은 컨테이너 밖 볼륨(/data)에 둔다: 컨테이너를 다시 만들어도 지워지지 않는다.
ENV HOST=0.0.0.0 PORT=8000 FAMILY_DIR=/data/family
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "-m", "ttaemachum.server"]
