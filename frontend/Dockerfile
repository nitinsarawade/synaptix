# Synaptix frontend container — local development and preview builds.
FROM node:22-alpine

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app

# Install dependencies first for layer caching.
COPY package.json package-lock.json* ./
RUN npm ci

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev"]
