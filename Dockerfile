FROM python:3-alpine AS build
WORKDIR /src
COPY 뷰어.html catalog.json ./
COPY 데이터/build_site.py ./데이터/build_site.py
RUN python3 데이터/build_site.py index.html

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/index.html /srv/index.html
COPY catalog-data.js courses-data.js syllabus-text.js /srv/
COPY 원본 /srv/원본
COPY 데이터/covers /srv/데이터/covers
COPY public/robots.txt public/sitemap.xml /srv/
COPY public /srv/public
