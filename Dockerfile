FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY 뷰어.html /srv/index.html
COPY catalog-data.js courses-data.js syllabus-text.js /srv/
COPY 원본 /srv/원본
COPY 데이터/covers /srv/데이터/covers
